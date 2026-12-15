"""配置检查和 /api/health。"""
import asyncio
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from workbench import __main__ as entry
from workbench import api, backup, config, events, extras, health, remind

ROOT = Path(__file__).resolve().parents[1]


def _kinds(items):
    return {i["kind"] for i in items}


def test_examples_pass_and_cover_every_key():
    # 示例里都是假路径，只允许「路径不存在」和「可选功能没开」
    assert _kinds(health.check_config(ROOT / "config.example.json")) <= {"path"}
    raw = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    assert set(raw) == health.CONFIG_KEYS, "Config 加了键就要补进 config.example.json"


def _cfg(tmp_path, **extra):
    (tmp_path / "s.json").write_text('{"days": {}, "updated": "2026-01-01T00:00:00"}', encoding="utf-8")
    raw = {"schedule_json": str(tmp_path / "s.json"), "courses_dir": str(tmp_path),
           "db_path": str(tmp_path / "wb.db"), "vault_name": "V", **extra}
    p = tmp_path / "config.json"
    p.write_text(json.dumps(raw), encoding="utf-8")
    return p


def test_unknown_key_named_and_ignored(tmp_path, caplog):
    p = _cfg(tmp_path, sesion_minutes=60, **{"我的账户 1234567": 1, "7654321": 1})
    msgs = sorted(i["msg"] for i in health.check_config(p) if i["kind"] == "unknown")
    assert msgs == ["config.json 里有一个名字不像键名的键（拼错了？已忽略）"] * 2 + ["config.json 里有不认识的键 sesion_minutes（拼错了？已忽略）"]
    assert config.load_config(p).session_minutes == 90  # 不再 TypeError
    assert "config.json 里有不认识的键 sesion_minutes，已忽略" in caplog.text
    assert "config.json 里有一个名字不像键名的键，已忽略" in caplog.text
    assert "1234567" not in caplog.text and "7654321" not in caplog.text


def test_retired_planner_key_is_only_info(tmp_path, caplog):
    p = _cfg(tmp_path, planner_out_dir=str(tmp_path / "已删的排程器"))
    items = [i for i in health.check_config(p) if "planner_out_dir" in i["msg"]]
    assert [i["level"] for i in items] == ["info"]  # 旧配置留着这个键：不算 warn，不让状态变 degraded
    assert health._summary(items)[0] == "ok"
    assert not hasattr(config.load_config(p), "planner_out_dir")
    assert "planner_out_dir" not in caplog.text


def test_unknown_key_only_names_key_like_names():
    assert config.unknown_key("sesion_minutes") == "不认识的键 sesion_minutes"
    assert config.unknown_key("a" * 60) == "不认识的键 " + "a" * 40
    bad = ("12345678", "1abc", "_x", "D:/data/x", "账户", 3, "")  # 纯数字可能就是账号
    assert {config.unknown_key(k) for k in bad} == {"一个名字不像键名的键"}


def test_missing_required_missing_path_and_off(tmp_path):
    p = _cfg(tmp_path, memory_dir=str(tmp_path / "nope"))
    raw = json.loads(p.read_text(encoding="utf-8"))
    del raw["vault_name"]
    p.write_text(json.dumps(raw), encoding="utf-8")
    items = health.check_config(p)
    assert any(i["kind"] == "missing" and "vault_name" in i["msg"] for i in items)
    assert any(i["kind"] == "path" and "memory_dir" in i["msg"] for i in items)
    assert any(i["kind"] == "off" and "gcal_dir" in i["msg"] for i in items)
    assert not any(str(tmp_path) in i["msg"] for i in items), "不能带出路径"


def test_personal_keys_say_so_when_unset_and_bad_scenes_are_named(tmp_path):
    off = {i["msg"].split("：")[0] for i in health.check_config(_cfg(tmp_path)) if i["kind"] == "off"}
    assert off >= {f"没配 {k}" for k in ("day_words", "about_me", "commute_hint", "french_scenes", "skills_dir", "bus_url")}
    items = health.check_config(_cfg(tmp_path, french_scenes=["编的句子"]))
    bad = [i for i in items if i["kind"] == "bad"]
    assert [i["level"] for i in bad] == ["warn"] and "french_scenes" in bad[0]["msg"] and "编的句子" not in bad[0]["msg"]


def test_broken_optional_module_does_not_stop_the_service(tmp_path, monkeypatch):
    """可选的本机模块（extras.local）起不来，服务照常；它报的配置问题照样进启动日志。"""
    async def idle(*a, **k):
        return None

    def boom():
        raise RuntimeError("编的错")
    for mod, name in ((events, "watch"), (remind, "loop"), (backup, "loop")):
        monkeypatch.setattr(mod, name, idle)
    monkeypatch.setattr(events, "release_on_exit", lambda: None)
    monkeypatch.setattr(api, "_mirror", lambda *a: None)
    monkeypatch.setattr(api, "_warm_route", lambda: None)
    monkeypatch.setattr(health, "STARTUP_LOG", tmp_path / "autostart.log")
    monkeypatch.setattr(health, "CONFIG", _cfg(tmp_path))
    monkeypatch.setattr(extras, "local", SimpleNamespace(
        start=boom, stop=lambda: None, check=lambda: [health._item("warn", "bad", "可选模块的配置有问题")],
        page=lambda html: html.replace("<body>", "<body><i>可选入口</i>")))
    with TestClient(api.app) as c:
        assert c.get("/api/version").status_code == 200
        assert "<i>可选入口</i>" in c.get("/").text
    assert "可选模块的配置有问题" in (tmp_path / "autostart.log").read_text(encoding="utf-8")


def _health(tmp_path, monkeypatch, **extra):
    p = _cfg(tmp_path, **extra)
    monkeypatch.setattr(api, "load_config", lambda: config.load_config(p))
    monkeypatch.setattr(health, "CONFIG", p)
    monkeypatch.setattr(extras, "local", None)  # 只看工作台自己的检查，不读本机的可选模块
    return TestClient(api.app).get("/api/health")


def test_health_endpoint_ok(tmp_path, monkeypatch):
    db = sqlite3.connect(tmp_path / "wb.db")
    db.execute("create table t(x)")
    db.close()
    r = _health(tmp_path, monkeypatch).json()
    assert r["status"] == "ok", r
    assert [c["name"] for c in r["checks"]] == ["数据库", "日程", "配置"]
    assert r["checks"][0]["detail"] == "数据库能查"


def test_health_never_leaks_paths_or_odd_keys(tmp_path, monkeypatch):
    sub = tmp_path / "私人 目录"
    r = _health(tmp_path, monkeypatch, memory_dir=str(sub), **{"acct 9876543": 1})
    assert r.json()["status"] == "degraded"
    for secret in (str(sub), json.dumps(str(sub))[1:-1], str(tmp_path), json.dumps(str(tmp_path))[1:-1], "9876543"):
        assert secret not in r.text, secret


def test_slow_check_is_degraded_not_fail(monkeypatch, tmp_path):
    monkeypatch.setattr(health, "CHECK_TIMEOUT", 0.5)
    monkeypatch.setattr(health, "CHECKS", [("慢", lambda cfg: time.sleep(1.5) or ("ok", ""))])
    monkeypatch.setattr(health, "CONFIG", _cfg(tmp_path))
    monkeypatch.setattr(extras, "local", None)
    r = asyncio.run(health.report())
    assert r["status"] == "degraded" and r["checks"][0]["status"] == "warn" and "慢" in r["checks"][0]["detail"]


def test_log_startup_writes_problems_and_off_features(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "STARTUP_LOG", tmp_path / "autostart.log")
    monkeypatch.setattr(health, "config_items", lambda: [health._item("warn", "path", "config.json 的 memory_dir 指向的路径不存在"),
                                                         health._item("info", "off", "没配 gcal_dir：不同步 Google 日历")])
    health.log_startup()
    text = (tmp_path / "autostart.log").read_text(encoding="utf-8")
    assert "配置检查：1 个问题" in text and "[warn] config.json 的 memory_dir" in text and "[info] 没配 gcal_dir" in text


def test_port_env(monkeypatch, caplog):
    monkeypatch.delenv("WORKBENCH_PORT", raising=False)
    assert entry.port() == 8790
    monkeypatch.setenv("WORKBENCH_PORT", "8791")
    assert entry.port() == 8791
    for bad in ("", "abc"):
        monkeypatch.setenv("WORKBENCH_PORT", bad)
        assert entry.port() == 8790
    assert caplog.text.count("WORKBENCH_PORT") == 2
