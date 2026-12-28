"""Lostline inbound-only server. Browser demo and Twilio share one Call class."""

import asyncio
import hashlib
import mimetypes
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from xml.etree import ElementTree as XML

from agent.dialogue import PHONE_HELLO, Call
from agent.operator import operator_routes
from agent.phone import Timing, hang_up, serve_phone
from agent.reports import STORE_ERRORS, Reports
from agent.search import TYPES, Finder
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import FormData
from twilio.request_validator import RequestValidator

mimetypes.add_type("image/webp", ".webp")  # Python 3.11 does not know it
ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB = ROOT / "data" / "reports.sqlite3"
# Words that speech recognition should expect. Private inventory marks stay out.
HINTS = ["Lostline", "Mira", *(f"Line {n}" for n in (1, 2, 3)), "Bus 7", "Bus 12", *TYPES]


def build(db=None, public=None, token=None, desk_password=None, timing=Timing()):
    base = (public if public is not None else os.getenv("PUBLIC_BASE_URL", "")).rstrip("/")
    secret = token if token is not None else os.getenv("TWILIO_AUTH_TOKEN", "")
    if base and not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::\d+)?", base):
        raise ValueError("PUBLIC_BASE_URL must be https://your-host with no path.")
    validator = RequestValidator(secret) if base and secret else None
    relay = base.replace("https://", "wss://", 1) + "/relay"

    @asynccontextmanager
    async def lifespan(app):
        app.state.finder = Finder()
        app.state.reports = Reports(db or os.getenv("DATABASE_URL") or os.getenv("LOSTLINE_DB", DB))
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    password = (
        desk_password if desk_password is not None else os.getenv("LOSTLINE_DESK_PASSWORD", "")
    )
    app.include_router(operator_routes(WEB, password))

    @app.get("/health")
    def health():
        return {"service": "lostline", "model": "MiniLM-L6-v2", "phoneConfigured": bool(validator)}

    @app.get("/")
    def home():
        return FileResponse(
            WEB / "index.html",
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws: wss:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'",
                "Referrer-Policy": "no-referrer",
            },
        )

    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.websocket("/demo")
    async def demo(ws: WebSocket):
        origin = urlsplit(ws.headers.get("origin", ""))
        if origin.netloc != ws.headers.get("host") or origin.scheme not in {"http", "https"}:
            await ws.close(code=1008)
            return
        await ws.accept()
        call = Call(app.state.finder, app.state.reports)
        await ws.send_json(call.view())
        try:
            for _ in range(80):
                msg = await asyncio.wait_for(ws.receive_json(), timeout=timing.idle)
                if not isinstance(msg, dict):
                    break
                if msg.get("reset") is True:
                    misses = call.misses
                    call = Call(app.state.finder, app.state.reports)
                    call.misses = misses
                elif isinstance(msg.get("status"), str) and re.fullmatch(r"\d{8}", msg["status"]):
                    try:
                        answer = await asyncio.to_thread(call.lookup, msg["status"])
                    except STORE_ERRORS:
                        answer = "The desk is temporarily unavailable. Please try again."
                    await ws.send_json({"lookup": msg["status"], "message": answer})
                    continue
                elif isinstance(msg.get("text"), str) and 0 < len(msg["text"]) <= 400:
                    try:
                        answer = await asyncio.to_thread(call.turn, msg["text"])
                    except STORE_ERRORS:
                        answer = "I couldn’t save the report. Please try confirming again."
                    await ws.send_json({**call.view(), "message": answer})
                    continue
                else:
                    break
                await ws.send_json(call.view())
        except (WebSocketDisconnect, asyncio.TimeoutError, ValueError, KeyError, RecursionError):
            pass
        await hang_up(ws)

    @app.post("/voice")
    async def voice(request: Request):
        if validator is None:
            raise HTTPException(503, "Phone integration is not configured.")
        if (
            request.url.query
            or request.headers.get("content-type", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            raise HTTPException(400)
        body = await request.body()
        if len(body) > 32768:
            raise HTTPException(413)
        try:
            fields = FormData(parse_qsl(body.decode(), keep_blank_values=True))
        except UnicodeDecodeError:
            raise HTTPException(400) from None
        sig = request.headers.get("x-twilio-signature", "")
        if not sig or not validator.validate(base + "/voice", fields, sig):
            raise HTTPException(403)
        response = XML.Element("Response")
        connect = XML.SubElement(response, "Connect")
        XML.SubElement(
            connect,
            "ConversationRelay",
            url=relay,
            language="en-US",
            welcomeGreeting=PHONE_HELLO,
            interruptible="any",
            reportInputDuringAgentSpeech="any",
            dtmfDetection="true",
            partialPrompts="true",
            hints=",".join(HINTS),
        )
        return Response(XML.tostring(response, encoding="utf-8"), media_type="application/xml")

    @app.websocket("/relay")
    async def phone(ws: WebSocket):
        sig = ws.headers.get("x-twilio-signature", "")
        # Both forms pin the same external host/path. Never trust forwarded
        # host headers or disable validation when behind a TLS proxy.
        if (
            not validator
            or not sig
            or ws.url.query
            or not any(validator.validate(url, {}, sig) for url in (relay, base + "/relay"))
        ):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            setup = await asyncio.wait_for(ws.receive_json(), timeout=timing.setup)
            setup = setup if isinstance(setup, dict) else {}
            sid = setup.get("callSid", "")
            if setup.get("type") != "setup" or not isinstance(sid, str) or not sid:
                await hang_up(ws, code=1008)
                return
            call = Call(
                app.state.finder,
                app.state.reports,
                "phone",
                hashlib.sha256(sid.encode()).hexdigest(),
            )
            await serve_phone(ws, call, timing)
        except (WebSocketDisconnect, asyncio.TimeoutError, ValueError, KeyError, RecursionError):
            await hang_up(ws)

    return app


app = build()
