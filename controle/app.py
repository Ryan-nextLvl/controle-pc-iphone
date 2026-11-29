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
from controle.auth import Authenticator, Blocked, Denied
from controle.bridge import BAD_ORIGIN, NO_SESSION, NO_VNC, FrameTimer, relay
from controle.config import DATA_DIR, Config, load
from controle.sessions import Sessions

STATIC = Path(__file__).resolve().parent.parent / "static"
COOKIE = "session"
# No Windows os tipos vêm do registro, que programas alteram; o navegador recusa módulo como text/plain.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")
# img-src data: é exigido pelo noVNC (cursor e blocos JPEG da tela).
CSP = "default-src 'self'; img-src 'self' data:"


class Code(BaseModel):
    code: str = Field(max_length=20)


class Login(BaseModel):
    credential: dict


class Enrollment(Code):
    credential: dict


def create_app(cfg: Config, vnc_addr=("127.0.0.1", 5900), clock=time.time) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    auth = Authenticator(cfg, clock)
    sessions = Sessions(clock=clock)
    app.state.cfg = cfg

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
        response.headers["Cache-Control"] = "no-cache"
        return response

    def attempt(request: Request, action, failure: str):
        """Executa um passo de autenticação; recusa vira 401, bloqueio vira 429."""
        try:
            return action(), None
        except Blocked as blocked:
            record(request, "login_blocked")
            return None, Response(status_code=429, headers={"Retry-After": str(blocked.retry_after)})
        except Denied as denied:
            record(request, failure)
            return None, Response(status_code=401, headers={"Retry-After": str(denied.retry_after)})

    def open_session(request: Request, event: str) -> Response:
        record(request, event)
        response = Response(status_code=204)
        response.set_cookie(
            COOKIE, sessions.create(), secure=True, httponly=True, samesite="strict"
        )
        return response

    def as_json(options: str) -> Response:
        return Response(options, media_type="application/json")

    @app.post("/api/enroll/options")
    def enroll_options(body: Code, request: Request):
        options, refused = attempt(request, lambda: auth.start_enrollment(body.code), "enroll_fail")
        return refused or as_json(options)

    @app.post("/api/enroll")
    def enroll(body: Enrollment, request: Request):
        _, refused = attempt(request, lambda: auth.finish_enrollment(body.code, body.credential), "enroll_fail")
        return refused or open_session(request, "enroll_ok")

    @app.post("/api/login/options")
    def login_options(request: Request):
        options, refused = attempt(request, auth.start_login, "login_no_device")
        return refused or as_json(options)

    @app.post("/api/login")
    def login(body: Login, request: Request):
        _, refused = attempt(request, lambda: auth.finish_login(body.credential), "login_fail")
        return refused or open_session(request, "login_ok")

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
        timer = FrameTimer()
        code = await relay(ws, reader, writer, sessions, token, timer)
        record(ws, "screen_close")
        if timer.cycle:
            record(ws, timer.summary())
        if code:
            await ws.close(code)

    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app


def from_disk() -> FastAPI:
    return create_app(load(DATA_DIR))
