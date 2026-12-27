"""Staff-only report queue."""

from hmac import compare_digest
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel

STATUS = Literal["pending", "desk", "closed"]


class StatusChange(BaseModel):
    status: STATUS
    previous: STATUS


def operator_routes(web, password):
    auth = HTTPBasic(auto_error=False)

    def require_operator(credentials: Annotated[HTTPBasicCredentials | None, Depends(auth)]):
        if not password:
            raise HTTPException(404)
        if credentials is None or not (
            compare_digest(credentials.password.encode(), password.encode())
            and credentials.username == "desk"
        ):
            raise HTTPException(
                status_code=401,
                detail="Staff sign-in required.",
                headers={
                    "WWW-Authenticate": 'Basic realm="Lostline staff"',
                    "Cache-Control": "no-store",
                },
            )

    router = APIRouter(prefix="/desk", dependencies=[Depends(require_operator)])
    private = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

    @router.get("")
    def page():
        return FileResponse(
            web / "operator.html",
            headers={
                **private,
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            },
        )

    @router.get("/api/reports")
    def reports(
        request: Request,
        status: STATUS | None = None,
        code: Annotated[str | None, Query(pattern=r"^[0-9]{8}$")] = None,
    ):
        state = request.app.state
        marks = {item["id"]: item["marks"][0] for item in state.finder.catalog}
        rows, total = state.reports.recent(limit=100, status=status, code=code)
        for row in rows:
            row["inventoryMark"] = marks.get(row["lead"])
        return JSONResponse(rows, headers={**private, "X-Total-Count": str(total)})

    @router.patch("/api/reports/{code}")
    def change(
        code: Annotated[str, Path(pattern=r"^[0-9]{8}$")], update: StatusChange, request: Request
    ):
        # PATCH with JSON requires a preflight from another origin and the app
        # does not authorize cross-origin requests.
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise HTTPException(415, "Send JSON to change a status.")
        store = request.app.state.reports
        if not store.update_status(code, update.status, previous=update.previous):
            if store.status(code) is None:
                raise HTTPException(404, "Unknown reference.")
            raise HTTPException(409, "This report changed. Refresh the queue and try again.")
        return JSONResponse({"status": update.status}, headers=private)

    return router
