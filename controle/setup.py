"""Assistente de configuração: python -m controle.setup

Salva a senha do VNC e o endereço, e mostra o código para cadastrar o iPhone.
"""
import sys
from getpass import getpass

from controle.auth import new_enrollment
from controle.config import DATA_DIR, Config, load, save


def _current() -> Config | None:
    try:
        return load(DATA_DIR)
    except Exception:  # primeira vez, ou arquivo ilegível: pergunta tudo de novo
        return None


def main() -> None:
    old = _current()
    keep = " [Enter mantém]" if old else ""
    vnc_password = getpass(f"Senha do VNC (Legacy, a mesma do TightVNC){keep}: ") or (old and old.vnc_password)
    if not vnc_password:
        sys.exit("A senha do VNC é obrigatória.")
    origin = input(f"Endereço do app (ex.: https://meu-pc.nome-da-rede.ts.net){keep}: ").strip().rstrip("/")
    origin = origin or (old.origin if old else "")
    if not origin.startswith("https://"):
        sys.exit("O endereço precisa começar com https://")

    save(Config(vnc_password, origin, DATA_DIR))
    code = new_enrollment(DATA_DIR)
    print(f"\nConfiguração salva em {DATA_DIR}")
    print("No iPhone: abra o app, toque em \"Cadastrar este iPhone\" e digite o código.")
    print("Ele vale 10 minutos e um único uso.\n")
    print(f"    CÓDIGO: {code}\n")


if __name__ == "__main__":
    main()
