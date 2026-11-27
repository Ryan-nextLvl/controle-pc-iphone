import json

from controle import setup
from controle.auth import Authenticator
from controle.config import load


def run(monkeypatch, tmp_path, password, origin):
    monkeypatch.setattr(setup, "DATA_DIR", tmp_path)
    monkeypatch.setattr(setup, "getpass", lambda prompt: password)
    monkeypatch.setattr("builtins.input", lambda prompt: origin)
    setup.main()


def test_assistente_salva_e_mostra_codigo_que_funciona(tmp_path, monkeypatch, capsys):
    run(monkeypatch, tmp_path, "teste123", "https://pc.exemplo.ts.net/")
    cfg = load(tmp_path)
    assert (cfg.vnc_password, cfg.origin) == ("teste123", "https://pc.exemplo.ts.net")
    code = capsys.readouterr().out.split("CÓDIGO: ")[1].split()[0]
    assert json.loads(Authenticator(cfg).start_enrollment(code))["challenge"]


def test_enter_mantem_o_que_ja_estava(tmp_path, monkeypatch):
    run(monkeypatch, tmp_path, "teste123", "https://pc.exemplo.ts.net")
    run(monkeypatch, tmp_path, "", "")
    cfg = load(tmp_path)
    assert (cfg.vnc_password, cfg.origin) == ("teste123", "https://pc.exemplo.ts.net")
