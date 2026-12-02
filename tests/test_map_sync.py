import json
from pathlib import Path

from fastapi.testclient import TestClient

from workbench import api, map_sync
from workbench.config import Config


def f(saved, **kw):
    p = {"start": "2026-11-22", **kw}
    return {"savedAt": saved, "progress": p, "summary": saved}


OLD, NEW = "2026-11-23T10:00:00+00:00", "2026-11-23T11:00:00+00:00"


def test_merge_never_loses_done():
    m = map_sync.merge(f(OLD, done={"w1d1": True, "w1d2": True}), f(NEW, done={"w1d3": True}))
    assert set(m["progress"]["done"]) == {"w1d1", "w1d2", "w1d3"}


def test_merge_wrong_is_union():
    m = map_sync.merge(f(NEW, wrong=["a", "b"]), f(OLD, wrong=["b", "c"]))
    assert sorted(m["progress"]["wrong"]) == ["a", "b", "c"]


def test_merge_picks_newer_side_per_day():
    old = f(OLD, picks={"w1d1": [0], "w1d2": [1]}, open={"w1d1": "旧"})
    new = f(NEW, picks={"w1d1": [2]}, open={"w1d3": "新"})
    m = map_sync.merge(old, new)
    assert m["progress"]["picks"] == {"w1d1": [2], "w1d2": [1]}
    assert m["progress"]["open"] == {"w1d1": "旧", "w1d3": "新"}
    assert m["savedAt"] == NEW
    # 旧的一边反而更新时，它的天赢
    assert map_sync.merge(new, old)["progress"]["picks"]["w1d1"] == [2]


def test_merge_start_takes_earlier():
    a, b = f(OLD), f(NEW)
    b["progress"]["start"] = "2026-11-20"
    assert map_sync.merge(a, b)["progress"]["start"] == "2026-11-20"


def test_write_backs_up_and_is_atomic(tmp_path):
    p = tmp_path / "p.json"
    first = map_sync.write(p, f(OLD, done={"w1d1": True}))
    map_sync.write(p, f(NEW, done={"w1d2": True}))
    assert map_sync.read(tmp_path / "p.json.bak") == first
    assert sorted(x.name for x in tmp_path.iterdir()) == ["p.json", "p.json.bak"]


def client(monkeypatch, tmp_path):
    cfg = Config(Path("a"), Path("b"), Path("m"), Path("c"), Path("d"), "V",
                 map_progress_json=tmp_path / "progress.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    return TestClient(api.app)


def test_get_404_without_file(tmp_path, monkeypatch):
    assert client(monkeypatch, tmp_path).get("/api/map/progress").status_code == 404


def test_merge_cleared_level_never_uncleared():
    m = map_sync.merge(f(OLD, done={"w1d1": True}), f(NEW, done={"w1d1": False}))
    assert m["progress"]["done"]["w1d1"] is True


def test_concurrent_writes_keep_both(tmp_path, monkeypatch):
    import threading
    import time
    real = map_sync.merge

    def slow(o, n):
        time.sleep(0.2)  # 把读-合并-写之间的窗口拉大，没锁就一定丢
        return real(o, n)

    monkeypatch.setattr(map_sync, "merge", slow)
    p = tmp_path / "p.json"
    ts = [threading.Thread(target=map_sync.write, args=(p, f(NEW, done={k: True}))) for k in ("a", "b")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert set(map_sync.read(p)["progress"]["done"]) == {"a", "b"}


def test_locked_file_is_not_overwritten(tmp_path, monkeypatch):
    # 文件被别的程序占着读不了时，返回 503，原文件原样保留，不当坏文件覆盖
    c = client(monkeypatch, tmp_path)
    p = tmp_path / "progress.json"
    p.write_text(json.dumps(f(OLD, done={"w1d1": True})), encoding="utf-8")
    before = p.read_bytes()
    real = Path.read_text

    def locked(self, *a, **kw):
        if self == p:
            raise PermissionError("locked")
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "read_text", locked)
    assert c.get("/api/map/progress").status_code == 503
    monkeypatch.setattr(Path, "read_text", real)
    assert p.read_bytes() == before
    assert not list(tmp_path.glob("*.corrupt-*.bak"))


def test_merge_done_side_wins_day():
    old = f(OLD, done={"w2d1": True}, picks={"w2d1": [1]}, open={"w2d1": "答完"})
    new = f(NEW, picks={"w2d1": [0]}, open={"w2d1": "半截"})  # 旧标签页，存得晚但没过关
    m = map_sync.merge(old, new)["progress"]
    assert m["picks"]["w2d1"] == [1] and m["open"]["w2d1"] == "答完"


def test_merge_done_side_wins_day_reverse():
    stored = f(NEW, picks={"w2d1": [0]})  # 文件里的更新，但没过关
    incoming = f(OLD, done={"w2d1": True}, picks={"w2d1": [1]})  # 这次存进来的过了关，savedAt 却更早
    assert map_sync.merge(stored, incoming)["progress"]["picks"]["w2d1"] == [1]


def test_merge_both_or_neither_done_newer_wins():
    for done in ({}, {"w2d1": True}):
        old = f(OLD, done=done, picks={"w2d1": [1]})
        new = f(NEW, done=done, picks={"w2d1": [0]})
        assert map_sync.merge(old, new)["progress"]["picks"]["w2d1"] == [0]
        assert map_sync.merge(new, old)["progress"]["picks"]["w2d1"] == [0]
