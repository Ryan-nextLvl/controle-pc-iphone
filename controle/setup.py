"""Assistente de configuração: python -m controle.setup"""
import sys
from getpass import getpass

import pyotp
import qrcode
from argon2 import PasswordHasher

from controle.config import DATA_DIR, Config, save


def main() -> None:
    password = getpass("Senha do app (mínimo 12 caracteres): ")
    if len(password) < 12:
        sys.exit("Senha curta demais.")
    if getpass("Repita a senha do app: ") != password:
        sys.exit("As senhas não conferem.")
    vnc_password = getpass("Senha do VNC (Legacy, a mesma do TightVNC): ")
    origin = input("Endereço do app (ex.: https://meu-pc.nome-da-rede.ts.net): ").strip().rstrip("/")
    if not origin.startswith("https://"):
        sys.exit("O endereço precisa começar com https://")

    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name="dono", issuer_name="Controle PC")
    print("\nNo app autenticador do iPhone, leia este QR:\n")
    qr = qrcode.QRCode(border=2)
    qr.add_data(uri)
    qr.print_ascii(invert=True)
    if not pyotp.TOTP(secret).verify(input("Digite o código de 6 dígitos: ").strip(), valid_window=1):
        sys.exit("Código errado. Nada foi salvo.")

    save(Config(PasswordHasher().hash(password), secret, vnc_password, origin, DATA_DIR))
    (DATA_DIR / "state.json").unlink(missing_ok=True)
    print(f"Configuração salva em {DATA_DIR}")


if __name__ == "__main__":
    main()
