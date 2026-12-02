import shutil
from datetime import date, datetime
from pathlib import Path

from workbench import map_sync, mcp_server, review
from workbench.config import Config
from workbench.gym import store
from workbench.gym.rules import load_exercises

FIX = Path(__file__).parent / "fixtures" / "courses"


def test_mcp_tools_shapes(tmp_path, monkeypatch):
    shutil.copytree(FIX, tmp_path / "courses")
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses",
                 tmp_path / "w.db", "V", map_progress_json=tmp_path / "p.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    with store.connect(cfg.db_path) as db:
        store.log_session(db, date.today(), "upper", False, [store.SetLog("db_bench", 1, 40.0, 8, False)])
    db.close()

    assert {"rows", "next", "now", "past", "error"} <= mcp_server.today().keys()
    assert len(mcp_server.week()["days"]) == 7
    g = mcp_server.gym_overview()
    assert {"next", "volume_4w", "recent"} <= g.keys() and g["recent"][0]["kind"] == "upper"
    h = mcp_server.gym_history()["sessions"]
    assert h[0]["sets"][0] == {"exercise_id": "db_bench", "zh": load_exercises()["db_bench"].zh, "set_no": 1,
                               "weight": 40.0, "reps": 8, "pain": False}
    assert mcp_server.gym_history("squat")["sessions"] == []

    jia = mcp_server.review_status("甲课")["courses"]
    assert len(jia) == 1 and jia[0]["todo"] == ["第二章 [[第二章笔记]]", "第三章 没有链接"]
    assert len(mcp_server.review_status()["courses"]) == 2
    assert mcp_server.write_review_checklist("甲课", ["第三章 没有链接", "第四章"]) == {"added": 1, "skipped": 1, "exam_written": False}
    assert "error" in mcp_server.write_review_checklist("丁课", ["x"])


def test_mcp_gym_tools_explain_missing_db(tmp_path, monkeypatch):
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "no.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    assert "error" in mcp_server.gym_overview() and "error" in mcp_server.gym_history()
    assert not cfg.db_path.exists()  # 只读打开，不会顺手建一个空库


def test_mcp_runs_from_other_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mcp_server.mcp, "run", lambda: None)
    mcp_server.main()
    assert Path.cwd() == mcp_server.ROOT and (Path.cwd() / "pyproject.toml").is_file()


def _cfg(tmp_path, monkeypatch):
    shutil.copytree(FIX, tmp_path / "courses")
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    return cfg


def test_write_checklist_bad_exam_is_chinese(tmp_path, monkeypatch):
    _cfg(tmp_path, monkeypatch)
    for bad in ("2026/12/15", "20261215", "2026-13-40"):
        assert mcp_server.write_review_checklist("乙课", ["x"], bad) == {"error": "exam 要写成 YYYY-MM-DD"}
    assert mcp_server.write_review_checklist("乙课", ["x"], "2027-01-01")["exam_written"] is True


def test_write_checklist_locked_file(tmp_path, monkeypatch):
    _cfg(tmp_path, monkeypatch)

    def locked(*a):
        raise PermissionError("被占着")

    monkeypatch.setattr(review.os, "replace", locked)
    assert "稍后再试" in mcp_server.write_review_checklist("甲课", ["第四章"])["error"]


def test_gym_history_days_clamped(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    store.connect(cfg.db_path).close()
    for d in (0, -5, 10**9):
        assert mcp_server.gym_history(days=d) == {"sessions": []}


def test_today_row_past_midnight(monkeypatch):
    class At2330(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 23, 23, 30).astimezone()

    rows = [["08:00", "09:00", "课", "x"], ["23:00", "00:30", "睡前阅读", "x"]]
    monkeypatch.setattr(mcp_server, "datetime", At2330)
    monkeypatch.setattr(mcp_server, "load_config", lambda: None)
    monkeypatch.setattr(mcp_server, "today_view", lambda cfg, now: {"rows": rows})
    v = mcp_server.today()
    assert v["now"] == [rows[1]] and v["past"] == [rows[0]]


def test_today_empty_end_is_half_hour(monkeypatch):
    rows = [["22:00", "", "睡觉", "life"]]
    monkeypatch.setattr(mcp_server, "load_config", lambda: None)
    monkeypatch.setattr(mcp_server, "today_view", lambda cfg, now: {"rows": rows})
    for hm, now, past in (((21, 50), [], []), ((22, 10), rows, []), ((22, 40), [], rows)):
        class At(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 11, 23, *hm).astimezone()

        monkeypatch.setattr(mcp_server, "datetime", At)
        v = mcp_server.today()
        assert (v["now"], v["past"]) == (now, past), hm


def test_mcp_log_tools(tmp_path, monkeypatch):
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses",
                 tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    assert "id" in mcp_server.log_done("复习完第三章", course="模式识别")
    assert "id" in mcp_server.log_question("模式识别", "PCA 为什么要先中心化")
    assert "error" in mcp_server.log_done("  ")
    kinds = sorted(e["kind"] for e in mcp_server.recent_log()["entries"])
    assert kinds == ["done", "question"]


def test_mcp_remember_uses_claude_code_source(tmp_path, monkeypatch):
    from workbench.config import Config
    cfg = Config(tmp_path / "s.json", tmp_path / "o", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V",
                 memory_dir=tmp_path / "AI记忆", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    out = mcp_server.remember("规则", "按课和精力判断练不练", section="健身")
    assert out["new"] == "按课和精力判断练不练"
    assert "Claude Code）" in (tmp_path / "AI记忆" / "我的规则.md").read_text(encoding="utf-8")
    assert mcp_server.undo_remember() == {"file": "我的规则.md", "undone": "按课和精力判断练不练", "source": "Claude Code"}


def test_record_change_skips_calendar_when_not_configured(tmp_path, monkeypatch):
    from workbench import gcal
    cfg = Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    called = []
    monkeypatch.setattr(gcal, "sync", lambda *a, **kw: called.append(1) or {"error": "手机日历还没授权"})
    pair = [(None, ["19:00", "19:30", "复习"])]
    assert mcp_server.record_change(cfg, date.today().isoformat(), pair, "加一项", None, "test") is None
    assert called == []  # 没配 gcal_dir 就不去同步，也就不会报「手机日历还没授权」


def _fake_status(monkeypatch, tmp_path):
    from workbench import route
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    nxt = {"kind": "ai", "id": "p2", "title": "上下文窗口", "section": "地基", "href": "#/lesson?id=p2", "ready": True, "done": False}
    st = {"weeks": [{"n": 1, "title": "地基", "start": "2026-11-30", "goal": "懂 token", "x": 1}], "next": nxt, "week": 1, "done": 4,
          "total": 141, "stuck": False, "missing": ["w17d1"], "budget": 120, "code": {"passed": 2, "total": 9, "labs": 5, "levels": 3},
          "today": [{"kind": "ai", "id": "p2", "title": "上下文窗口", "min": 30, "href": "#x"}]}
    monkeypatch.setattr(route, "status", lambda cfg, exps, today=None: st)


def test_learning_route_has_week_and_today(tmp_path, monkeypatch):
    _fake_status(monkeypatch, tmp_path)
    assert mcp_server.learning_route() == {
        "week": {"n": 1, "title": "地基", "start": "2026-11-30", "goal": "懂 token"},
        "today": [{"kind": "ai", "id": "p2", "title": "上下文窗口", "min": 30}], "budget": 120,
        "next": {"kind": "ai", "id": "p2", "title": "上下文窗口"}, "done": 4, "total": 141, "stuck": False, "missing": ["w17d1"]}


def test_learning_progress_reads_route(tmp_path, monkeypatch):
    _fake_status(monkeypatch, tmp_path)
    assert mcp_server.learning_progress() == {"week": 1, "goal": "懂 token", "done": 4, "total": 141,
                                              "code": {"passed": 2, "total": 9, "labs": 5, "levels": 3}}


def _crash(monkeypatch, started):
    """工具里漏出一个意料之外的异常（11-29：旧进程读新配置 KeyError: 'map_html'，客户端只看到「Error executing tool」）。"""
    import asyncio

    import pytest
    from mcp.server.mcpserver.exceptions import ToolError

    def boom():
        raise KeyError("map_html")
    monkeypatch.setattr(mcp_server, "load_config", boom)
    monkeypatch.setattr(mcp_server, "STARTED", started)
    with pytest.raises(ToolError) as e:
        asyncio.run(mcp_server.mcp.call_tool("translations_todo", {}))
    return str(e.value)


def test_crash_reaches_client_with_real_error(monkeypatch):
    msg = _crash(monkeypatch, started=float("inf"))
    assert "KeyError" in msg and "map_html" in msg
    assert "重连" not in msg


def test_crash_in_stale_process_says_reconnect(monkeypatch):
    assert "重连" in _crash(monkeypatch, started=0.0)


def test_gym_overview_has_body(tmp_path, monkeypatch):
    from workbench.gym import body
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    body.connect(cfg.db_path).close()
    g = mcp_server.gym_overview()
    assert "body" in g and g["body"]["goal"] is None
    store.connect(tmp_path / "w.db").close()
