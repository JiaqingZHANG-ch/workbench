"""主页卡片排法：读、存、格式不对就拒，读不到就当没排过（用默认）。"""
from fastapi.testclient import TestClient

from workbench import api, layout
from workbench.config import Config


def cfg(tmp_path):
    return Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "data" / "w.db", "V", map_progress_json=tmp_path / "mp.json")


CARDS = [{"id": "fr", "size": "m", "hidden": False}, {"id": "clock", "size": "s", "hidden": True}]


def test_never_saved_or_broken_file_reads_as_empty(tmp_path):
    c = cfg(tmp_path)
    assert layout.read(c) == {"cards": []}
    layout.path_for(c).parent.mkdir(parents=True)
    layout.path_for(c).write_text("{不是 json", encoding="utf-8")
    assert layout.read(c) == {"cards": []}


def test_write_then_read_back(tmp_path):
    c = cfg(tmp_path)
    layout.write(c, {"cards": CARDS})
    assert layout.read(c) == {"cards": CARDS}
    assert layout.path_for(c) == tmp_path / "data" / "home_layout.json"


def test_rejects_bad_shapes():
    assert layout.valid({"cards": CARDS})
    assert layout.valid({"cards": []})
    assert not layout.valid({"cards": [{"id": "fr", "size": "xl", "hidden": False}]})
    assert not layout.valid({"cards": [{"id": "fr", "size": "s"}]})
    assert not layout.valid({"cards": [CARDS[0], CARDS[0]]})  # 同一张卡出现两次
    assert not layout.valid({"cards": [{"id": "<script>", "size": "s", "hidden": False}]})
    assert not layout.valid({"cards": "fr"})
    assert not layout.valid([])


def test_api_round_trip(tmp_path, monkeypatch):
    c = cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    client = TestClient(api.app)
    assert client.get("/api/home/layout").json() == {"cards": []}
    assert client.put("/api/home/layout", json={"cards": CARDS}).json() == {"cards": CARDS}
    assert client.get("/api/home/layout").json() == {"cards": CARDS}
    assert client.put("/api/home/layout", json={"cards": [{"id": "fr"}]}).status_code == 400
