"""Sessões em memória: reiniciar o servidor encerra todas."""
import secrets
import time


class Sessions:
    def __init__(self, ttl: int = 900, clock=time.time):
        self._ttl = ttl
        self._clock = clock
        self._last_use: dict[str, float] = {}

    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        self._last_use[token] = self._clock()
        return token

    def valid(self, token: str) -> bool:
        last = self._last_use.get(token)
        return last is not None and self._clock() - last < self._ttl

    def touch(self, token: str) -> None:
        if self.valid(token):  # nunca ressuscita uma sessão expirada
            self._last_use[token] = self._clock()

    def drop(self, token: str) -> None:
        self._last_use.pop(token, None)
