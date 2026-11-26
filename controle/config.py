"""Configuração em disco. Os segredos são cifrados com o DPAPI do Windows."""
import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

import win32crypt

DATA_DIR = Path(os.environ.get("CONTROLE_DATA_DIR", r"C:\ProgramData\ControlePC"))
# Escopo de máquina: o serviço roda com outra conta e precisa decifrar.
# Quem impede outros usuários de ler o arquivo são as permissões da pasta.
_MACHINE_SCOPE = 0x4


@dataclass
class Config:
    password_hash: str
    totp_secret: str
    vnc_password: str
    origin: str
    data_dir: Path


def protect(data: bytes) -> bytes:
    return win32crypt.CryptProtectData(data, None, None, None, None, _MACHINE_SCOPE)


def unprotect(data: bytes) -> bytes:
    return win32crypt.CryptUnprotectData(data, None, None, None, _MACHINE_SCOPE)[1]


def _seal(text: str) -> str:
    return base64.b64encode(protect(text.encode())).decode()


def _open(text: str) -> str:
    return unprotect(base64.b64decode(text)).decode()


def save(cfg: Config) -> None:
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    stored = {
        "password_hash": cfg.password_hash,
        "totp_secret": _seal(cfg.totp_secret),
        "vnc_password": _seal(cfg.vnc_password),
        "origin": cfg.origin,
    }
    (cfg.data_dir / "config.json").write_text(json.dumps(stored, indent=2), encoding="utf-8")


def load(data_dir: Path) -> Config:
    stored = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return Config(
        stored["password_hash"],
        _open(stored["totp_secret"]),
        _open(stored["vnc_password"]),
        stored["origin"],
        data_dir,
    )
