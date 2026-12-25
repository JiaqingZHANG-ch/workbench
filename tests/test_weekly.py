import json
import re
import threading
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from workbench import weekly

FIX = Path(__file__).parent / "fixtures" / "trending_weekly.html"
DAY = date(2026, 11, 23)  # 周一，ISO 2026-W48


def cfg(tmp_path):
    return NS(map_progress_json=tmp_path / "p.json")


def test_week_id():
    assert weekly.week_id(DAY) == "2026-W48"
    assert weekly.week_id(date(2027, 1, 1)) == "2026-W53"


def test_parse_real_trending_page():
    rows = weekly.parse_trending(FIX.read_text(encoding="utf-8"))
    assert len(rows) >= 10
    assert rows[0]["repo"] == "backnotprop/plannotator"
    assert rows[0]["lang"] == "TypeScript"
    assert rows[0]["stars_week"] == 2815
    assert rows[0]["desc"].startswith("The workspace to stay in the loop")
    assert all(r["repo"].count("/") == 1 for r in rows)


def test_parse_row_without_desc_or_lang():
    html = '<article class="Box-row"><h2><a href="/a/b" class="Link">a / b</a></h2></article>'
    assert weekly.parse_trending(html) == [{"repo": "a/b", "desc": "", "lang": "", "stars_week": 0}]


class Fake:
    """假 Claude：parse 按 output_format 回 GitHub 或大事；create 模拟一次 pause_turn 再出结果。"""

    def __init__(self, fail_news=False):
        self.creates = 0
        self.fail_news = fail_news
        self.messages = NS(create=self.create, parse=self.parse)

    def create(self, **kw):
        if self.fail_news:
            raise RuntimeError("search down")
        self.creates += 1
        if self.creates == 1:
            return NS(stop_reason="pause_turn", content=[NS(type="server_tool_use")])
        return NS(stop_reason="end_turn", content=[NS(type="text", text="本周：某某发布了新模型 https://ex.com/a", citations=None)])

    def parse(self, output_format, **kw):
        if output_format is weekly.Picks:
            items = [weekly.Pick(repo="backnotprop/plannotator", summary="一句", what="干嘛", who="谁",
                                 why_hot="为什么", start="怎么上手"),
                     weekly.Pick(repo="not/in-page", summary="x", what="x", who="x", why_hot="x", start="x")]
            return NS(parsed_output=weekly.Picks(items=items))
        items = [weekly.Event(title="新模型发布", date="2026-11-23", what="发生了", why="重要",
                              meaning="意味着", sources=["https://ex.com/a"]),
                 weekly.Event(title="上周二", date="2026-11-17", what="x", why="x", meaning="x", sources=["https://ex.com/c"]),
                 weekly.Event(title="旧闻", date="2026-10-01", what="x", why="x", meaning="x", sources=["https://ex.com/b"]),
                 weekly.Event(title="没来源", date="2026-11-23", what="x", why="x", meaning="x", sources=[])]
        return NS(parsed_output=weekly.Events(items=items))


def page_fetch(url):
    if "trending" in url:
        return FIX.read_text(encoding="utf-8")
    return "# README\nhello"


def test_generate_writes_json_and_md(tmp_path):
    c = cfg(tmp_path)
    out = weekly.generate(c, client=Fake(), fetch=page_fetch, today=DAY)
    gh = out["github"]["items"]
    assert [g["repo"] for g in gh] == ["backnotprop/plannotator"]  # 页面上没有的仓库被丢掉
    assert gh[0]["stars_week"] == 2815 and gh[0]["url"] == "https://github.com/backnotprop/plannotator"
    assert [n["title"] for n in out["news"]["items"]] == ["新模型发布", "上周二"]  # 过去 7 天都算；旧闻和没来源的被丢掉
    d = weekly.week_dir(c)
    assert json.loads((d / "2026-W48.json").read_text(encoding="utf-8"))["week"] == "2026-W48"
    md = (d / "2026-W48.md").read_text(encoding="utf-8")
    assert "backnotprop/plannotator" in md and "新模型发布" in md and "https://ex.com/a" in md


def test_github_down_still_makes_news(tmp_path):
    def fetch(url):
        raise OSError("github down")
    out = weekly.generate(cfg(tmp_path), client=Fake(), fetch=fetch, today=DAY)
    assert "error" in out["github"]
    assert out["news"]["items"]


def test_everything_fails_writes_nothing(tmp_path):
    c = cfg(tmp_path)
    def fetch(url):
        raise OSError("down")
    with pytest.raises(weekly.Failed):
        weekly.generate(c, client=Fake(fail_news=True), fetch=fetch, today=DAY)
    assert not weekly.week_dir(c).exists() or not any(weekly.week_dir(c).iterdir())


def test_no_key(tmp_path, monkeypatch):
    monkeypatch.setattr(weekly.chat, "_key", lambda: None)
    with pytest.raises(weekly.chat.NoKey):
        weekly.generate(cfg(tmp_path), fetch=page_fetch, today=DAY)


def test_state_ready_and_previous(tmp_path):
    c = cfg(tmp_path)
    d = weekly.week_dir(c)
    d.mkdir()
    (d / "2026-W47.json").write_text(json.dumps({"week": "2026-W47"}), encoding="utf-8")
    s = weekly.state(c, today=DAY)
    assert s["state"] == "none" and s["previous"]["week"] == "2026-W47"
    (d / "2026-W48.json").write_text(json.dumps({"week": "2026-W48"}), encoding="utf-8")
    assert weekly.state(c, today=DAY)["state"] == "ready"


def test_start_runs_one_thread_and_records_error(tmp_path, monkeypatch):
    gate = threading.Event()
    calls = []

    def slow(c, **kw):
        calls.append(1)
        gate.wait(5)
        raise weekly.chat.NoKey("还没设置 ANTHROPIC_API_KEY")

    monkeypatch.setattr(weekly, "generate", slow)
    monkeypatch.setattr(weekly.events, "publish", lambda k: None)
    c = cfg(tmp_path)
    assert weekly.start(c, today=DAY) is True
    assert weekly.start(c, today=DAY) is False
    assert weekly.state(c, today=DAY)["state"] == "working"
    gate.set()
    weekly._thread.join(5)
    s = weekly.state(c, today=DAY)
    assert len(calls) == 1
    assert s["state"] == "error" and "ANTHROPIC_API_KEY" in s["error"]


def test_api_auto_starts_once(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api

    c = cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    started = []
    monkeypatch.setattr(weekly, "start", lambda cf, today=None: started.append(1) or True)
    monkeypatch.setattr(weekly, "_tried", None)
    monkeypatch.setattr(weekly, "_error", None)
    t = TestClient(api.app)
    assert t.get("/api/weekly").json()["state"] == "none"
    t.get("/api/weekly")
    assert started == [1]  # 同一周只自动开始一次
    t.post("/api/weekly/refresh")
    assert started == [1, 1]


def test_week_page_has_no_nutrition_badge():
    # 本周页当天简报不放营养标签，从标题认数会认错
    src = (Path(__file__).parent.parent / "web" / "pages" / "week.js").read_text(encoding="utf-8")
    assert re.findall(r"kcal|g prot|L eau", src) == []
