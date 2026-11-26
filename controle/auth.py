"""Senha + código de 6 dígitos, com atraso crescente contra força bruta."""
import hmac
import json
import math
import threading
import time
from dataclasses import dataclass

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from controle.config import Config

STEP = 30


@dataclass
class Result:
    ok: bool
    retry_after: int


def _delay(failures: int) -> int:
    if failures < 5:
        return 2 ** (failures - 1)
    return min(300 * 2 ** min(failures - 5, 10), 3600)


class Authenticator:
    def __init__(self, cfg: Config, clock=time.time):
        self._cfg = cfg
        self._clock = clock
        self._totp = pyotp.TOTP(cfg.totp_secret)
        self._hasher = PasswordHasher()
        self._lock = threading.Lock()
        self._path = cfg.data_dir / "state.json"
        state = json.loads(self._path.read_text()) if self._path.exists() else {}
        self.failures = state.get("failures", 0)
        self._locked_until = state.get("locked_until", 0)
        self._last_step = state.get("last_step", 0)

    def retry_after(self) -> int:
        """Segundos de bloqueio que ainda faltam (0 = pode tentar)."""
        return max(0, math.ceil(self._locked_until - self._clock()))

    def check(self, password: str, code: str) -> Result:
        # Sem o lock, pedidos simultâneos passariam todos antes do bloqueio.
        with self._lock:
            now = self._clock()
            if now < self._locked_until:
                return Result(False, math.ceil(self._locked_until - now))
            password_ok = self._password_ok(password)
            step = self._code_step(code, now)
            if password_ok and step is not None:
                self.failures, self._locked_until, self._last_step = 0, 0, step
                result = Result(True, 0)
            else:
                self.failures += 1
                self._locked_until = now + _delay(self.failures)
                result = Result(False, _delay(self.failures))
            self._save()
            return result

    def _password_ok(self, password: str) -> bool:
        try:
            return self._hasher.verify(self._cfg.password_hash, password)
        except (Argon2Error, InvalidHashError):
            return False

    def _code_step(self, code: str, now: float) -> int | None:
        code = "".join(code.split())
        current = int(now // STEP)
        for step in (current - 1, current, current + 1):
            expected = self._totp.at(step * STEP)
            if step > self._last_step and hmac.compare_digest(expected.encode(), code.encode()):
                return step
        return None

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps({
            "failures": self.failures,
            "locked_until": self._locked_until,
            "last_step": self._last_step,
        }))
