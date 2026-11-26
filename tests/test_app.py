import pytest
from fastapi.testclient import TestClient

from conftest import ORIGIN, PASSWORD, code_at, login
from controle.app import create_app


@pytest.fixture
def client(cfg, clock):
    return TestClient(create_app(cfg, clock=clock), base_url=ORIGIN)


def test_login_cria_cookie_protegido(client, clock):
    response = login(client, clock)
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    for flag in ("secure", "httponly", "samesite=strict"):
        assert flag in cookie
    assert client.get("/api/session").status_code == 204


def test_post_com_origem_errada_ou_ausente(client, clock):
    body = {"password": PASSWORD, "code": code_at(clock.now)}
    evil = {"origin": "https://mal.exemplo.com"}
    assert client.post("/api/login", json=body, headers=evil).status_code == 403
    assert client.post("/api/login", json=body).status_code == 403
    assert client.post("/api/logout", headers=evil).status_code == 403


def test_sem_sessao(client):
    assert client.get("/api/session").status_code == 401
    client.cookies.set("session", "inventado")
    assert client.get("/api/session").status_code == 401


def test_erro_e_depois_bloqueio(client, clock):
    assert login(client, clock, password="errada").status_code == 401
    response = login(client, clock)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "1"


def test_sessao_expira_sem_uso(client, clock):
    login(client, clock)
    clock.now += 899
    assert client.get("/api/session").status_code == 204  # consultar não renova
    clock.now += 2
    assert client.get("/api/session").status_code == 401


def test_logout_invalida_o_token(client, clock):
    login(client, clock)
    token = client.cookies["session"]
    assert client.post("/api/logout", headers={"origin": ORIGIN}).status_code == 204
    client.cookies.set("session", token)
    assert client.get("/api/session").status_code == 401


def test_cabecalhos_de_protecao(client):
    headers = client.get("/api/session").headers
    assert headers["content-security-policy"] == "default-src 'self'; img-src 'self' data:"
    assert headers["x-frame-options"] == "DENY"


def test_registro_sem_segredos(client, clock, cfg):
    agent = {"origin": ORIGIN, "x-forwarded-for": "100.64.0.7", "user-agent": "iPhone"}
    client.post("/api/login", json={"password": "palpite-secreto", "code": "123987"}, headers=agent)
    clock.now += 1
    code = code_at(clock.now)
    client.post("/api/login", json={"password": PASSWORD, "code": code}, headers=agent)
    log = (cfg.data_dir / "acesso.log").read_text(encoding="utf-8")
    assert "login_fail" in log and "login_ok" in log and "100.64.0.7" in log and "iPhone" in log
    for secret in ("palpite-secreto", "123987", PASSWORD, code):
        assert secret not in log


def test_arquivos_da_interface_com_tipo_certo(client):
    # No Windows o tipo vem do registro e pode ser text/plain: o navegador recusa o módulo.
    assert client.get("/").headers["content-type"].startswith("text/html")
    for name, kind in (("app.js", "text/javascript"), ("keys.js", "text/javascript"),
                       ("manifest.webmanifest", "application/manifest+json")):
        response = client.get(f"/{name}")
        assert response.status_code == 200 and response.headers["content-type"].startswith(kind)
