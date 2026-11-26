from controle.config import Config, load, save


def test_roundtrip_sem_segredo_em_texto_puro(tmp_path):
    cfg = Config("$argon2id$x", "JBSWY3DPEHPK3PXP", "s3nhaVNC", "https://pc.exemplo.ts.net", tmp_path)
    save(cfg)
    raw = (tmp_path / "config.json").read_text()
    assert "JBSWY3DPEHPK3PXP" not in raw and "s3nhaVNC" not in raw
    assert load(tmp_path) == cfg
