"""配置检查和 /api/health。"""
import ast
import asyncio
import json
import sqlite3
import time
from pathlib import Path

from fastapi.testclient import TestClient

from workbench import __main__ as entry
from workbench import api, backup, config, events, health, quant, remind

ROOT = Path(__file__).resolve().parents[1]


def _kinds(items):
    return {i["kind"] for i in items}


def test_examples_pass_and_cover_every_key():
    # 示例里都是假路径，只允许「路径不存在」和「可选功能没开」
    assert _kinds(health.check_config(ROOT / "config.example.json")) <= {"path"}
    assert _kinds(health.check_quant(ROOT / "quant-live.example.json")) <= {"path"}
    raw = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    assert set(raw) == health.CONFIG_KEYS, "Config 加了键就要补进 config.example.json"
    q = json.loads((ROOT / "quant-live.example.json").read_text(encoding="utf-8"))
    assert {k for k in q if not k.startswith("_")} == health.QUANT_TOP
    assert set().union(*map(set, q["strategies"])) == health.QUANT_STRATEGY, "quant-live.example.json 要用上每个键"


def _quant_keys(src: str) -> tuple[set, set]:
    """quant.py 里读的配置键：(顶层, 账户)。s 是账户；cfg、self.cfg、load() 里的 raw 是整份配置（别处的 raw 是 MT5 读数）。"""
    top, strat = set(), set()
    for fn in (n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)):
        for node in ast.walk(fn):
            if isinstance(node, ast.Subscript):
                base, key = node.value, node.slice
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
                base, key = node.func.value, node.args[0]
            else:
                continue
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                continue
            name = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", None)
            if name == "s":
                strat.add(key.value)
            elif name == "cfg" or (name == "raw" and fn.name == "load"):
                top.add(key.value)
    return top, strat


def test_quant_key_scanner_sees_every_form():
    top, strat = _quant_keys("def load(p):\n raw.get('python'); raw[\"strategies\"]\n"
                             "def f(s, cfg):\n s.get('a'); s['b']; cfg.get('c'); self.cfg[\"d\"]; raw.get('deals')\n")
    assert top == {"python", "strategies", "c", "d"} and strat == {"a", "b"}


def test_quant_source_keys_are_registered():
    """quant.py 里新读一个配置键，没登记进 health.QUANT_*（也就没进示例）就失败。"""
    top, strat = _quant_keys(Path(quant.__file__).read_text(encoding="utf-8"))
    assert {"python", "strategies", "interval_s"} <= top, top  # 扫描本身没漏：load() 里的 raw.get("python") 也算
    assert {"capital", "cum_from"} <= strat, strat
    assert top <= health.QUANT_TOP, top - health.QUANT_TOP
    assert strat <= health.QUANT_STRATEGY, strat - health.QUANT_STRATEGY


def _cfg(tmp_path, **extra):
    (tmp_path / "s.json").write_text('{"days": {}, "updated": "2026-01-01T00:00:00"}', encoding="utf-8")
    raw = {"schedule_json": str(tmp_path / "s.json"), "courses_dir": str(tmp_path),
           "db_path": str(tmp_path / "wb.db"), "vault_name": "V", **extra}
    p = tmp_path / "config.json"
    p.write_text(json.dumps(raw), encoding="utf-8")
    return p


def _quant(tmp_path, strategies, **top) -> Path:
    p = tmp_path / "q.json"
    p.write_text(json.dumps({"python": str(tmp_path / "py.exe"), "strategies": strategies, **top}, ensure_ascii=False), encoding="utf-8")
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


def test_real_account_without_capital_says_only_its_number(tmp_path):
    q = json.loads((ROOT / "quant-live.example.json").read_text(encoding="utf-8"))
    real = next(s for s in q["strategies"] if s.get("kind") == "real")
    del real["capital"]
    p = tmp_path / "q.json"
    p.write_text(json.dumps(q, ensure_ascii=False), encoding="utf-8")
    items = health.check_quant(p)
    [item] = [i for i in items if i["kind"] == "capital"]
    assert item["msg"] == "第 1 个真钱账户没填本金 capital，倍数曲线不会显示"
    text = json.dumps(items, ensure_ascii=False)
    for s in q["strategies"]:
        assert s["name"] not in text and s["id"] not in text
    assert health.check_quant(tmp_path / "none.json")[0]["kind"] == "off"


def test_quant_bad_strategies_match_what_quant_does(tmp_path):
    p = _quant(tmp_path, [None])
    assert quant.load(p) is None and quant.start(p) is False  # 以前 AttributeError，服务起不来
    assert any("量化已关闭" in i["msg"] for i in health.check_quant(p))
    good = {"id": "a", "name": "A", "exe": "x", "start_balance": 1, "start_time": "2026-01-01"}
    p = _quant(tmp_path, [None, good, {"id": "b"}])
    assert quant.load(p)["strategies"] == [good]
    msgs = [i["msg"] for i in health.check_quant(p)]
    assert sum("已跳过" in m for m in msgs) == 2 and not any("量化已关闭" in m for m in msgs)
    p = _quant(tmp_path, "abc")  # 非空字符串：quant.load 当没配
    assert quant.load(p) is None and any("量化已关闭" in i["msg"] for i in health.check_quant(p))


def test_quant_alerts_bad_shape_and_unknown_keys_reported(tmp_path):
    good = {"id": "a", "name": "A", "exe": "x", "start_balance": 1, "start_time": "2026-01-01"}
    msgs = lambda **top: [i["msg"] for i in health.check_quant(_quant(tmp_path, [good], **top)) if "alerts" in i["msg"]]
    assert msgs(alerts={"dd_warn": 0.1, "stale_s": 60, "qualify": {"days": 7, "avg_daily": 0.01, "max_dd": 0.1}}) == []
    assert msgs(alerts="x") == ["quant-live.json 的 alerts 不是对象，已忽略，用默认阈值"]
    assert msgs(alerts=[1]) == ["quant-live.json 的 alerts 不是对象，已忽略，用默认阈值"]
    assert msgs(alerts={"qualify": 3}) == ["quant-live.json 的 alerts.qualify 不是对象，已忽略，用默认值"]
    got = msgs(alerts={"dd_wran": 0.1, "qualify": {"dayz": 1}})
    assert got == ["quant-live.json 的 alerts 里有不认识的键 dd_wran（拼错了？已忽略）",
                   "quant-live.json 的 alerts.qualify 里有不认识的键 dayz（拼错了？已忽略）"]


def test_lifespan_survives_null_strategy(tmp_path, monkeypatch):
    async def idle(*a, **k):
        return None
    for mod, name in ((events, "watch"), (remind, "loop"), (backup, "loop")):
        monkeypatch.setattr(mod, name, idle)
    monkeypatch.setattr(events, "release_on_exit", lambda: None)
    monkeypatch.setattr(api, "_mirror", lambda *a: None)
    monkeypatch.setattr(api, "_warm_route", lambda: None)
    monkeypatch.setattr(health, "STARTUP_LOG", tmp_path / "autostart.log")
    monkeypatch.setattr(health, "CONFIG", _cfg(tmp_path))
    monkeypatch.setattr(quant, "CONFIG", _quant(tmp_path, [None]))
    with TestClient(api.app) as c:
        assert c.get("/api/version").status_code == 200
    assert "量化已关闭" in (tmp_path / "autostart.log").read_text(encoding="utf-8")


def _health(tmp_path, monkeypatch, quant_path):
    p = _cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: config.load_config(p))
    monkeypatch.setattr(health, "CONFIG", p)
    monkeypatch.setattr(quant, "CONFIG", quant_path)
    return TestClient(api.app).get("/api/health")


def test_health_endpoint_ok(tmp_path, monkeypatch):
    db = sqlite3.connect(tmp_path / "wb.db")
    db.execute("create table t(x)")
    db.close()
    r = _health(tmp_path, monkeypatch, tmp_path / "none.json").json()
    assert r["status"] == "ok", r
    assert [c["name"] for c in r["checks"]] == ["数据库", "日程", "配置"]
    assert r["checks"][0]["detail"] == "数据库能查"


def test_health_never_leaks_paths_names_or_ids(tmp_path, monkeypatch):
    sub = tmp_path / "私人 目录"
    sub.mkdir()
    q = _quant(sub, [{"id": "acct_9876543", "name": "券商 9876543", "exe": str(sub / "t.exe"), "kind": "real", "cum_from": "2026-01-01"},
                     {"id": "sim_1234567", "name": "模拟 1234567", "exe": str(sub / "u.exe"), "start_balance": 1, "start_time": "2026-01-01",
                      str(sub): 1}])
    r = _health(tmp_path, monkeypatch, q)
    body = r.text
    assert r.json()["status"] == "degraded"
    assert "第 1 个真钱账户没填本金" in body
    for secret in (str(sub), json.dumps(str(sub))[1:-1], str(tmp_path), json.dumps(str(tmp_path))[1:-1],
                   "acct_9876543", "9876543", "sim_1234567", "1234567"):
        assert secret not in body, secret


def test_slow_check_is_degraded_not_fail(monkeypatch, tmp_path):
    monkeypatch.setattr(health, "CHECK_TIMEOUT", 0.05)
    monkeypatch.setattr(health, "CHECKS", [("慢", lambda cfg: time.sleep(0.3) or ("ok", ""))])
    monkeypatch.setattr(health, "CONFIG", _cfg(tmp_path))
    monkeypatch.setattr(quant, "CONFIG", tmp_path / "none.json")
    r = asyncio.run(health.report())
    assert r["status"] == "degraded" and r["checks"][0]["status"] == "warn" and "慢" in r["checks"][0]["detail"]


def test_log_startup_writes_problems_and_off_features(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "STARTUP_LOG", tmp_path / "autostart.log")
    monkeypatch.setattr(health, "config_items", lambda: [health._item("warn", "capital", "第 1 个真钱账户没填本金 capital，倍数曲线不会显示"),
                                                         health._item("info", "off", "没配 gcal_dir：不同步 Google 日历")])
    health.log_startup()
    text = (tmp_path / "autostart.log").read_text(encoding="utf-8")
    assert "配置检查：1 个问题" in text and "[warn] 第 1 个真钱账户没填本金" in text and "[info] 没配 gcal_dir" in text


def test_port_env(monkeypatch, caplog):
    monkeypatch.delenv("WORKBENCH_PORT", raising=False)
    assert entry.port() == 8790
    monkeypatch.setenv("WORKBENCH_PORT", "8791")
    assert entry.port() == 8791
    for bad in ("", "abc"):
        monkeypatch.setenv("WORKBENCH_PORT", bad)
        assert entry.port() == 8790
    assert caplog.text.count("WORKBENCH_PORT") == 2
