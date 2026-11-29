import socket
import threading
from contextlib import contextmanager

import pytest
from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
from cryptography.hazmat.primitives.ciphers import Cipher, modes
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from conftest import ORIGIN, login
from controle.app import create_app
from controle.rfb import vnc_response

CHALLENGE = bytes(range(16))


def expected_response(password: str) -> bytes:
    """Mesma conta com outra biblioteca: DES é o TripleDES com chave de 8 bytes."""
    key = bytes(int(f"{b:08b}"[::-1], 2) for b in password.encode("latin-1")[:8].ljust(8, b"\0"))
    return Cipher(TripleDES(key), modes.ECB()).encryptor().update(CHALLENGE)


@contextmanager
def fake_vnc(password="s3nhaVNC"):
    """VNC falso: autentica (tipo 2) e depois devolve tudo o que receber."""
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        try:
            conn, _ = server.accept()
            with conn, conn.makefile("rb") as stream:
                conn.sendall(b"RFB 003.008\n")
                stream.read(12)
                conn.sendall(b"\x01\x02")
                stream.read(1)
                conn.sendall(CHALLENGE)
                ok = stream.read(16) == expected_response(password)
                conn.sendall(bytes([0, 0, 0, 0 if ok else 1]))
                while ok and (data := stream.read1(4096)):
                    conn.sendall(data)
        except OSError:
            pass

    threading.Thread(target=serve, daemon=True).start()
    try:
        yield server.getsockname()
    finally:
        server.close()


def make(cfg, clock, addr):
    client = TestClient(create_app(cfg, vnc_addr=addr, clock=clock), base_url=ORIGIN)
    login(client, clock)
    return client


def connect(client, origin=ORIGIN, token=None):
    token = client.cookies["session"] if token is None else token
    return client.websocket_connect("/ws", headers={"origin": origin, "cookie": f"session={token}"})


def handshake(ws) -> bytes:
    """Faz o papel do noVNC; devolve tudo o que o servidor mandou."""
    version = ws.receive_bytes()
    ws.send_bytes(b"RFB 003.008\n")
    types = ws.receive_bytes()
    ws.send_bytes(b"\x01")
    result = ws.receive_bytes()
    assert (version, types, result) == (b"RFB 003.008\n", b"\x01\x01", b"\0\0\0\0")
    return version + types + result


def close_code(ws) -> int:
    with pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_bytes()
    return closed.value.code


def test_resposta_vnc_confere_com_outra_biblioteca():
    for password in ("s3nhaVNC", "abc", "senhalongademais"):
        assert vnc_response(password, CHALLENGE) == expected_response(password)


def test_sem_sessao(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr), token="inventado") as ws:
        assert close_code(ws) == 4401


def test_origem_errada(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr), origin="https://mal.exemplo.com") as ws:
        assert close_code(ws) == 4403


def test_vnc_fora_do_ar(cfg, clock):
    with socket.create_server(("127.0.0.1", 0)) as unused:
        addr = unused.getsockname()
    with connect(make(cfg, clock, addr)) as ws:
        assert close_code(ws) == 4502


def test_senha_vnc_errada(cfg, clock):
    with fake_vnc(password="outra") as addr, connect(make(cfg, clock, addr)) as ws:
        assert close_code(ws) == 4502


def test_repassa_nos_dois_sentidos_sem_entregar_a_senha(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr)) as ws:
        received = handshake(ws)
        ws.send_bytes(b"\x01ola do celular")
        echo = ws.receive_bytes()
        assert echo == b"\x01ola do celular"
        assert cfg.vnc_password.encode() not in received + echo


def test_pedir_tela_nao_renova_a_sessao(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr)) as ws:
        handshake(ws)
        for _ in range(9):
            ws.send_bytes(b"\x03atualiza")
            ws.receive_bytes()
            clock.now += 100
        assert close_code(ws) == 4401


def test_teclado_e_ponteiro_renovam_a_sessao(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr)) as ws:
        handshake(ws)
        for kind in (b"\x04", b"\x05", b"\xff") * 4:
            clock.now += 600
            ws.send_bytes(kind + b"entrada")
            assert ws.receive_bytes() == kind + b"entrada"


def test_logout_encerra_a_conexao_aberta(cfg, clock):
    with fake_vnc() as addr:
        client = make(cfg, clock, addr)
        with connect(client) as ws:
            handshake(ws)
            client.post("/api/logout", headers={"origin": ORIGIN})
            assert close_code(ws) == 4401


def test_mede_tempo_de_cada_imagem_e_registra_ao_fechar(cfg, clock):
    with fake_vnc() as addr, connect(make(cfg, clock, addr)) as ws:
        handshake(ws)
        for _ in range(5):
            ws.send_bytes(b"\x03pede-imagem")
            ws.receive_bytes()
    log = (cfg.data_dir / "acesso.log").read_text(encoding="utf-8")
    stats = [line for line in log.splitlines() if "screen_stats" in line]
    assert stats and "quadros=4" in stats[-1]
    for field in ("pc_ms=", "ciclo_ms=", "kb="):
        assert field in stats[-1]
