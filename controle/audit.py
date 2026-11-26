"""Registro de acessos: data, evento, IP e aparelho. Nunca teclas nem senhas."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _logger(data_dir: Path) -> logging.Logger:
    logger = logging.getLogger(f"controle.audit.{data_dir}")
    if not logger.handlers:
        data_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            data_dir / "acesso.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def audit(data_dir: Path, event: str, ip: str, agent: str) -> None:
    # IP e aparelho vêm do cliente: %r impede que forjem linhas no registro.
    _logger(data_dir).info("%s ip=%r aparelho=%r", event, ip[:60], agent[:200])
