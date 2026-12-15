"""量化页：交易盈亏剔除出入金、倍数、回撤、离本金线、离线判断、读取脚本的只读保证、缓存和单卡出错。全部用假数据。"""
import json
import math
import subprocess
import threading
import time
from pathlib import Path

import pytest

from workbench import mt5_reader, quant

DAY = 86400
T0 = 1_800_000_000 // DAY * DAY  # 某天 0 点（服务器时钟）


def deal(t, typ, profit=0.0, comm=0.0, swap=0.0, fee=0.0, magic=111101, entry=1, reason=0, vol=0.1):
    return [t, typ, entry, magic, reason, profit, comm, swap, fee, vol]


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))


# ---------- 交易盈亏、倍数、回撤 ----------

def test_trading_pnl_drops_deposits_withdrawals_and_counts_costs():
    deals = [deal(T0, 2, 10000, magic=0), deal(T0 + 10, 1, 50, comm=-1, swap=-2, fee=-0.5),
             deal(T0 + 20, 2, -3000, magic=0), deal(T0 + 30, 0, -20), deal(T0 + 40, 5, 7, magic=0), deal(T0 + 50, 3, 99, magic=0)]
    assert quant.trading_pnl(deals) == 26.5  # 50-1-2-0.5-20；BALANCE / CORRECTION / CREDIT 都不算
    assert quant.trading_pnl(deals, T0 + 25) == -20  # 只算时间窗里的
    assert quant.trading_pnl(deals, T0, T0 + 15) == 46.5


def test_balance_drawdown_ignores_transfers():
    deals = [deal(T0 - 5, 1, -999), deal(T0 + 1, 1, 100), deal(T0 + 2, 2, -5000, magic=0), deal(T0 + 3, 1, -300),
             deal(T0 + 4, 1, 50), deal(T0 + 5, 2, 8000, magic=0), deal(T0 + 6, 1, -100)]
    curve = quant.balance_curve(deals, 10000, T0)  # 起点之前的那笔不算
    assert curve == [10000, 10100, 9800, 9850, 9750]
    assert quant.max_drawdown(curve) == {"pct": round(350 / 10100, 6), "amount": 350.0}
    assert quant.max_drawdown([100.0, 120.0]) == {"pct": 0.0, "amount": 0.0}


def test_equity_track_peak_and_drawdown():
    tr = quant.EquityTrack()
    for t, e in [(1, 100.0), (2, 110.0), (3, 99.0), (4, 105.0)]:
        tr.add(t, e)
    assert tr.out() == {"pct": 0.1, "amount": 11.0, "since": 1, "n": 4}


def cfg_sim(**kw):
    return {"id": "s", "name": "S", "exe": "x", "start_balance": 10000.0, "start_time": stamp(T0), "server_utc_offset_h": 0, **kw}


def raw_ok(**kw):
    return {"terminal_running": True, "connected": True, "algo_allowed": True, "balance": 10250.0, "equity": 10300.0, "currency": "USD",
            "positions": [], "deals": [], "ea_log_age_s": 30.0, **kw}


def test_metrics_multiple_floor_lot_and_today(monkeypatch):
    s = cfg_sim(floor=8500.0, lot_base=10000, magics=[111101])
    now = T0 + 5 * 3600
    deals = [deal(T0 - DAY, 1, 999), deal(T0 + 100, 2, 10000, magic=0), deal(T0 + 200, 1, 400), deal(T0 + 300, 1, -150)]
    pos = [{"magic": 111101, "profit": 30.0, "swap": -1.0, "symbol": "X"}, {"magic": 5, "profit": 9.0, "swap": 0, "symbol": "X"}]
    m = quant.metrics(s, raw_ok(deals=deals, positions=pos), now, quant.EquityTrack())
    assert m["multiple"] == 1.03 and m["lot_mult"] == 1.025
    assert m["floor"] == {"line": 8500.0, "distance": 1800.0, "pct": round(10300 / 8500 - 1, 5)}
    assert m["today"]["pnl"] == 250.0  # 昨天那笔和入金都不算
    assert m["positions"] == {"n": 1, "floating": 29.0, "n_other": 1}
    assert m["dd_balance"]["pct"] == round(150 / 10400, 6)


def test_today_stats_start_at_strategy_start_time():
    s = cfg_sim(start_time=stamp(T0 + 3600))
    m = quant.metrics(s, raw_ok(deals=[deal(T0 + 60, 1, 500), deal(T0 + 7200, 1, 20)]), T0 + 9000, quant.EquityTrack())
    assert m["today"]["pnl"] == 20.0  # 换 EA 前清掉的旧单不进今天


def test_real_account_counts_trading_pnl_and_stop_outs_not_transfers():
    s = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0 - DAY), "server_utc_offset_h": 2}
    now = T0 + 6 * 3600 - 2 * 3600  # 服务器时钟 T0 + 6h
    deals = [deal(T0 - 10 * DAY, 1, 777), deal(T0 - DAY + 5, 2, 15000, magic=0), deal(T0 - DAY + 60, 1, -40, reason=quant.REASON_STOP_OUT),
             deal(T0 - DAY + 61, 1, 100), deal(T0 + 30, 1, -500, reason=quant.REASON_STOP_OUT), deal(T0 + 31, 1, -100, reason=quant.REASON_STOP_OUT),
             deal(T0 + 60, 1, 900), deal(T0 + 90, 2, -14000, magic=0)]
    m = quant.metrics(s, raw_ok(balance=0.0, equity=0.0, deals=deals), now, None)
    assert m["today"]["pnl"] == 300.0
    assert m["real"]["cum_pnl"] == 360.0  # 777 在 cum_from 之前；出入金不算
    assert (m["real"]["stop_out_today"], m["real"]["stop_out_cum"]) == (2, 3)
    assert "multiple" not in m  # 余额常为 0：不算相对起点倍数


# ---------- 在线判断 ----------

def test_ea_state_inference():
    s = cfg_sim(magics=[111101], ea_log_max_min=60)
    off = quant.ea_state({"terminal_running": False}, s, T0)
    assert off["state"] == "off" and off["inferred"]
    assert quant.ea_state(raw_ok(connected=False), s, T0)["state"] == "off"
    assert quant.ea_state(raw_ok(algo_allowed=False), s, T0)["state"] == "off"
    assert quant.ea_state(raw_ok(ea_log_age_s=120), s, T0)["state"] == "on"
    stale = raw_ok(ea_log_age_s=7200)
    assert quant.ea_state(stale, s, T0)["state"] == "unconfirmed"  # 终端正常但没看到动静：只说没确认，不说离线
    stale["deals"] = [deal(T0 - 600, 1, 1)]
    assert quant.ea_state(stale, s, T0)["state"] == "on"  # 近期有该 Magic 成交也算
    stale["deals"] = [deal(T0 - 600, 1, 1, magic=999)]
    assert quant.ea_state(stale, s, T0)["state"] == "unconfirmed"
    assert quant.ea_state(raw_ok(), {"kind": "real"}, T0)["state"] == "na"


# ---------- 读取脚本：只读、终端不在不连 ----------

class FakeMT5:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok
        self.acc = type("A", (), dict(login=1000001, balance=5.0, equity=6.0, margin=0.0, profit=1.0, trade_mode=0, currency="USD"))()
        self.term = type("T", (), dict(connected=True, trade_allowed=True))()

    def initialize(self, **kw):
        self.calls.append(("initialize", kw))
        return self.ok

    def shutdown(self):
        self.calls.append(("shutdown",))

    def last_error(self):
        return (1, "boom")

    def account_info(self):
        return self.acc

    def terminal_info(self):
        return self.term

    def positions_get(self):
        return []

    def history_deals_get(self, a, b):
        return []

    def order_send(self, req):  # 不该被调到
        self.calls.append(("order_send",))

    def login(self, *a, **k):
        self.calls.append(("login",))


def test_reader_does_not_initialize_when_terminal_is_not_running():
    m = FakeMT5()
    out = mt5_reader.read_instance({"exe": "C:/inst/a/terminal64.exe", "from_ts": 0}, m, running={mt5_reader.norm("C:/inst/b/terminal64.exe")})
    assert out == {"terminal_running": False}
    assert m.calls == []  # 一次都没碰：initialize(path) 会把关着的终端拉起来


def test_reader_matches_running_terminal_by_full_path_and_reads_only():
    m = FakeMT5()
    exe = "C:/inst/a/terminal64.exe"
    out = mt5_reader.read_instance({"exe": exe, "from_ts": 0, "login": 1000001}, m, running={mt5_reader.norm(exe.replace("/", "\\"))})
    assert out["terminal_running"] and out["balance"] == 5.0 and out["connected"] and out["algo_allowed"]
    names = [c[0] for c in m.calls]
    assert names == ["initialize", "shutdown"] and m.calls[0][1]["portable"] is True
    assert "login" not in m.calls[0][1] and "password" not in m.calls[0][1]  # 只附着到已登录的终端


def test_reader_refuses_wrong_account_and_connect_failure():
    exe = "C:/inst/a/terminal64.exe"
    run = {mt5_reader.norm(exe)}
    out = mt5_reader.read_instance({"exe": exe, "from_ts": 0, "login": 42}, FakeMT5(), run)
    assert "不是登记的那个账户" in out["error"] and "balance" not in out
    bad = FakeMT5(ok=False)
    assert "连不上终端" in mt5_reader.read_instance({"exe": exe, "from_ts": 0}, bad, run)["error"]
    assert [c[0] for c in bad.calls] == ["initialize"]  # 没初始化成功就不 shutdown 也不读


def test_read_only_proxy_blocks_trading_calls():
    ro = mt5_reader.RO(FakeMT5())
    for name in ("order_send", "login", "position_close", "order_check"):
        with pytest.raises(PermissionError):
            getattr(ro, name)
    assert ro.account_info().balance == 5.0


def test_ea_log_age_reads_utf16_tab_log(tmp_path):
    from datetime import datetime
    d = tmp_path / "MQL5" / "Logs"
    d.mkdir(parents=True)
    lines = ["FO\t0\t09:00:00.100\tOtherEA (X,M1)\thi", "FO\t0\t10:30:15.200\tExampleEA (X,M1)\tbeat", "FO\t0\t11:59:00.000\tOtherEA (X,M1)\thi"]
    (d / "20261214.log").write_bytes(b"\xff\xfe" + "\n".join(lines).encode("utf-16-le"))
    assert mt5_reader.ea_log_age(str(tmp_path), "ExampleEA", datetime(2026, 12, 14, 10, 31, 15)) == 60.0
    assert mt5_reader.ea_log_age(str(tmp_path), "NoSuchEA", datetime(2026, 12, 14, 12, 0, 0)) is None


# ---------- 缓存、单卡出错、不在请求里连 MT5 ----------

def two_strats():
    return {"python": "py", "strategies": [cfg_sim(id="a", name="A"), cfg_sim(id="b", name="B")]}


def test_one_failing_instance_only_breaks_its_own_card():
    def runner(cfg, s):
        if s["id"] == "a":
            raise subprocess.TimeoutExpired("x", 40)
        return raw_ok()
    t = quant.Tracker(two_strats(), runner=runner, snap_path=None, clock=lambda: float(T0 + 100))
    t.refresh_once()
    a, b = t.snapshot()["cards"]
    assert a["status"] == "error" and "超过" in a["error"] and a["metrics"] is None
    assert b["status"] == "ok" and b["metrics"]["multiple"] == 1.03


def test_failed_or_offline_read_keeps_last_good_numbers_marked_with_time():
    now = [float(T0 + 100)]
    seq = [raw_ok(), {"terminal_running": False}, RuntimeError("x")]
    def runner(cfg, s):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    t = quant.Tracker({"python": "py", "strategies": [cfg_sim()]}, runner=runner, snap_path=None, clock=lambda: now[0])
    t.refresh_once()
    now[0] += 60
    t.refresh_once()
    c = t.snapshot()["cards"][0]
    assert c["status"] == "offline" and c["terminal"]["running"] is False and c["ea"]["state"] == "off"
    assert c["metrics"]["balance"] == 10250.0 and c["metrics_at"] == T0 + 100 and c["fetched_at"] == T0 + 160
    now[0] += 60
    t.refresh_once()
    c = t.snapshot()["cards"][0]
    assert c["status"] == "error" and c["metrics_at"] == T0 + 100


def test_snapshots_persist_and_equity_drawdown_resumes(tmp_path):
    f = tmp_path / "snap.jsonl"
    eq = iter([10100.0, 10400.0, 10000.0])
    now = [float(T0)]
    cfg = {"python": "py", "strategies": [cfg_sim()]}
    t = quant.Tracker(cfg, runner=lambda c, s: raw_ok(equity=next(eq)), snap_path=f, clock=lambda: now[0])
    for _ in range(3):
        now[0] += 60
        t.refresh_once()
    again = quant.Tracker(cfg, runner=lambda c, s: raw_ok(equity=10300.0), snap_path=f, clock=lambda: now[0] + 60)  # 重启
    again.refresh_once()
    dd = again.snapshot()["cards"][0]["metrics"]["dd_equity"]
    assert dd["pct"] == round(400 / 10400, 6) and dd["n"] == 4


def test_real_account_equity_is_not_snapshotted(tmp_path):
    f = tmp_path / "snap.jsonl"
    s = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": "2026-01-01"}
    quant.Tracker({"python": "py", "strategies": [s]}, runner=lambda c, s: raw_ok(), snap_path=f, clock=lambda: float(T0)).refresh_once()
    assert not f.exists()


def test_api_returns_cache_without_touching_mt5(monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    calls = []
    t = quant.Tracker(two_strats(), runner=lambda c, s: calls.append(s["id"]) or raw_ok(), snap_path=None, clock=lambda: float(T0))
    monkeypatch.setattr(quant, "_tracker", t)
    c = TestClient(api.app)
    first = c.get("/api/quant").json()
    assert [x["status"] for x in first["cards"]] == ["loading", "loading"] and calls == []  # 还没刷新过：请求本身不去连
    t.refresh_once()
    calls.clear()
    got = c.get("/api/quant").json()
    assert [x["status"] for x in got["cards"]] == ["ok", "ok"] and calls == []
    monkeypatch.setattr(quant, "_tracker", None)
    assert c.get("/api/quant").json() == {"configured": False}


def test_refresh_runs_instances_in_parallel():
    gate = threading.Barrier(2, timeout=5)
    t = quant.Tracker(two_strats(), runner=lambda c, s: (gate.wait(), raw_ok())[1], snap_path=None, clock=lambda: float(T0))
    t.refresh_once()  # 串行的话 Barrier 等不到第二个，会超时抛错并让两张卡都出错
    assert [c["status"] for c in t.snapshot()["cards"]] == ["ok", "ok"]


# ---------- 配置 ----------

def test_load_config_rules(tmp_path):
    assert quant.load(tmp_path / "nope.json") is None
    p = tmp_path / "c.json"
    p.write_text("{}", encoding="utf-8")
    assert quant.load(p) is None
    p.write_text(json.dumps({"python": "py", "strategies": [{"id": "a", "name": "A"}]}), encoding="utf-8")
    assert quant.load(p) is None  # 缺 exe


def test_example_config_loads_and_is_all_fake():
    ex = Path(__file__).resolve().parents[1] / "quant-live.example.json"
    cfg = quant.load(ex)
    assert cfg and len(cfg["strategies"]) == 3
    assert all("path/to" in s["exe"] for s in cfg["strategies"])  # 示例里不放真路径
    for s in cfg["strategies"]:
        if s.get("start_time"):
            quant.srv_ts(s["start_time"])


def test_start_without_config_spawns_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(quant, "_tracker", None)
    before = threading.active_count()
    assert quant.start(tmp_path / "missing.json") is False
    assert threading.active_count() == before and quant.snapshot() == {"configured": False}


# ---------- 曲线：成交重建、接快照、时间范围、日均增长率、回撤、排序 ----------

def test_history_points_rebuild_balance_without_transfers_in_unix_time():
    s = cfg_sim(start_time=stamp(T0), server_utc_offset_h=2)
    deals = [deal(T0 - 50, 1, 999), deal(T0 + 100, 2, 5000, magic=0), deal(T0 + 200, 1, 500), deal(T0 + 300, 0, 0.0),
             deal(T0 + 400, 1, -1000, comm=-50)]
    off = 2 * 3600
    assert quant.history_points(s, deals) == [(T0 - off, 1.0), (T0 + 200 - off, 1.05), (T0 + 400 - off, 0.945)]


def test_history_points_real_account_is_one_plus_trading_pnl_over_capital():
    s = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0), "capital": 15000.0}
    deals = [deal(T0 - 5, 1, 900), deal(T0 + 5, 2, 15000, magic=0), deal(T0 + 10, 1, 3000), deal(T0 + 20, 2, -14000, magic=0),
             deal(T0 + 30, 1, -1500)]
    assert quant.history_points(s, deals) == [(T0, 1.0), (T0 + 10, 1.2), (T0 + 30, 1.1)]
    assert quant.history_points({**s, "capital": None}, deals) == []


def test_join_series_uses_balance_until_first_snapshot_then_equity():
    hist = [(0, 1.0), (10, 1.1), (20, 1.2), (30, 1.3)]
    assert quant.join_series(hist, [(25, 12600.0), (40, 13000.0)], 10000.0) == [(0, 1.0), (10, 1.1), (20, 1.2), (25, 1.26), (40, 1.3)]
    assert quant.join_series(hist, [], 10000.0) == hist


def test_view_all_daily_rate_peak_and_drawdown():
    pts = [(T0, 1.0), (T0 + DAY, 1.2), (T0 + 2 * DAY, 0.9), (T0 + 4 * DAY, 1.21)]
    v = quant.view(pts, "all", None)
    assert v["base"] == 1.0 and v["last"] == 1.21 and v["days"] == 4.0
    assert v["rate"] == round(1.21 ** 0.25 - 1, 6)  # 按天复利
    assert v["peak"] == 1.21 and v["max_dd"] == round(0.9 / 1.2 - 1, 6) and v["dd_now"] == 0.0
    assert [p[2] for p in v["points"]] == [0.0, 0.0, round(0.9 / 1.2 - 1, 6), 0.0]


def test_view_window_rebases_at_window_start_and_short_runs_count_as_one_day():
    pts = [(T0, 1.0), (T0 + 5 * DAY, 2.0), (T0 + 9 * DAY, 2.2)]
    v = quant.view(pts, "7d", T0 + 3 * DAY)  # 窗口开头的倍数 = 那之前最后一个点
    assert v["t0"] == T0 + 3 * DAY and v["base"] == 1.0 and v["change"] == 1.2 and v["points"][0][:2] == [T0 + 3 * DAY, 1.0]
    late = quant.view([(T0 + 10 * DAY, 1.0), (T0 + 10 * DAY + 3600, 1.02)], "7d", T0 + 3 * DAY)  # 窗口里才开始：从自己的起点画
    assert late["t0"] == T0 + 10 * DAY and late["rate"] == 0.02  # 不足 1 天按 1 天，不放大
    assert quant.view([], "all", None) is None


def test_view_today_rate_is_todays_change():
    v = quant.view([(T0 - 3600, 1.5), (T0 + 3600, 1.53)], "today", T0)
    assert v["base"] == 1.5 and v["rate"] == round(1.53 / 1.5 - 1, 6)


def test_view_downsamples_but_keeps_ends_and_deepest_drawdown():
    pts = [(T0 + i, 1.0 + (0.5 if i == 1234 else 0) - (0.4 if i == 1235 else 0)) for i in range(5000)]
    v = quant.view(pts, "all", None)
    assert len(v["points"]) <= 4 * quant.VIEW_POINTS + 1
    assert v["points"][0][:2] == [T0, 1.0] and v["points"][-1][0] == T0 + 4999
    assert min(p[2] for p in v["points"]) == v["max_dd"] == round(0.6 / 1.5 - 1, 6)


def test_view_keeps_deep_valley_and_peak_after_downsampling():
    """半天里深跌又涨回来：抽样后画出来的线最低点、最高点都还在，而且时间对得上。"""
    pts = [(T0 + i * 60, 1.0 + i / 20000) for i in range(20000)]  # 约 14 天，每分钟一点，缓慢上涨
    pts[9000] = (T0 + 9000 * 60, 0.5537)  # 一笔深谷
    pts[9001] = (T0 + 9001 * 60, 0.70)
    pts[15000] = (T0 + 15000 * 60, 2.5)  # 一个尖峰
    v = quant.view(pts, "all", None)
    assert len(v["points"]) <= 4 * quant.VIEW_POINTS + 1
    vals = [p[1] for p in v["points"]]
    assert min(vals) == 0.5537 and [T0 + 9000 * 60, 0.5537] in [p[:2] for p in v["points"]]
    assert max(vals) == 2.5 == v["peak"]
    assert [p[0] for p in v["points"]] == sorted(p[0] for p in v["points"])  # 同一桶里也按时间顺序


def test_range_start():
    now = float(T0 + 5 * 3600)
    assert quant.range_start("all", now) is None and quant.range_start("7d", now) == now - 7 * DAY
    day0 = quant.range_start("today", now)
    assert 0 <= now - day0 < DAY and time.localtime(day0)[3:6] == (0, 0, 0)


def test_snapshot_curves_join_snapshots_and_sort_by_growth(tmp_path):
    f = tmp_path / "snap.jsonl"
    slow = cfg_sim(id="slow", name="慢", start_time=stamp(T0))
    fast = cfg_sim(id="fast", name="快", start_time=stamp(T0))
    real = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0), "capital": 10000.0}
    deals = {"slow": [deal(T0 + DAY, 1, 100)], "fast": [deal(T0 + DAY, 1, 2000)], "r": [deal(T0 + DAY, 1, 500)]}
    eq = {"slow": 10150.0, "fast": 12100.0}
    now = float(T0 + 2 * DAY)
    t = quant.Tracker({"python": "py", "strategies": [slow, fast, real]}, snap_path=f, clock=lambda: now,
                      runner=lambda c, s: raw_ok(deals=deals[s["id"]], equity=eq.get(s["id"], 0.0)))
    t.refresh_once()
    snap = t.snapshot("all")
    assert snap["order"] == ["fast", "r", "slow"] and [c["color"] for c in snap["cards"]] == [0, 1, 2]  # 颜色跟配置走，不跟名次
    v = {c["id"]: c["view"] for c in snap["cards"]}
    assert [p[:2] for p in v["fast"]["points"]] == [[T0, 1.0], [T0 + DAY, 1.2], [now, 1.21]]  # 余额重建 + 此刻的净值快照
    assert v["fast"]["last"] == snap["cards"][1]["metrics"]["multiple"]  # 曲线末端 = 卡上的倍数
    assert v["r"]["last"] == 1.05 and v["r"]["points"][-1][0] == now  # 真钱账户：1 + 累计交易盈亏 ÷ 本金，延到此刻
    assert snap["cards"][2]["metrics"]["real"]["cum_pnl"] / 10000 + 1 == v["r"]["last"]
    assert t.snapshot("bogus")["range"] == "all"
    # 起点：配置原文（服务器日历）+ 换成 unix 秒；真钱参考账户每天固定本金，不复利
    c = {c["id"]: c for c in snap["cards"]}
    assert c["fast"]["since"] == stamp(T0) and c["fast"]["since_ts"] == T0 and c["fast"]["compound"] is True
    assert c["r"]["since_ts"] == T0 and c["r"]["compound"] is False


def test_since_converts_server_clock_to_unix():
    s = cfg_sim(start_time="2026-12-11 10:58", server_utc_offset_h=2)
    assert quant.since(s) == ("2026-12-11 10:58", quant.srv_ts("2026-12-11 10:58") - 2 * 3600)
    r = {"kind": "real", "cum_from": "2026-12-01", "server_utc_offset_h": 2}
    assert quant.since(r)[1] == quant.srv_ts("2026-12-01") - 7200  # 服务器 12-01 00:00 = UTC 11-30 22:00


def test_api_passes_range_through(monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    t = quant.Tracker(two_strats(), runner=lambda c, s: raw_ok(), snap_path=None, clock=lambda: float(T0 + 100))
    t.refresh_once()
    monkeypatch.setattr(quant, "_tracker", t)
    got = TestClient(api.app).get("/api/quant?range=7d").json()
    assert got["range"] == "7d" and got["range_start"] == T0 + 100 - 7 * DAY and len(got["order"]) == 2


# ---------- 账本：每日盈亏、够格线、出事汇总 ----------

def d_of(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def test_daily_sim_splits_server_days_and_opens_on_rebuilt_balance():
    s = cfg_sim(start_time=stamp(T0 - 60 * DAY), server_utc_offset_h=2)
    deals = [deal(T0 - 61 * DAY, 1, 777),  # 起点之前：不算
             deal(T0 - 58 * DAY, 1, 1000),  # 56 天之外：不出行，但算进之后的开盘余额
             deal(T0 + 3600, 1, 100), deal(T0 + DAY - 1, 1, -50, comm=-2),  # 服务器日 T0 的最后一秒
             deal(T0 + DAY, 0, comm=-1, entry=0),  # 下一服务器日的开仓：佣金算盈亏，不算平仓笔数
             deal(T0 + DAY + 5, 2, 5000, magic=0),  # 入金：不进盈亏，也不进开盘余额
             deal(T0 + DAY + 60, 1, 220)]
    now = T0 + DAY + 3600 - 2 * 3600  # 服务器时钟 = T0 + 1 天 + 1 小时
    rows = quant.daily(s, deals, int(now + 2 * 3600))
    assert rows == [{"d": d_of(T0), "pnl": 48.0, "ret": round(48 / 11000, 6), "n": 2},
                    {"d": d_of(T0 + DAY), "pnl": 219.0, "ret": round(219 / 11048, 6), "n": 1}]
    assert rows[-1]["pnl"] == quant.metrics(s, raw_ok(deals=deals), now, None)["today"]["pnl"]  # 和「今天」同一口径


def test_daily_window_is_56_server_days():
    s = cfg_sim(start_time=stamp(T0 - 100 * DAY))
    rows = quant.daily(s, [deal(T0 - 56 * DAY, 1, 1), deal(T0 - 55 * DAY, 1, 2)], T0 + 10)
    assert [r["d"] for r in rows] == [d_of(T0 - 55 * DAY)]


def test_daily_empty_and_non_positive_base_give_null_ret():
    assert quant.daily(cfg_sim(), [], T0 + 10) == []
    s = cfg_sim(start_balance=100.0)
    rows = quant.daily(s, [deal(T0 + 10, 1, -150), deal(T0 + DAY + 10, 1, 10), deal(T0 + 2 * DAY + 10, 1, 45)], T0 + 2 * DAY + 99)
    assert [(r["pnl"], r["ret"]) for r in rows] == [(-150.0, -1.5), (10.0, None), (45.0, None)]  # 开盘余额 -50、-40：不除
    assert quant.daily(cfg_sim(start_balance=0.0), [deal(T0 + 10, 1, 5)], T0 + 99)[0]["ret"] is None
    r = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0)}
    for cap in (0, -5000.0, "10000"):
        assert quant.daily({**r, "capital": cap}, [deal(T0 + 10, 1, 5)], T0 + 99)[0]["ret"] is None


def test_real_today_and_daily_share_a_timed_cum_from():
    r = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0 + 2 * 3600), "capital": 10000.0}
    deals = [deal(T0 + 3600, 1, 500), deal(T0 + 3 * 3600, 1, 20)]  # 第一笔在起点时分之前
    now = T0 + 5 * 3600
    m = quant.metrics(r, raw_ok(balance=0.0, equity=0.0, deals=deals), now, None)
    assert m["today"]["pnl"] == 20.0 == quant.daily(r, deals, now)[-1]["pnl"]
    assert quant.make_card(r, raw_ok(deals=deals), None, now, None, None)["cum_pnl"] == 20.0


def test_daily_real_ret_over_capital_or_null():
    r = {"id": "r", "name": "R", "exe": "x", "kind": "real", "cum_from": stamp(T0)}
    deals = [deal(T0 + 10, 2, 9000, magic=0), deal(T0 + 20, 1, 150), deal(T0 + DAY + 20, 1, -30)]
    assert [x["ret"] for x in quant.daily(r, deals, T0 + DAY + 99)] == [None, None]  # 没配 capital
    assert [x["ret"] for x in quant.daily({**r, "capital": 10000.0}, deals, T0 + DAY + 99)] == [0.015, -0.003]


Q = {"days": 30, "avg_daily": 0.006, "max_dd": 0.08}


def dds(bal, eq):
    return {"dd_balance": {"pct": bal}, "dd_equity": {"pct": eq}}


def test_qualify_takes_deepest_of_view_balance_and_equity_drawdown():
    v = {"days": 31.0, "rate": 0.007, "max_dd": -0.03}
    assert quant.qualify(v, dds(0.05, 0.04), Q)["max_dd"] == 0.05  # 余额最深
    assert quant.qualify({**v, "max_dd": -0.06}, dds(0.05, 0.04), Q)["max_dd"] == 0.06  # 曲线最深
    assert quant.qualify(v, dds(0.02, 0.07), Q) == {"days": 31.0, "avg_daily": 0.007, "max_dd": 0.07, "missing": [], "pass": True}  # 净值最深
    got = quant.qualify({**v, "days": 12.5}, dds(0.02, 0.09), Q)
    assert got["missing"] == ["days", "max_dd"] and got["pass"] is False


def test_qualify_limits_are_inclusive_and_each_one_counts():
    m = dds(0.01, 0.01)
    edge = quant.qualify({"days": 30, "rate": 0.006, "max_dd": -0.08}, m, Q)
    assert edge["pass"] is True and edge["max_dd"] == 0.08  # 正好压线算达标
    assert quant.qualify({"days": 29.99, "rate": 0.01, "max_dd": -0.01}, m, Q)["missing"] == ["days"]
    assert quant.qualify({"days": 40, "rate": 0.0059, "max_dd": -0.01}, m, Q)["missing"] == ["avg_daily"]
    assert quant.qualify({"days": 40, "rate": 0.01, "max_dd": -0.0801}, m, Q)["missing"] == ["max_dd"]


def test_qualify_never_passes_without_a_successful_read(tmp_path):
    good_view = {"days": 40, "rate": 0.01, "max_dd": -0.01}
    assert quant.qualify(good_view, dds(0.0, 0.0), Q)["pass"] is True
    got = quant.qualify(good_view, None, Q)
    assert got["pass"] is False and got["missing"] == ["days", "avg_daily", "max_dd"]
    assert quant.qualify(None, None, Q)["missing"] == ["days", "avg_daily", "max_dd"]
    # 重启后还没读到：曲线只有回放的快照，看着够格也不判达标
    f = tmp_path / "snap.jsonl"
    f.write_text("".join(json.dumps({"id": "s", "t": t, "eq": eq}) + "\n" for t, eq in [(T0 - 40 * DAY, 10000.0), (T0, 13000.0)]), encoding="utf-8")
    t = quant.Tracker({"python": "py", "strategies": [cfg_sim()]}, snap_path=f, clock=lambda: float(T0))
    c = t.snapshot()["cards"][0]
    assert c["status"] == "loading" and c["view"]["rate"] > Q["avg_daily"] and c["view"]["days"] >= 30
    assert c["qualify"]["pass"] is False and c["qualify"]["missing"] == ["days", "avg_daily", "max_dd"]


def test_qualify_max_dd_is_never_negative_zero():
    got = quant.qualify({"days": 1, "rate": 0.0, "max_dd": 0.0}, {}, Q)
    assert got["max_dd"] == 0 and math.copysign(1, got["max_dd"]) == 1.0
    assert "-0.0" not in json.dumps(got)


TH = {"dd_warn": 0.08, "floor_warn": 0.05, "stale_s": 135}


def test_card_alerts_each_kind():
    now = float(T0)
    ok = {"id": "a", "name": "A", "status": "ok", "metrics_at": now - 10, "ea": {"state": "on", "basis": "x"},
          "metrics": {"today": {"stop_out": 0}, "floor": {"pct": 0.2}}}
    assert quant.card_alerts(ok, {"dd_now": -0.05}, TH, now) == []
    assert quant.card_alerts({"id": "a", "name": "A", "status": "loading"}, None, TH, now) == []
    kinds = lambda c, v=None: [(a["kind"], a["level"]) for a in quant.card_alerts(c, v, TH, now)]
    off = {**ok, "ea": {"state": "off", "basis": "终端的算法交易开关是关的"}}
    assert kinds(off) == [("offline", "bad")] and "推断" in quant.card_alerts(off, None, TH, now)[0]["text"]
    real = {**ok, "kind": "real", "ea": {"state": "na", "basis": "参考账户"}, "terminal": {"running": True, "connected": True}}
    assert kinds(real) == []  # 真钱账户 EA 本来就是 na：不算掉线
    assert kinds({**real, "status": "offline"}) == [("offline", "bad")]
    assert kinds({**real, "terminal": {"running": True, "connected": False}}) == [("offline", "bad")]
    assert kinds({**ok, "metrics_at": now - 136}) == [("stale", "warn")]
    assert kinds({**ok, "status": "error", "metrics_at": None, "metrics": None}) == [("stale", "warn")]
    assert kinds(ok, {"dd_now": -0.081}) == [("dd", "warn")]
    assert kinds(ok, {"dd_now": -0.08}) == []  # 等于警戒线不报
    assert kinds({**ok, "metrics": {"floor": {"pct": 0.04}}}) == [("floor", "warn")]
    assert kinds({**ok, "metrics": {"floor": {"pct": 0.05}}}) == []  # 正好等于阈值：不算「不到」
    assert kinds({**ok, "metrics": {"floor": {"pct": 0.0}}}) == [("floor", "bad")]
    assert kinds({**ok, "metrics": {"floor": {"pct": -0.01}}}) == [("floor", "bad")]
    assert kinds({**ok, "metrics": {"today": {"stop_out": 2}}}) == [("stop_out", "bad")]
    assert kinds({**ok, "status": "offline", "ea": {"state": "off", "basis": "b"}, "metrics": {"today": {"stop_out": 2}}}) == [("offline", "bad")]  # 旧数里的强平不当今天的


def test_dd_alert_text_does_not_round_the_threshold():
    [a] = quant.card_alerts({"id": "a", "name": "A", "status": "ok", "metrics_at": float(T0)}, {"dd_now": -0.076},
                            {**TH, "dd_warn": 0.075}, float(T0))
    assert a["text"] == "A：当前回撤 7.6%（警戒线 7.5%）"  # 以前写成「7.6% 超过 8%」


def test_metrics_today_counts_stop_outs_for_sim():
    deals = [deal(T0 - 10, 1, -5, reason=quant.REASON_STOP_OUT), deal(T0 + 10, 1, -50, reason=quant.REASON_STOP_OUT)]
    assert quant.metrics(cfg_sim(start_time=stamp(T0 - DAY)), raw_ok(deals=deals), T0 + 99, None)["today"]["stop_out"] == 1


def ledger_tracker(cfg_extra=None, eq=10300.0, clock=None):
    sim = cfg_sim(id="sim", name="模拟", start_time=stamp(T0 - DAY), floor=9900.0)
    real = {"id": "r", "name": "真钱", "exe": "x", "kind": "real", "cum_from": stamp(T0 - DAY), "capital": 10000.0}
    deals = {"sim": [deal(T0 - DAY + 60, 1, 100), deal(T0 + 60, 1, 202)],
             "r": [deal(T0 - DAY + 50, 2, 8000, magic=0), deal(T0 - DAY + 60, 1, 50), deal(T0 + 60, 1, -30, reason=quant.REASON_STOP_OUT)]}
    cfg = {"python": "py", "strategies": [sim, real], **(cfg_extra or {})}
    return quant.Tracker(cfg, snap_path=None, clock=clock or (lambda: float(T0 + 3600)),
                         runner=lambda c, s: raw_ok(deals=deals[s["id"]], balance=10302.0, equity=eq if s["id"] == "sim" else 0.0))


def test_snapshot_ledger_fields_and_default_thresholds():
    t = ledger_tracker()
    t.refresh_once()
    snap = t.snapshot("7d")
    c = {x["id"]: x for x in snap["cards"]}
    assert c["sim"]["cum_pnl"] == 302.0 and c["r"]["cum_pnl"] == 20.0 == c["r"]["metrics"]["real"]["cum_pnl"]
    assert c["sim"]["daily"] == [{"d": d_of(T0 - DAY), "pnl": 100.0, "ret": 0.01, "n": 1},
                                 {"d": d_of(T0), "pnl": 202.0, "ret": 0.02, "n": 1}]
    assert c["r"]["daily"] == [{"d": d_of(T0 - DAY), "pnl": 50.0, "ret": 0.005, "n": 1},
                               {"d": d_of(T0), "pnl": -30.0, "ret": -0.003, "n": 1}]  # 入金不进来
    assert "qualify" not in c["r"]
    assert c["sim"]["qualify"]["missing"] == ["days"] and c["sim"]["qualify"]["days"] == 1.042
    assert snap["thresholds"] == {"dd_warn": 0.08, "floor_warn": 0.05, "stale_s": 3 * t.interval,
                                  "qualify": {"days": 30, "avg_daily": 0.006, "max_dd": 0.08}}
    # 真钱今天有强平（bad）排在模拟离本金线近（warn）前面，即便配置里模拟在前
    assert [(a["id"], a["kind"], a["level"]) for a in snap["alerts"]] == [("r", "stop_out", "bad"), ("sim", "floor", "warn")]


def test_alerts_config_overrides_thresholds():
    t = ledger_tracker({"alerts": {"floor_warn": 0.01, "stale_s": 999, "qualify": {"days": 1}}})
    t.refresh_once()
    snap = t.snapshot()
    assert snap["thresholds"]["floor_warn"] == 0.01 and snap["thresholds"]["stale_s"] == 999
    assert snap["thresholds"]["qualify"] == {"days": 1, "avg_daily": 0.006, "max_dd": 0.08}  # 只覆盖给了的那项
    assert [a["kind"] for a in snap["alerts"]] == ["stop_out"]  # 离本金线 4% 不再报
    assert snap["cards"][0]["qualify"]["pass"] is True


def test_offline_card_keeps_last_ledger_and_goes_stale():
    now = [float(T0 + 3600)]
    t = ledger_tracker(clock=lambda: now[0])
    t.refresh_once()
    t.runner = lambda c, s: {"terminal_running": False}
    now[0] += 600
    t.refresh_once()
    snap = t.snapshot()
    sim = snap["cards"][0]
    assert sim["status"] == "offline" and sim["cum_pnl"] == 302.0 and len(sim["daily"]) == 2
    # bad 在前；同级按配置里的账户顺序（sim 在 r 前，和 id 的字母序相反），同一账户按报的先后
    assert [(a["id"], a["kind"], a["level"]) for a in snap["alerts"]] == [
        ("sim", "offline", "bad"), ("r", "offline", "bad"), ("sim", "stale", "warn"), ("sim", "floor", "warn"), ("r", "stale", "warn")]


def test_qualify_and_dd_alert_use_all_range_not_the_requested_one():
    s = cfg_sim(id="sim", name="模拟", start_time=stamp(T0 - 40 * DAY))
    deals = [deal(T0 - 39 * DAY, 1, 2000), deal(T0 - 30 * DAY, 1, -1500)]  # 12000 跌到 10500：回撤 12.5%，发生在 7 天之外
    t = quant.Tracker({"python": "py", "strategies": [s]}, snap_path=None, clock=lambda: float(T0),
                      runner=lambda c, x: raw_ok(deals=deals, balance=10500.0, equity=10500.0))
    t.refresh_once()
    assert t.snapshot("7d")["cards"][0]["view"]["dd_now"] == 0 and t.snapshot("7d")["cards"][0]["view"]["days"] == 7
    for rng in ("today", "7d", "all"):
        snap = t.snapshot(rng)
        q = snap["cards"][0]["qualify"]
        assert (q["days"], q["max_dd"], q["missing"]) == (40.0, 0.125, ["avg_daily", "max_dd"]), rng
        assert [(a["id"], a["kind"], a["level"]) for a in snap["alerts"]] == [("sim", "dd", "warn")], rng


DEFAULT_TH = {"dd_warn": 0.08, "floor_warn": 0.05, "stale_s": 135, "qualify": {"days": 30, "avg_daily": 0.006, "max_dd": 0.08}}


@pytest.mark.parametrize("bad", [
    "坏的", 3, True, [],
    {"dd_warn": "0.1", "floor_warn": None, "stale_s": True, "dd_wran": 0.5},
    {"dd_warn": -0.1, "floor_warn": float("inf"), "stale_s": 0, "qualify": "x"},
    {"stale_s": float("nan"), "qualify": {"days": False, "max_dd": -1, "avg_daily": None, "dayz": 3}},
    {"qualify": {"days": "30", "avg_daily": float("-inf"), "max_dd": [0.1]}},
])
def test_bad_alerts_config_falls_back_to_defaults_without_500(bad, monkeypatch, caplog):
    from fastapi.testclient import TestClient
    from workbench import api
    t = ledger_tracker({"alerts": bad})
    t.refresh_once()
    monkeypatch.setattr(quant, "_tracker", t)
    r = TestClient(api.app).get("/api/quant")
    assert r.status_code == 200 and r.json()["thresholds"] == DEFAULT_TH  # 拼错的键也不往外带
    assert any("alerts" in rec.getMessage() for rec in caplog.records if rec.levelname == "WARNING")


def test_alerts_config_keeps_valid_numbers_and_drops_only_bad_ones(caplog):
    th = quant.thresholds({"dd_warn": 0, "stale_s": 60, "floor_warn": "x", "qualify": {"days": 7, "avg_daily": -0.001, "max_dd": True}}, 45)
    assert th == {"dd_warn": 0, "floor_warn": 0.05, "stale_s": 60, "qualify": {"days": 7, "avg_daily": -0.001, "max_dd": 0.08}}
    assert len(caplog.records) == 2  # floor_warn、qualify.max_dd
    caplog.clear()
    assert quant.thresholds(None, 45) == DEFAULT_TH and not caplog.records  # 没配 alerts 是正常情况，不记日志


# ---------- 倍数 ≤0：真钱亏穿本金、模拟亏穿起点靠入金续跑；一张卡出事不能让整页 500 ----------

def test_view_curve_through_zero_gives_minus_100_rate_and_keeps_drawdown():
    v = quant.view([(T0, 1.0), (T0 + 3 * DAY, -0.2)], "all", None)  # 以前：复数 → round 报 TypeError
    assert v["change"] == -1.2 and v["rate"] == -1.0 and v["max_dd"] == -1.2 and v["dd_now"] == -1.2
    assert quant.view([(T0, 1.0), (T0 + 3600, 0.0)], "7d", None)["rate"] == -1.0  # 刚好亏到 0 也一样


def test_view_non_positive_base_or_peak_gives_null_instead_of_dividing():
    z = quant.view([(T0, 0.0), (T0 + DAY, 0.5)], "all", None)  # 以前：ZeroDivisionError
    assert z["change"] is None and z["rate"] is None and z["dd_now"] == 0.0
    assert [p[2] for p in z["points"]] == [None, 0.0]  # 起点 0 不算回撤；之后峰值 > 0 照常
    n = quant.view([(T0, -0.5), (T0 + DAY, -0.2), (T0 + 2 * DAY, -0.3)], "all", None)
    assert n["change"] is None and n["rate"] is None and n["dd_now"] is None and n["max_dd"] == 0.0
    assert [p[2] for p in n["points"]] == [None, None, None]
    long = quant.view([(T0 + i * 60, -1.0 + i / 2000) for i in range(1000)], "all", None)  # 一桶多个 null 回撤点：降采样别比较 None
    assert long["points"][-1][1] == round(-1.0 + 999 / 2000, 6) and long["dd_now"] is None
    assert quant.view([(T0, -0.5), (T0 + DAY, -0.2)], "today", None)["rate"] is None


def bad_curve_tracker():
    """模拟 a 正常；真钱 r 亏掉 1.2 份本金（倍数 1.0 → -0.2）；模拟 b 的曲线按测试塞进去。"""
    real = {"id": "r", "name": "真钱", "exe": "x", "kind": "real", "cum_from": stamp(T0 - 3 * DAY), "capital": 10000.0}
    deals = {"a": [deal(T0 - DAY, 1, 300)], "b": [], "r": [deal(T0 - 2 * DAY, 1, -12000)]}
    cfg = {"python": "py", "strategies": [cfg_sim(id="a", name="A", start_time=stamp(T0 - 3 * DAY)),
                                          cfg_sim(id="b", name="B", start_time=stamp(T0 - 3 * DAY)), real]}
    t = quant.Tracker(cfg, snap_path=None, clock=lambda: float(T0),
                      runner=lambda c, s: raw_ok(deals=deals[s["id"]], balance=10300.0, equity=10300.0))
    t.refresh_once()
    return t


def get_quant(t, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    monkeypatch.setattr(quant, "_tracker", t)
    out = {}
    for rng in quant.RANGES:
        r = TestClient(api.app).get(f"/api/quant?range={rng}")
        assert r.status_code == 200, rng
        out[rng] = r.json()
    return out


@pytest.mark.parametrize("b_curve, check", [
    (None, lambda v: v["rate"] is not None),  # 只有真钱 r 穿过 0
    ([(T0 - 3 * DAY, 0.0), (T0 - DAY, 0.5)], lambda v: v["rate"] is None and v["change"] is None),  # 起点 0
    ([(T0 - 3 * DAY, -0.5), (T0 - DAY, -0.2)], lambda v: v["rate"] is None and v["dd_now"] is None),  # 峰值 ≤0
])
def test_api_survives_non_positive_curves_and_other_cards_are_untouched(b_curve, check, monkeypatch):
    t = bad_curve_tracker()
    before = get_quant(t, monkeypatch)
    if b_curve:
        t.hist["b"], t.snaps["b"], t._views = b_curve, [], {}
    got = get_quant(t, monkeypatch)
    for rng, snap in got.items():
        c = {x["id"]: x for x in snap["cards"]}
        assert c["a"]["view"] == {x["id"]: x for x in before[rng]["cards"]}["a"]["view"] and c["a"]["view"]["rate"] is not None
        # 真钱 r：自起点 / 7 天从 1.0 亏到 -0.2，日均记 -100%；今天的窗口从 -0.2 起，起点 ≤0 给 null
        assert c["r"]["view"]["last"] == -0.2 and c["r"]["view"]["rate"] == (None if rng == "today" else -1.0)
        assert ("r", "dd") in [(a["id"], a["kind"]) for a in snap["alerts"]]  # 亏穿本金照样报回撤（出事汇总用 all）
        if rng == "all":
            assert check(c["b"]["view"])
        if b_curve:
            assert "avg_daily" in c["b"]["qualify"]["missing"]  # 算不出日均 = 数据不足，不达标
            assert snap["order"] == (["a", "b", "r"] if rng == "today" else ["a", "r", "b"]) and not [a for a in snap["alerts"] if a["id"] == "b" and a["kind"] == "dd"]


def test_one_card_view_crash_only_nulls_its_own_view(monkeypatch, caplog):
    t = bad_curve_tracker()
    t.hist["b"], t.snaps["b"], t._views = [(T0 - 3 * DAY, 7.77)], [], {}
    orig = quant.view
    def view(pts, rng, r0):
        if pts and pts[0][1] == 7.77:
            raise RuntimeError("坏曲线")
        return orig(pts, rng, r0)
    monkeypatch.setattr(quant, "view", view)
    for snap in get_quant(t, monkeypatch).values():
        c = {x["id"]: x for x in snap["cards"]}
        assert c["b"]["view"] is None and c["a"]["view"]["rate"] is not None and c["r"]["view"] is not None
        assert snap["order"][0] == "a" and c["b"]["qualify"]["pass"] is False
    assert any(r.levelname == "ERROR" and r.exc_info and "b" in r.getMessage() for r in caplog.records)
