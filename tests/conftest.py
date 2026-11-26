import pyotp
import pytest
from argon2 import PasswordHasher

from controle.config import Config

PASSWORD = "uma senha bem longa"
SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
ORIGIN = "https://pc.exemplo.ts.net"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def cfg(tmp_path):
    hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    return Config(hasher.hash(PASSWORD), SECRET, "s3nhaVNC", ORIGIN, tmp_path)


def code_at(when: float) -> str:
    return pyotp.TOTP(SECRET).at(int(when))


def login(client, clock, password=PASSWORD, code=None):
    return client.post(
        "/api/login",
        json={"password": password, "code": code or code_at(clock.now)},
        headers={"origin": ORIGIN},
    )
