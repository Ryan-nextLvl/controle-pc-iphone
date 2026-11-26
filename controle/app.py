"""Rotas HTTP. Executar: uvicorn --factory controle.app:from_disk --host 127.0.0.1 --port 8765"""
import mimetypes
import time
from pathlib import Path

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from controle import rfb
from controle.audit import audit
from controle.auth import Authenticator
from controle.bridge import BAD_ORIGIN, NO_SESSION, NO_VNC, relay
from controle.config import DATA_DIR, Config, load
from controle.sessions import Sessions

STATIC = Path(__file__).resolve().parent.parent / "static"
COOKIE = "session"
# No Windows os tipos vêm do registro, que programas alteram; o navegador recusa módulo como text/plain.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")
# img-src data: é exigido pelo noVNC (cursor e blocos JPEG da tela).
CSP = "default-src 'self'; img-src 'self' data:"


class Login(BaseModel):
    password: str = Field(max_length=200)
    code: str = Field(max_length=20)


def create_app(cfg: Config, vnc_addr=("127.0.0.1", 5900), clock=time.time) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    auth = Authenticator(cfg, clock)
    sessions = Sessions(clock=clock)

    def record(conn: HTTPConnection, event: str) -> None:
        # O último item é o que o `tailscale serve` acrescentou; os anteriores o cliente inventa.
        forwarded = conn.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        ip = forwarded or (conn.client.host if conn.client else "?")
        audit(cfg.data_dir, event, ip, conn.headers.get("user-agent", "?"))

    def token_of(conn: HTTPConnection) -> str:
        return conn.cookies.get(COOKIE, "")

    @app.middleware("http")
    async def protect_requests(request: Request, call_next):
        # Defesa contra CSRF: outro site não consegue falsificar o Origin.
        if request.method == "POST" and request.headers.get("origin") != cfg.origin:
            response = Response(status_code=403)
        else:
            response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.post("/api/login")
    def login(body: Login, request: Request):
        blocked = auth.retry_after()
        if blocked:
            record(request, "login_blocked")
            return Response(status_code=429, headers={"Retry-After": str(blocked)})
        result = auth.check(body.password, body.code)
        if not result.ok:
            record(request, "login_fail")
            return Response(status_code=401, headers={"Retry-After": str(result.retry_after)})
        record(request, "login_ok")
        response = Response(status_code=204)
        response.set_cookie(
            COOKIE, sessions.create(), secure=True, httponly=True, samesite="strict"
        )
        return response

    @app.get("/api/session")
    def session(request: Request):
        return Response(status_code=204 if sessions.valid(token_of(request)) else 401)

    @app.post("/api/logout")
    def logout(request: Request):
        if sessions.valid(token_of(request)):
            record(request, "logout")
        sessions.drop(token_of(request))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
        return response

    @app.websocket("/ws")
    async def screen(ws: WebSocket):
        # Aceita antes de fechar: só assim o navegador recebe o código do motivo.
        await ws.accept()
        token = token_of(ws)
        # O navegador não aplica CORS a WebSocket: sem esta checagem, outro site usaria o cookie.
        if ws.headers.get("origin") != cfg.origin:
            record(ws, "ws_origin_denied")
            return await ws.close(BAD_ORIGIN)
        if not sessions.valid(token):
            record(ws, "ws_no_session")
            return await ws.close(NO_SESSION)
        try:
            reader, writer = await rfb.connect(vnc_addr, cfg.vnc_password)
        except (OSError, EOFError, TimeoutError):
            record(ws, "vnc_unavailable")
            return await ws.close(NO_VNC)
        record(ws, "screen_open")
        code = await relay(ws, reader, writer, sessions, token)
        record(ws, "screen_close")
        if code:
            await ws.close(code)

    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app


def from_disk() -> FastAPI:
    return create_app(load(DATA_DIR))
