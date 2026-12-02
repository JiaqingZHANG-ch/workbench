from pathlib import Path

from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config


def client(monkeypatch, map_html):
    cfg = Config(Path("a"), Path("b"), map_html, Path("c"), Path("d"), "V", map_storage_key="k-v1", map_progress_json=map_html.parent / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    return TestClient(api.app)


def test_static_no_cache(tmp_path, monkeypatch):
    r = client(monkeypatch, tmp_path / "m.html").get("/app.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def test_config_public(tmp_path, monkeypatch):
    r = client(monkeypatch, tmp_path / "m.html").get("/api/config/public")
    assert r.json() == {"vault_name": "V", "map_storage_key": "k-v1"}
