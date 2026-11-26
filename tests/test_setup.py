import pyotp

from controle import setup
from controle.config import load

SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def test_assistente_do_comeco_ao_fim(tmp_path, monkeypatch):
    passwords = iter(["senha de teste longa", "senha de teste longa", "teste123"])

    def answer(prompt):
        return "https://pc.exemplo.ts.net/" if "Endereço" in prompt else pyotp.TOTP(SECRET).now()

    monkeypatch.setattr(setup, "DATA_DIR", tmp_path)
    monkeypatch.setattr(setup, "getpass", lambda prompt: next(passwords))
    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(pyotp, "random_base32", lambda: SECRET)

    setup.main()

    cfg = load(tmp_path)
    assert (cfg.totp_secret, cfg.vnc_password, cfg.origin) == (SECRET, "teste123", "https://pc.exemplo.ts.net")
