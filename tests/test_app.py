import pytest
from fastapi.testclient import TestClient

from conftest import ORIGIN, FakeFaceID, enroll, face_login, post
from controle.app import create_app
from controle.auth import new_enrollment


@pytest.fixture
def client(cfg, clock):
    return TestClient(create_app(cfg, clock=clock), base_url=ORIGIN)


@pytest.fixture
def phone(client, cfg, clock):
    device = FakeFaceID()
    assert enroll(client, device, new_enrollment(cfg.data_dir, clock)).status_code == 204
    client.cookies.clear()
    return device


def test_face_id_cria_cookie_protegido(client, phone):
    response = face_login(client, phone)
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    for flag in ("secure", "httponly", "samesite=strict"):
        assert flag in cookie
    assert client.get("/api/session").status_code == 204


def test_post_com_origem_errada_ou_ausente(client):
    evil = {"origin": "https://mal.exemplo.com"}
    for path in ("/api/login/options", "/api/login", "/api/enroll/options", "/api/enroll", "/api/logout"):
        assert client.post(path, json={}, headers=evil).status_code == 403
        assert client.post(path, json={}).status_code == 403


def test_sem_sessao(client):
    assert client.get("/api/session").status_code == 401
    client.cookies.set("session", "inventado")
    assert client.get("/api/session").status_code == 401


def test_sem_iphone_cadastrado(client):
    assert post(client, "/api/login/options").status_code == 401


def test_erro_e_depois_bloqueio(client):
    assert enroll(client, FakeFaceID(), "ERRADO00").status_code == 401
    response = enroll(client, FakeFaceID(), "ERRADO00")
    assert response.status_code == 429
    assert response.headers["retry-after"] == "1"


def test_sessao_expira_sem_uso(client, clock, phone):
    face_login(client, phone)
    clock.now += 899
    assert client.get("/api/session").status_code == 204  # consultar não renova
    clock.now += 2
    assert client.get("/api/session").status_code == 401


def test_logout_invalida_o_token(client, phone):
    face_login(client, phone)
    token = client.cookies["session"]
    assert client.post("/api/logout", headers={"origin": ORIGIN}).status_code == 204
    client.cookies.set("session", token)
    assert client.get("/api/session").status_code == 401


def test_cabecalhos_de_protecao(client):
    headers = client.get("/api/session").headers
    assert headers["content-security-policy"] == "default-src 'self'; img-src 'self' data:"
    assert headers["x-frame-options"] == "DENY"
    # sem isto o iPhone mistura arquivos velhos e novos depois de uma atualização
    assert headers["cache-control"] == "no-cache"


def test_registro_sem_segredos(client, clock, cfg):
    agent = {"x-forwarded-for": "100.64.0.7", "user-agent": "iPhone"}
    enroll(client, FakeFaceID(), "PALPITE9", **agent)
    clock.now += 1
    code = new_enrollment(cfg.data_dir, clock)
    phone = FakeFaceID()
    enroll(client, phone, code, **agent)
    face_login(client, phone, **agent)
    log = (cfg.data_dir / "acesso.log").read_text(encoding="utf-8")
    for event in ("enroll_fail", "enroll_ok", "login_ok", "100.64.0.7", "iPhone"):
        assert event in log
    for secret in ("PALPITE9", code, code.replace("-", ""), client.cookies["session"]):
        assert secret not in log


def test_arquivos_da_interface_com_tipo_certo(client):
    # No Windows o tipo vem do registro e pode ser text/plain: o navegador recusa o módulo.
    assert client.get("/").headers["content-type"].startswith("text/html")
    for name, kind in (("app.js", "text/javascript"), ("passkey.js", "text/javascript"), ("softkeys.js", "text/javascript"), ("quality.js", "text/javascript"),
                       ("manifest.webmanifest", "application/manifest+json")):
        response = client.get(f"/{name}")
        assert response.status_code == 200 and response.headers["content-type"].startswith(kind)
