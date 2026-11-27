from controle.config import Config, load, save


def test_roundtrip_sem_segredo_em_texto_puro(tmp_path):
    cfg = Config("s3nhaVNC", "https://pc.exemplo.ts.net", tmp_path)
    save(cfg)
    assert "s3nhaVNC" not in (tmp_path / "config.json").read_text()
    assert load(tmp_path) == cfg
