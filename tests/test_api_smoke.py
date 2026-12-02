from pathlib import Path

from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config


def test_pages_and_apis_ok(tmp_path, monkeypatch):
    (tmp_path / "courses").mkdir()
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html",
                 tmp_path / "courses", tmp_path / "w.db", "V", map_storage_key="k", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    for url in ("/", "/api/today", "/api/week", "/api/review", "/api/gym/next", "/api/config/public"):
        assert c.get(url).status_code == 200, url
    assert "app.js" in c.get("/").text


def test_log_done_roundtrip(tmp_path, monkeypatch):
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html",
                 tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    body = {"day": "2026-11-24", "start": "14:00", "title": "模式识别 复习"}
    assert c.post("/api/log/done", json=body).status_code == 200
    got = c.get("/api/log", params={"start": "2026-11-24", "end": "2026-11-24"}).json()
    assert [(r["kind"], r["start"], r["title"]) for r in got] == [("done", "14:00", "模式识别 复习")]
    assert c.post("/api/log/done", json={**body, "done": False}).status_code == 200
    assert c.get("/api/log", params={"start": "2026-11-24", "end": "2026-11-24"}).json() == []
    assert c.post("/api/log/done", json={**body, "title": " "}).status_code == 400
    assert c.post("/api/log/questions/99/resolve").status_code == 404


def test_cross_site_writes_are_refused_and_mock_data_not_served(tmp_path, monkeypatch):
    (tmp_path / "courses").mkdir()
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    evil = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
    assert c.post("/api/replan/undo", headers=evil).status_code == 403  # 别的网页偷偷点「撤销重排」
    assert c.post("/api/log/done", json={"title": "x"}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    own = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    assert c.post("/api/log/done", json={"title": "x"}, headers=own).status_code != 403  # 自己的页面照常
    assert c.get("/api/today", headers=evil).status_code == 200  # 只拦写，不拦读
    assert c.get("/_mock/").status_code == 404 and c.get("/_mock/today.json").status_code == 404


def test_route_endpoint(tmp_path, monkeypatch):
    from workbench import route
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    fake = {"steps": [], "done": 3, "total": 9, "next": {"kind": "code", "id": "py04", "title": "运算"}, "missing": [], "dup": []}
    monkeypatch.setattr(route, "status", lambda cfg, exps: fake)
    r = TestClient(api.app).get("/api/route")
    assert r.status_code == 200 and r.json() == fake


def test_dns_rebinding_host_is_refused(tmp_path, monkeypatch):
    # 恶意域名解析到 127.0.0.1：浏览器带的是 Host: evil.com，读和写都不给；本机和 Tailscale（手机）照常
    (tmp_path / "courses").mkdir()
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.get("/api/today", headers={"Host": "evil.com:8790"}).status_code == 403
    for ok in ("localhost:8790", "127.0.0.1:8790", "[::1]:8790", "laptop.tail1234.ts.net"):
        assert c.get("/api/today", headers={"Host": ok}).status_code == 200, ok


def test_review_toggle_rewrites_skills(tmp_path, monkeypatch):
    course_dir = tmp_path / "courses" / "模式识别"
    course_dir.mkdir(parents=True)
    rev = course_dir / "复习进度.md"
    rev.write_text("- [ ] [[模式识别｜从零复习 01 贝叶斯|01 贝叶斯决策]]\n", encoding="utf-8")
    cfg = Config(
        tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html",
        tmp_path / "courses", tmp_path / "w.db", "V",
        map_progress_json=tmp_path / "04-AI学习" / "前线训练地图进度.json",
        vault_dir=tmp_path,
        practice_dir=tmp_path / "empty_practice",
    )
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    r = c.post("/api/review/toggle", json={
        "path": str(rev), "line_no": 1, "text": "[[模式识别｜从零复习 01 贝叶斯|01 贝叶斯决策]]", "done": True,
    })
    assert r.status_code == 200
    ledger = tmp_path / "03-实习" / "技能清单.md"
    assert ledger.is_file()
    assert "01 贝叶斯决策" in ledger.read_text(encoding="utf-8")
