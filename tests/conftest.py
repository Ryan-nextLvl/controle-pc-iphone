import hashlib
import json
import os

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

from controle.auth import new_enrollment
from controle.config import Config

ORIGIN = "https://pc.exemplo.ts.net"
RP_ID = "pc.exemplo.ts.net"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class FakeFaceID:
    """Faz o papel do iPhone: cria a chave e assina os desafios de verdade."""

    def __init__(self, origin=ORIGIN, rp_id=RP_ID, verified=True):
        self.origin, self.rp_id = origin, rp_id
        self.flags = 0x05 if verified else 0x01  # presente + (rosto conferido)
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(16)
        self.count = 0

    def _client_data(self, kind, options):
        return json.dumps({"type": kind, "challenge": options["challenge"], "origin": self.origin}).encode()

    def _auth_data(self, flags, extra=b""):
        self.count += 1
        return hashlib.sha256(self.rp_id.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, "big") + extra

    def _wrap(self, **response):
        ident = bytes_to_base64url(self.id)
        return {"id": ident, "rawId": ident, "type": "public-key",
                "response": {k: bytes_to_base64url(v) for k, v in response.items()}}

    def create(self, options):
        point = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32, "big"), -3: point.y.to_bytes(32, "big")})
        attested = bytes(16) + len(self.id).to_bytes(2, "big") + self.id + cose
        data = self._auth_data(self.flags | 0x40, attested)
        return self._wrap(clientDataJSON=self._client_data("webauthn.create", options),
                          attestationObject=cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data}))

    def get(self, options):
        assert base64url_to_bytes(options["challenge"])
        client = self._client_data("webauthn.get", options)
        data = self._auth_data(self.flags)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return self._wrap(clientDataJSON=client, authenticatorData=data, signature=signature)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def cfg(tmp_path):
    return Config("s3nhaVNC", ORIGIN, tmp_path)


def post(client, path, body=None, **headers):
    return client.post(path, json=body, headers={"origin": ORIGIN, **headers})


def enroll(client, phone, code, **headers):
    options = post(client, "/api/enroll/options", {"code": code}, **headers)
    if options.status_code != 200:
        return options
    return post(client, "/api/enroll", {"code": code, "credential": phone.create(options.json())}, **headers)


def face_login(client, phone, **headers):
    options = post(client, "/api/login/options", **headers)
    if options.status_code != 200:
        return options
    return post(client, "/api/login", {"credential": phone.get(options.json())}, **headers)


def login(client, clock):
    """Cadastra um iPhone falso e deixa o cliente com sessão."""
    code = new_enrollment(client.app.state.cfg.data_dir, clock)
    return enroll(client, FakeFaceID(), code)
