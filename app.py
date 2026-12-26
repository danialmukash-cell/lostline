"""Lostline inbound-only server. Browser demo and Twilio share one Call class."""

import asyncio
import hashlib
import os
import re
import sqlite3
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from xml.etree import ElementTree as XML

from agent.dialogue import PHONE_HELLO, Call
from agent.operator import operator_routes
from agent.reports import Reports
from agent.search import Finder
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

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB = ROOT / "data" / "reports.sqlite3"


def build(db=None, public=None, token=None, desk_password=None):
    base = (public if public is not None else os.getenv("PUBLIC_BASE_URL", "")).rstrip("/")
    secret = token if token is not None else os.getenv("TWILIO_AUTH_TOKEN", "")
    if base and not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::\d+)?", base):
        raise ValueError("PUBLIC_BASE_URL must be https://your-host with no path.")
    validator = RequestValidator(secret) if base and secret else None
    relay = base.replace("https://", "wss://", 1) + "/relay"

    @asynccontextmanager
    async def lifespan(app):
        app.state.finder = Finder()
        app.state.reports = Reports(db or os.getenv("LOSTLINE_DB", DB))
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
                msg = await asyncio.wait_for(ws.receive_json(), timeout=900)
                if not isinstance(msg, dict):
                    break
                if msg.get("reset") is True:
                    call = Call(app.state.finder, app.state.reports)
                elif isinstance(msg.get("status"), str) and re.fullmatch(r"\d{8}", msg["status"]):
                    await ws.send_json(
                        {
                            "lookup": msg["status"],
                            "message": await asyncio.to_thread(call.lookup, msg["status"]),
                        }
                    )
                    continue
                elif isinstance(msg.get("text"), str) and 0 < len(msg["text"]) <= 400:
                    try:
                        answer = await asyncio.to_thread(call.turn, msg["text"])
                    except sqlite3.Error:
                        answer = "I couldn’t save the report. Please try confirming again."
                    await ws.send_json({**call.view(), "message": answer})
                    continue
                else:
                    break
                await ws.send_json(call.view())
            await ws.close(code=1000)
        except (WebSocketDisconnect, asyncio.TimeoutError, ValueError):
            return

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
        fields = FormData(parse_qsl(body.decode(), keep_blank_values=True))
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
            setup = await asyncio.wait_for(ws.receive_json(), timeout=8)
            sid = setup.get("callSid", "")
            if setup.get("type") != "setup" or not isinstance(sid, str) or not sid:
                await ws.close(code=1008)
                return
            call = Call(
                app.state.finder,
                app.state.reports,
                "phone",
                hashlib.sha256(sid.encode()).hexdigest(),
            )
            await serve_phone(ws, call)
        except (WebSocketDisconnect, asyncio.TimeoutError, ValueError):
            return

    return app


async def serve_phone(ws, call):
    # One worker owns the dialogue. Interruptions invalidate stale audio,
    # while a consented database write remains idempotent across retries.
    turns = asyncio.Queue(maxsize=6)
    generation = 0
    digits = ""

    async def respond():
        while True:
            stamp, kind, value = await turns.get()
            try:
                if kind == "reference":
                    reply = await asyncio.to_thread(call.lookup, value)
                    call.partial_reference = ""
                    if call.stage in ("item", "lookup"):
                        call.say("item", reply)
                elif kind == "clear":
                    call.partial_reference = ""
                    reply = call.say("item", value) if call.stage == "lookup" else value
                elif kind == "speech":
                    reply = await asyncio.to_thread(call.turn, value)
                else:
                    reply = value
            except sqlite3.Error:
                reply = "The desk is temporarily unavailable. Please try again."
            if stamp == generation:
                await ws.send_json(
                    {
                        "type": "text",
                        "token": reply,
                        "last": True,
                        "interruptible": True,
                        "preemptible": True,
                    }
                )

    worker = asyncio.create_task(respond())
    try:
        for _ in range(200):
            # Drain frames already buffered by the socket before scheduling
            # a reply. wait_for() would schedule a second task per receive.
            async with asyncio.timeout(120):
                data = await ws.receive_json()
            kind = data.get("type")
            if kind == "interrupt":
                generation += 1
                continue
            if kind == "error":
                break
            if kind == "dtmf":
                d = str(data.get("digit", ""))
                if d == "*":
                    digits = ""
                    action = ("clear", "Enter the eight digits again, or describe your item.")
                elif re.fullmatch("[0-9]", d):
                    digits += d
                    if len(digits) < 8:
                        continue
                    action = ("reference", digits)
                    digits = ""
                else:
                    continue
            elif kind == "prompt" and data.get("last") is True:
                text = data.get("voicePrompt")
                if not isinstance(text, str) or not text.strip():
                    continue
                digits = ""
                action = ("speech", text[:400])
            else:
                continue
            generation += 1
            if turns.full() or worker.done():
                break
            turns.put_nowait((generation, *action))
        await ws.close()
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect):
            await worker


app = build()
