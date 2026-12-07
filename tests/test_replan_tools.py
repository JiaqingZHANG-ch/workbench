"""对话框的重排工具：改今天的日程、记一笔 change、同步手机日历（这里用假的）、能撤销。"""
import json
from datetime import date

from fastapi.testclient import TestClient

from workbench import api, chat, gcal, mcp_server
from workbench.config import Config

TODAY = date.today().isoformat()
ROWS = [["19:00", "20:30", "EGG 滤波", "proj"], ["20:30", "21:15", "自由时间", "life"], ["22:30", "", "睡觉", "life"]]


def setup(tmp_path, monkeypatch):
    p = tmp_path / "日程.json"
    p.write_text(json.dumps({"updated": "x", "days": {TODAY: {"head": "", "rows": ROWS}, "2099-01-01": {"rows": []}}},
                            ensure_ascii=False), encoding="utf-8")
    (tmp_path / "给日程助手的话.md").write_text("# 给日程助手的话\n", encoding="utf-8")
    cfg = Config(p, tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", gcal_dir=tmp_path, map_progress_json=tmp_path / "mp.json")
    for mod in (mcp_server, api, chat):
        monkeypatch.setattr(mod, "load_config", lambda: cfg)
    synced = []
    monkeypatch.setattr(gcal, "sync", lambda day, pairs, descriptions=None, **kw: synced.append((day, pairs, descriptions)) or
                        {"updated": len(pairs), "created": 0, "deleted": 0})
    return p, synced


def rows(p):
    return json.loads(p.read_text(encoding="utf-8"))["days"][TODAY]["rows"]


def test_replan_today_push_logs_syncs_and_undoes(tmp_path, monkeypatch):
    p, synced = setup(tmp_path, monkeypatch)
    out = mcp_server.replan_today(reason="代码卡住了", push_start="19:00", push_title="EGG 滤波", minutes=30)
    assert out["moved"] == ["19:30 EGG 滤波", "21:00 自由时间"] and out["overflow"] == []
    assert out["calendar"] == {"updated": 2, "created": 0, "deleted": 0} and synced[0][0] == TODAY
    ch = mcp_server.recent_changes(1)["changes"]
    assert len(ch) == 1 and ch[0]["note"] == "代码卡住了" and ch[0]["source"] == "chat"
    back = mcp_server.undo_replan()
    assert rows(p) == ROWS and back["calendar"]["updated"] == 2 and len(mcp_server.recent_changes(1)["changes"]) == 2
    assert "error" in mcp_server.undo_replan()  # 没东西可撤了


def test_replan_today_ops_and_errors(tmp_path, monkeypatch):
    p, synced = setup(tmp_path, monkeypatch)
    out = mcp_server.replan_today(ops=[{"op": "add", "start": "21:30", "end": "22:00", "title": "洗澡", "kind": "life"}],
                                  descriptions={"洗澡": "洗完就上床。"})
    assert out["moved"] == ["21:30 洗澡"] and synced[-1][2] == {"洗澡": "洗完就上床。"}
    assert "error" in mcp_server.replan_today(push_start="09:00", push_title="不存在", minutes=5)
    assert "error" in mcp_server.replan_today()


def test_edit_schedule_logs_change_and_syncs_only_today(tmp_path, monkeypatch):
    p, synced = setup(tmp_path, monkeypatch)
    mcp_server.edit_schedule("move", TODAY, "19:00", title="EGG 滤波", to_day="2099-01-01", to_start="09:00", to_end="10:30")
    assert synced[-1][1] == [(ROWS[0], None)]  # 挪出今天 = 今天的日历删掉它
    n = len(synced)
    mcp_server.edit_schedule("add", "2099-01-01", "11:00", title="别的日子", end="12:00")
    assert len(synced) == n  # 不是今天就不同步
    assert len(mcp_server.recent_changes(1)["changes"]) == 1  # 记在改动那天（今天）；别的日子的改动记在那天


def test_api_undo_and_web_edit(tmp_path, monkeypatch):
    p, synced = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(api, "_bg", lambda f: f())  # 页面上的改动在后台线程同步日历；测试里直接跑
    c = TestClient(api.app)
    assert "error" in c.post("/api/replan/undo").json()
    r = c.post("/api/schedule/edit", json={"op": "update", "day": TODAY, "start": "19:00", "title": "EGG 滤波", "new_title": "EGG 写报告"})
    assert r.status_code == 200
    assert synced and synced[-1][1] == [(ROWS[0], ["19:00", "20:30", "EGG 写报告", "proj"])]


def test_chat_has_replan_tools_and_reads_rules(tmp_path, monkeypatch):
    p, _ = setup(tmp_path, monkeypatch)
    (tmp_path / "日程规则.md").write_text("# 日程规则\n- 2026-11-30：有课的早上默认坐 7:33\n", encoding="utf-8")
    seen = {}

    class C:
        def __init__(self):
            from types import SimpleNamespace as N
            self.beta = N(messages=N(tool_runner=self.run))

        def run(self, **kw):
            from types import SimpleNamespace as N
            seen.update(kw)
            msg = N(stop_reason="end_turn", content=[N(type="text", text="好")])
            class R:  # 和 SDK 的 runner 一样：能迭代，也能 until_done()
                def __iter__(self):
                    yield msg

                def until_done(self):
                    return msg
            return R()
    chat.reply([{"role": "user", "content": "我晚了"}], client=C())
    assert {"replan_today", "undo_replan"} <= {t.name for t in seen["tools"]}
    assert any("默认坐 7:33" in s["text"] for s in seen["system"])
    assert "这样排行吗" not in chat.SYSTEM


def test_missing_minutes_is_plain_chinese(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    err = mcp_server.replan_today(push_start="19:00", push_title="EGG 滤波")["error"]
    assert "分钟" in err


def test_undo_syncs_the_day_it_undid(tmp_path, monkeypatch):
    p, synced = setup(tmp_path, monkeypatch)
    mcp_server.replan_today(push_start="19:00", push_title="EGG 滤波", minutes=30)
    mcp_server.undo_replan()
    assert synced[-1][0] == TODAY and "都不照做" in chat.SYSTEM
