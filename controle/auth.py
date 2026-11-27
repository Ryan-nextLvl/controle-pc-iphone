"""Entrada com Face ID (passkey/WebAuthn), com atraso crescente contra insistência."""
import hashlib
import hmac
import json
import math
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import webauthn
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorAttachment,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    UserVerificationRequirement,
)

from controle.config import Config

ENROLL_TTL = 600
CHALLENGE_TTL = 120
_MAX_CHALLENGES = 20
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I/L


class Denied(Exception):
    def __init__(self, retry_after: int = 0):
        super().__init__("recusado")
        self.retry_after = retry_after


class Blocked(Denied):
    """Ainda em espera por erros anteriores: nada é conferido."""


def _delay(failures: int) -> int:
    if failures < 5:
        return 2 ** (failures - 1)
    return min(300 * 2 ** min(failures - 5, 10), 3600)


def _digest(code: str) -> str:
    clean = "".join(c for c in code.upper() if c.isalnum())
    return hashlib.sha256(clean.encode()).hexdigest()


def _read(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def new_enrollment(data_dir: Path, clock=time.time) -> str:
    """Código de cadastro (só quem administra o PC chega aqui). Apaga o iPhone anterior."""
    code = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in ("passkey.json", "state.json"):
        (data_dir / name).unlink(missing_ok=True)
    (data_dir / "enroll.json").write_text(json.dumps({"hash": _digest(code), "expires": clock() + ENROLL_TTL}))
    return f"{code[:4]}-{code[4:]}"


class Authenticator:
    def __init__(self, cfg: Config, clock=time.time):
        self._origin = cfg.origin
        self._rp_id = urlsplit(cfg.origin).hostname
        self._clock = clock
        self._lock = threading.Lock()
        self._challenges: dict[bytes, float] = {}
        self._state = cfg.data_dir / "state.json"
        self._passkey = cfg.data_dir / "passkey.json"
        self._enroll = cfg.data_dir / "enroll.json"
        state = _read(self._state) or {}
        self.failures = state.get("failures", 0)
        self._locked_until = state.get("locked_until", 0)

    def retry_after(self) -> int:
        """Segundos de bloqueio que ainda faltam (0 = pode tentar)."""
        return max(0, math.ceil(self._locked_until - self._clock()))

    # ---------- cadastro ----------

    def start_enrollment(self, code: str) -> str:
        with self._lock:
            self._check_code(code)
            return webauthn.options_to_json(webauthn.generate_registration_options(
                rp_id=self._rp_id,
                rp_name="Controle PC",
                user_id=b"dono",
                user_name="dono",
                challenge=self._new_challenge(),
                authenticator_selection=AuthenticatorSelectionCriteria(
                    authenticator_attachment=AuthenticatorAttachment.PLATFORM,
                    user_verification=UserVerificationRequirement.REQUIRED,
                ),
            ))

    def finish_enrollment(self, code: str, credential: dict) -> None:
        with self._lock:
            self._check_code(code)
            try:
                verified = webauthn.verify_registration_response(
                    credential=credential,
                    expected_challenge=self._use_challenge(credential),
                    expected_rp_id=self._rp_id,
                    expected_origin=self._origin,
                    require_user_verification=True,
                )
            except Exception:  # qualquer resposta que não passe na conferência é recusa
                self._fail()
            self._save_passkey(verified.credential_id, verified.credential_public_key, verified.sign_count)
            self._enroll.unlink(missing_ok=True)  # um uso só
            self._succeed()

    # ---------- entrada ----------

    def start_login(self) -> str:
        with self._lock:
            self._refuse_if_blocked()
            stored = _read(self._passkey)
            if not stored:
                raise Denied()
            return webauthn.options_to_json(webauthn.generate_authentication_options(
                rp_id=self._rp_id,
                challenge=self._new_challenge(),
                allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(stored["id"]))],
                user_verification=UserVerificationRequirement.REQUIRED,
            ))

    def finish_login(self, credential: dict) -> None:
        with self._lock:
            self._refuse_if_blocked()
            stored = _read(self._passkey)
            try:
                if credential["id"] != stored["id"]:
                    raise ValueError("aparelho desconhecido")
                verified = webauthn.verify_authentication_response(
                    credential=credential,
                    expected_challenge=self._use_challenge(credential),
                    expected_rp_id=self._rp_id,
                    expected_origin=self._origin,
                    credential_public_key=base64url_to_bytes(stored["public_key"]),
                    credential_current_sign_count=stored["sign_count"],
                    require_user_verification=True,
                )
            except Exception:
                self._fail()
            self._save_passkey(base64url_to_bytes(stored["id"]), base64url_to_bytes(stored["public_key"]),
                               verified.new_sign_count)
            self._succeed()

    # ---------- interno (sempre com o lock) ----------

    def _refuse_if_blocked(self) -> None:
        if self.retry_after():
            raise Blocked(self.retry_after())

    def _check_code(self, code: str) -> None:
        self._refuse_if_blocked()
        pending = _read(self._enroll)
        if not (pending and self._clock() < pending["expires"]
                and hmac.compare_digest(pending["hash"], _digest(code))):
            self._fail()

    def _new_challenge(self) -> bytes:
        challenge = secrets.token_bytes(32)
        self._challenges[challenge] = self._clock() + CHALLENGE_TTL
        while len(self._challenges) > _MAX_CHALLENGES:  # pedidos sem login não enchem a memória
            del self._challenges[next(iter(self._challenges))]
        return challenge

    def _use_challenge(self, credential: dict) -> bytes:
        client = json.loads(base64url_to_bytes(credential["response"]["clientDataJSON"]))
        challenge = base64url_to_bytes(client["challenge"])
        if self._clock() >= self._challenges.pop(challenge, 0):  # uso único e com prazo
            raise ValueError("desafio desconhecido ou vencido")
        return challenge

    def _fail(self):
        self.failures += 1
        self._locked_until = self._clock() + _delay(self.failures)
        self._save_state()
        raise Denied(_delay(self.failures))

    def _succeed(self) -> None:
        self.failures, self._locked_until = 0, 0
        self._save_state()

    def _save_passkey(self, ident: bytes, public_key: bytes, sign_count: int) -> None:
        self._passkey.write_text(json.dumps({
            "id": bytes_to_base64url(ident),
            "public_key": bytes_to_base64url(public_key),
            "sign_count": sign_count,
        }))

    def _save_state(self) -> None:
        self._state.parent.mkdir(parents=True, exist_ok=True)
        self._state.write_text(json.dumps({"failures": self.failures, "locked_until": self._locked_until}))
