"""到点提醒：照日程算该提醒哪几件，经 Bark 推到手机。时间和标题都是编的。"""
import json
from datetime import datetime

from workbench import remind
from workbench.config import Config

ROWS = [("06:00", "06:30", "起床、洗漱", "life"),
        ("07:06", "07:41", "出门坐 07:21 的 6B", "must"),
        ("08:00", "10:00", "CM 医学影像 · S3 124", "class"),
        ("12:15", "13:00", "午饭", "life"),
        ("19:06", "19:36", "复习今天的课", "must"),
        ("19:36", "20:06", "自由时间", "life")]


def at(hm):
    return datetime(2026, 11, 25, int(hm[:2]), int(hm[3:]))


def titles(out):
    return [t for _, t, _ in out]


def test_class_fifteen_minutes_before_and_not_after_start():
    assert titles(remind.due(ROWS, at("07:44"), set())) == []
    assert titles(remind.due(ROWS, at("07:45"), set())) == ["CM 医学影像 · S3 124"]
    assert remind.due(ROWS, at("07:45"), set())[0][2] == "15 分钟后 · 08:00–10:00"
    assert titles(remind.due(ROWS, at("08:00"), set())) == []  # 已经开始了，不补发


def test_commute_ten_habit_five_meal_and_free_never():
    assert titles(remind.due(ROWS, at("06:56"), set())) == ["出门坐 07:21 的 6B"]
    assert titles(remind.due(ROWS, at("19:01"), set())) == ["复习今天的课"]
    assert remind.due(ROWS, at("12:14"), set()) == [] and remind.due(ROWS, at("19:35"), set()) == []
    assert remind.due(ROWS, at("05:59"), set()) == []  # 起床、洗漱不提醒


def test_each_reminder_only_once():
    sent = set()
    first = remind.due(ROWS, at("07:45"), sent)
    sent.update(k for k, _, _ in first)
    assert remind.due(ROWS, at("07:50"), sent) == []


def test_device_key_taken_from_a_pasted_url():
    assert remind.device("abc123") == "abc123"
    assert remind.device("https://api.day.app/abc123/这里改成你自己的推送内容") == "abc123"
    assert remind.device("x https://api.day.app/abc123/") == "abc123"
    assert remind.device(None) is None


def test_tick_sends_once_and_survives_restart(tmp_path, monkeypatch):
    sched = tmp_path / "日程.json"
    sched.write_text(json.dumps({"updated": "2026-11-25T06:00:00", "days": {"2026-11-25": {
        "rows": [list(r) for r in ROWS]}}}, ensure_ascii=False), encoding="utf-8")
    cfg = Config(sched, tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "data" / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    pushed = []
    monkeypatch.setattr(remind, "send", lambda key, title, body: pushed.append(title))
    assert remind.tick(cfg, at("07:45"), key="k") == 1
    assert remind.tick(cfg, at("07:46"), key="k") == 0  # 记在 data/remind_sent.json 里，重启也不重发
    assert remind.tick(cfg, at("07:47"), key=None) == 0  # 没设 BARK_KEY 就什么都不做
    assert pushed == ["CM 医学影像 · S3 124"]


def test_failed_push_is_logged_once(tmp_path, monkeypatch, caplog):
    sched = tmp_path / "日程.json"
    sched.write_text(json.dumps({"updated": "2026-11-25T06:00:00", "days": {"2026-11-25": {
        "rows": [list(r) for r in ROWS]}}}, ensure_ascii=False), encoding="utf-8")
    cfg = Config(sched, tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "data" / "w.db", "V", map_progress_json=tmp_path / "mp.json")

    def boom(key, title, body):
        raise OSError("HTTP Error 400: bad key")
    monkeypatch.setattr(remind, "send", boom)
    with caplog.at_level("WARNING"):
        assert remind.tick(cfg, at("07:45"), key="k") == 0
        assert remind.tick(cfg, at("07:46"), key="k") == 0
    hits = [r for r in caplog.records if "Bark" in r.getMessage()]
    assert len(hits) == 1 and "bad key" in hits[0].getMessage()  # 坏了要留一行日志，但不每 30 秒刷一遍
