"""量化页「实时追踪」：只读 5 个在跑的 MT5 账户，后台定时刷新，接口直接返回缓存。

配置在 data/quant-live.json（被 .gitignore 忽略；格式见仓库根 quant-live.example.json，全是假数据）。
账号、券商、起点、本金线、Magic、实例路径只放那个文件，不进仓库。没配 → snapshot 返回 {"configured": false}。

读 MT5 的事交给 mt5_reader.py：每个账户一个子进程（用 mt5-strategy-reverser 的 .venv python，有超时），
一个账户超时或出错只让它那张卡出错。本模块只做三件事：起子进程、把原始读数算成页面要的数字、缓存。
时间口径：MT5 成交时间是「服务器时钟」（按 UTC 读出来），各账户和 UTC 差几小时写在配置的 server_utc_offset_h 里。
"""
import json
import logging
import math
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

CONFIG = Path("data/quant-live.json")  # 相对仓库根（服务从仓库根启动），和 load_config 一样
SNAPSHOTS = Path("data/quant-live-snapshots.jsonl")  # 本机记下的净值快照，算净值回撤用
READER = Path(__file__).with_name("mt5_reader.py")
CHILD_TIMEOUT = 40  # 一个账户读不完就杀掉子进程；读一次通常不到 1 秒
FLOW_TYPES = {2, 3, 4, 5, 6}  # DEAL_TYPE_BALANCE / CREDIT / CHARGE / CORRECTION / BONUS：入金、出金、赠金、改账，不是交易盈亏
REASON_STOP_OUT = 6  # DEAL_REASON_SO
EA_LOG_MAX_MIN = 60  # EA 日志多久内有动静算「在线」，日结型的 EA 在配置里调大
EA_DEAL_MAX_H = 24  # 这个 Magic 多久内有成交算「在线」
DAY = 86400
DAILY_DAYS = 56  # 每日账本回多少个服务器日
# 出事汇总的阈值；quant-live.json 的 alerts 可以覆盖（stale_s 默认 3 × 刷新间隔，在 Tracker 里补）
THRESHOLDS = {"dd_warn": 0.08, "floor_warn": 0.05, "qualify": {"days": 30, "avg_daily": 0.006, "max_dd": 0.08}}
# alerts 里认识的键和各自的取值范围（health.check_quant 用同一份报不认识的键）
ALERT_RULES = {"dd_warn": lambda v: v >= 0, "floor_warn": lambda v: v >= 0, "stale_s": lambda v: v > 0}
QUALIFY_RULES = {"days": lambda v: v >= 0, "avg_daily": lambda v: True, "max_dd": lambda v: v >= 0}


log = logging.getLogger(__name__)


def usable(s) -> bool:
    """缺 id / name / exe 或根本不是对象的账户跳过（health.check_quant 用同一条规则报给人看）。"""
    return isinstance(s, dict) and all(s.get(k) for k in ("id", "name", "exe"))


def load(path: Path = CONFIG) -> dict | None:
    """没有、空的、坏的、没有能用的策略都当没配；坏掉的那几个账户跳过，别的照常（以前一个 null 就让服务起不来）。"""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig") or "null")
    except (OSError, ValueError):
        return None
    if not (isinstance(raw, dict) and raw.get("python") and isinstance(raw.get("strategies"), list)):
        return None
    good = [s for s in raw["strategies"] if usable(s)]
    if len(good) < len(raw["strategies"]):
        log.error("quant-live.json 有 %d 个账户缺 id / name / exe 或不是对象，已跳过", len(raw["strategies"]) - len(good))
    return {**raw, "strategies": good} if good else None


def srv_ts(text: str) -> int:
    """配置里的服务器时钟时间 'YYYY-MM-DD' 或 'YYYY-MM-DD HH:MM' → 和成交时间同一把尺的秒数。"""
    fmt = "%Y-%m-%d %H:%M" if " " in text.strip() else "%Y-%m-%d"
    return int(datetime.strptime(text.strip(), fmt).replace(tzinfo=timezone.utc).timestamp())


# ---------- 纯计算 ----------
# 成交行：[time, type, entry, magic, reason, profit, commission, swap, fee, volume]

def pnl(d: list) -> float:
    return d[5] + d[6] + d[7] + d[8]


def trading_pnl(deals: list, t0: int | None = None, t1: int | None = None) -> float:
    """交易盈亏：剔除入金、出金、赠金、改账，只算买卖成交的盈亏 + 佣金 + 隔夜费 + 手续费。"""
    return round(sum(pnl(d) for d in deals if d[1] not in FLOW_TYPES and (t0 is None or d[0] >= t0) and (t1 is None or d[0] < t1)), 2)


def pnl_steps(deals: list, t0: int) -> list[tuple[int, float]]:
    """起点之后每笔有盈亏的买卖成交：(服务器时钟秒, 交易盈亏)，按时间排好；出入金不进来。"""
    return [(d[0], pnl(d)) for d in sorted(deals, key=lambda x: x[0]) if d[0] >= t0 and d[1] not in FLOW_TYPES and pnl(d)]


def balance_curve(deals: list, start_balance: float, t0: int) -> list[float]:
    """从起点余额出发，每笔有盈亏的成交之后的余额（出入金不进来，所以回撤不会被转账带偏）。"""
    cur, out = start_balance, [start_balance]
    for _, v in pnl_steps(deals, t0):
        cur += v
        out.append(round(cur, 2))
    return out


def srv_date(day: int) -> str:
    return datetime.fromtimestamp(day * DAY, timezone.utc).strftime("%Y-%m-%d")


def daily(s: dict, deals: list, srv_now: int) -> list[dict]:
    """近 DAILY_DAYS 个服务器日里每个有买卖成交的日子：pnl 口径同「今天」（不含出入金），n 同今天的平仓笔数。
    ret：真钱 = pnl ÷ capital（没配是 null）；模拟 = pnl ÷ 当天开盘余额（起点余额 + 之前的交易盈亏，出入金不进来）。"""
    real = s.get("kind") == "real"
    t0, first = srv_ts(since(s)[0]), srv_now // DAY - (DAILY_DAYS - 1)
    bal, rows = s.get("start_balance") or 0.0, {}
    for d in sorted((d for d in deals if d[0] >= t0 and d[1] not in FLOW_TYPES), key=lambda d: d[0]):
        if d[0] // DAY >= first:
            r = rows.setdefault(d[0] // DAY, {"open": bal, "pnl": 0.0, "n": 0})
            r["pnl"] += pnl(d)
            r["n"] += d[2] != 0
        bal += pnl(d)
    out = []
    for k, r in sorted(rows.items()):
        base = s.get("capital") if real else r["open"]
        ok = isinstance(base, (int, float)) and base > 0  # 本金没配、为 0 或亏到负数：收益率没意义
        out.append({"d": srv_date(k), "pnl": round(r["pnl"], 2), "ret": round(r["pnl"] / base, 6) if ok else None, "n": r["n"]})
    return out


def qualify(v: dict | None, m: dict | None, q: dict) -> dict:
    """模拟策略够不够格：view(..., "all") 的天数和按天复利的日均；回撤取曲线、余额、净值里最深的（正数）。missing = 没达标的条件。
    一次都没读成功过（m 是 None）：只有回放的快照，不判达标。"""
    dds = ([max(0.0, -v["max_dd"])] if v else []) + [x["pct"] for x in ((m or {}).get("dd_balance"), (m or {}).get("dd_equity")) if x]
    out = {"days": v["days"] if v else 0, "avg_daily": v["rate"] if v else None, "max_dd": max(dds) if dds else None}
    out["missing"] = [k for k in ("days", "avg_daily", "max_dd")
                      if m is None or out[k] is None or (out[k] > q[k] if k == "max_dd" else out[k] < q[k])]
    out["pass"] = not out["missing"]
    return out


def card_alerts(c: dict, v: dict | None, th: dict, now: float) -> list[dict]:
    """一张卡要报的事：掉线、数据过期、回撤过线、离本金线太近、今天有强平。还在等第一次读取的不报。
    掉线：模拟账户沿用 ea_state 的推断；真钱账户 EA 本来就是 na，只看终端没运行或没连上服务器。"""
    if c.get("status") == "loading":
        return []
    name, m, ea = c["name"], c.get("metrics") or {}, c.get("ea") or {}
    out = []
    def add(kind, level, text):
        out.append({"id": c["id"], "kind": kind, "level": level, "text": f"{name}：{text}"})
    if c.get("kind") == "real":
        if c.get("status") == "offline":
            add("offline", "bad", "终端没在运行")
        elif c.get("status") == "ok" and not (c.get("terminal") or {}).get("connected"):
            add("offline", "bad", "终端没连上服务器")
    elif ea.get("state") == "off":
        add("offline", "bad", f"{ea['basis']}（推断）")
    at = c.get("metrics_at")
    if at is None:
        add("stale", "warn", "还没读到过数据")
    elif now - at > th["stale_s"]:
        add("stale", "warn", f"数据停在 {ago(now - at)}")
    if v and v["dd_now"] is not None and -v["dd_now"] > th["dd_warn"]:
        add("dd", "warn", f"当前回撤 {-v['dd_now']:.1%}（警戒线 {th['dd_warn'] * 100:g}%）")
    fl = m.get("floor")
    if fl and fl["pct"] < th["floor_warn"]:
        add("floor", "bad" if fl["pct"] <= 0 else "warn",
            "净值已到本金线以下" if fl["pct"] <= 0 else f"离本金线只剩 {fl['pct']:.1%}")
    if c.get("status") == "ok" and (m.get("today") or {}).get("stop_out"):
        add("stop_out", "bad", f"今天有 {m['today']['stop_out']} 笔强平")
    return out


# ---------- 曲线：相对起点的倍数随时间 ----------
# 点都是 (unix 秒, 倍数)。模拟策略 = 余额 ÷ 起点余额（成交重建，之后接净值快照）；
# 真钱参考账户余额常为 0，按 1 + 累计交易盈亏 ÷ 本金（配置 capital）。

RANGES = ("today", "7d", "all")
VIEW_POINTS = 200  # 一条线按时间分多少桶；每桶最多留 4 个点（最低、最高、最深回撤、最后），极值不丢


def history_points(s: dict, deals: list) -> list[tuple[float, float]]:
    """用成交记录重建的倍数曲线，从起点 1.0 开始；出入金剔除，和交易盈亏同一口径。真钱账户没配 capital 就没有曲线。"""
    off = s.get("server_utc_offset_h", 0) * 3600
    if s.get("kind") == "real":
        cap, t0 = s.get("capital"), srv_ts(s["cum_from"])
        if not cap:
            return []
        cur, out = 0.0, [(t0 - off, 1.0)]
        for t, v in pnl_steps(deals, t0):
            cur += v
            out.append((t - off, round(1 + cur / cap, 6)))
        return out
    start, t0 = s["start_balance"], srv_ts(s["start_time"])
    cur, out = start, [(t0 - off, 1.0)]
    for t, v in pnl_steps(deals, t0):
        cur += v
        out.append((t - off, round(cur / start, 6)))
    return out


def join_series(hist: list, snaps: list, start: float | None) -> list[tuple[float, float]]:
    """成交重建的余额曲线接上净值快照：第一笔快照之前用余额，之后用净值（含浮动）。"""
    if not snaps or not start:
        return list(hist)
    t1 = snaps[0][0]
    return [p for p in hist if p[0] < t1] + [(t, round(eq / start, 6)) for t, eq in snaps]


def since(s: dict) -> tuple[str, int]:
    """起点：配置里的原文（服务器日历，和 MT5 里看到的一致）和对应的 unix 秒（和曲线横轴同一把尺）。"""
    text = s["cum_from"] if s.get("kind") == "real" else s["start_time"]
    return text, srv_ts(text) - s.get("server_utc_offset_h", 0) * 3600


def range_start(rng: str, now: float) -> float | None:
    """今天 = 本机今天 0 点；7 天 = 现在往前 7×24 小时；自起点 = 不裁。"""
    if rng == "today":
        lt = time.localtime(now)
        return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    return now - 7 * 86400 if rng == "7d" else None


def view(pts: list, rng: str, r0: float | None) -> dict | None:
    """把一条曲线裁到时间范围里，并算出这段的数字。
    base：这段开头的倍数（今天 / 7 天 页面按它重新从 1.0 画）；rate：今天 = 今天涨了多少，其余 = 按天复利的日均增长率
    （不足 1 天按 1 天算，免得几小时的涨跌被放大成吓人的日均）；peak / max_dd / dd_now 都在这段里按绝对倍数算。
    points：[时间, 倍数, 离这段最高点跌了多少]，按时间分成 VIEW_POINTS 桶，每桶按时间顺序留最低、最高、最深回撤和最后一点；
    只留最后一点会把半天内跌下去又涨回来的深谷抹平（12-14 第一版就把真钱参考账户的一个深谷画平了）。"""
    pts = sorted(pts)
    if not pts:
        return None
    if r0 is None or pts[0][0] >= r0:
        vis = pts
    else:
        before = [p for p in pts if p[0] <= r0]
        vis = [(r0, before[-1][1])] + [p for p in pts if p[0] > r0]
    base, last = vis[0][1], vis[-1][1]
    days = (vis[-1][0] - vis[0][0]) / 86400
    # 倍数可能 ≤0（真钱亏穿本金、模拟亏穿起点靠入金续跑）：起点 ≤0 涨跌没意义给 null；亏到 ≤0 日均记 -100%
    change = last / base - 1 if base > 0 else None
    rate = (change if rng == "today" or change is None else
            (last / base) ** (1 / max(1.0, days)) - 1 if last > 0 else -1.0)
    peak, max_dd, rows = vis[0][1], 0.0, []
    for t, v in vis:
        peak = max(peak, v)
        dd = v / peak - 1 if peak > 0 else None  # 最高点都 ≤0：回撤没有分母，这一点不算
        if dd is not None:
            max_dd = min(max_dd, dd)
        rows.append((t, v, dd))
    out = [rows[0]]
    if len(rows) > 1:
        a, span = rows[0][0], (rows[-1][0] - rows[0][0]) or 1
        buckets: dict[int, list] = {}
        for r in rows[1:]:
            buckets.setdefault(min(VIEW_POINTS - 1, int((r[0] - a) / span * VIEW_POINTS)), []).append(r)
        for _, b in sorted(buckets.items()):
            keep = {min(b, key=lambda r: r[1]), max(b, key=lambda r: r[1]), min(b, key=lambda r: r[2] or 0.0), b[-1]}
            out += sorted(keep)
    r6 = lambda x: None if x is None else round(x, 6)
    return {"t0": vis[0][0], "t1": vis[-1][0], "base": base, "last": last, "change": r6(change), "rate": r6(rate),
            "days": round(days, 3), "peak": peak, "max_dd": round(max_dd, 6), "dd_now": r6(last / peak - 1 if peak > 0 else None),
            "points": [[round(t), round(v, 6), r6(dd)] for t, v, dd in out]}


def max_drawdown(values: list[float]) -> dict:
    """峰谷回撤：{pct 0–1, amount}。"""
    peak, worst = values[0] if values else 0, {"pct": 0.0, "amount": 0.0}
    for v in values:
        peak = max(peak, v)
        if peak > 0 and (peak - v) / peak > worst["pct"]:
            worst = {"pct": round((peak - v) / peak, 6), "amount": round(peak - v, 2)}
    return worst


def ago(sec: float | None) -> str:
    if sec is None:
        return ""
    m = int(sec // 60)
    return f"{int(sec)} 秒前" if m < 1 else f"{m} 分钟前" if m < 120 else f"{m // 60} 小时前" if m < 2880 else f"{m // 1440} 天前"


def ea_state(raw: dict, s: dict, srv_now: int) -> dict:
    if s.get("kind") == "real":
        return {"state": "na", "basis": "参考账户，只看账户本身", "inferred": False}
    """EA 在不在线没法直接问 MT5，只能推断：终端在跑、连着服务器、允许算法交易，再加近期有动静（EA 日志或这个 Magic 的成交）。"""
    if not raw.get("terminal_running"):
        return {"state": "off", "basis": "终端没在运行", "inferred": True}
    if not raw.get("connected"):
        return {"state": "off", "basis": "终端没连上服务器", "inferred": True}
    if not raw.get("algo_allowed"):
        return {"state": "off", "basis": "终端的算法交易开关是关的", "inferred": True}
    magics = set(s.get("magics") or [])
    last = max((d[0] for d in raw.get("deals", []) if d[3] in magics and d[1] in (0, 1)), default=None)
    log_age, deal_age = raw.get("ea_log_age_s"), None if last is None else srv_now - last
    log_max, deal_max = s.get("ea_log_max_min", EA_LOG_MAX_MIN) * 60, s.get("ea_deal_max_h", EA_DEAL_MAX_H) * 3600
    basis = []
    if log_age is not None and log_age <= log_max:
        basis.append(f"EA 日志 {ago(log_age)}")
    if deal_age is not None and deal_age <= deal_max:
        basis.append(f"该 Magic 成交 {ago(deal_age)}")
    if basis:
        return {"state": "on", "basis": "；".join(basis), "inferred": True}
    return {"state": "unconfirmed", "basis": "终端正常，但没看到近期 EA 活动" + (f"（日志 {ago(log_age)}）" if log_age is not None else ""), "inferred": True}


class EquityTrack:
    """净值回撤要快照：从现在起每次刷新记一笔净值，在这里连续算峰值和最大回撤。"""

    def __init__(self):
        self.peak = self.since = None
        self.dd = {"pct": 0.0, "amount": 0.0}
        self.n = 0

    def add(self, t: float, equity: float):
        self.since = self.since or t
        self.n += 1
        self.peak = equity if self.peak is None else max(self.peak, equity)
        if self.peak > 0 and (self.peak - equity) / self.peak > self.dd["pct"]:
            self.dd = {"pct": round((self.peak - equity) / self.peak, 6), "amount": round(self.peak - equity, 2)}

    def out(self) -> dict:
        return {**self.dd, "since": self.since, "n": self.n}


def metrics(s: dict, raw: dict, now: float, track: EquityTrack | None) -> dict:
    """原始读数 → 页面上的数字。s 是这个策略的配置；真钱参考账户（kind=real）不算起点倍数，只算交易盈亏。"""
    off = s.get("server_utc_offset_h", 0) * 3600
    srv_now = int(now + off)
    day0 = srv_now // 86400 * 86400
    day0 = max(day0, srv_ts(since(s)[0]))  # 今天的统计不含起点之前的成交（换 EA 时清掉的旧单）；和 daily 同一个起点
    deals = raw.get("deals", [])
    magics = set(s.get("magics") or [])
    pos = [p for p in raw.get("positions", []) if not magics or p["magic"] in magics]
    m = {"balance": raw["balance"], "equity": raw["equity"], "currency": raw.get("currency", ""),
         "positions": {"n": len(pos), "floating": round(sum(p["profit"] + p["swap"] for p in pos), 2),
                       "n_other": len(raw.get("positions", [])) - len(pos)},
         "today": {"pnl": trading_pnl(deals, day0), "n_deals": sum(1 for d in deals if d[0] >= day0 and d[1] not in FLOW_TYPES and d[2] != 0),
                   "stop_out": sum(1 for d in deals if d[0] >= day0 and d[4] == REASON_STOP_OUT)}}
    if s.get("kind") == "real":
        cum0 = srv_ts(s["cum_from"])
        so = [d for d in deals if d[4] == REASON_STOP_OUT and d[0] >= cum0]
        m["real"] = {"cum_from": s["cum_from"], "cum_pnl": trading_pnl(deals, cum0),
                     "stop_out_today": sum(d[0] >= day0 for d in so), "stop_out_cum": len(so),
                     "flow_rows": sum(1 for d in deals if d[1] in FLOW_TYPES and d[0] >= cum0), "capital": s.get("capital")}
        return m
    start, t0 = s["start_balance"], srv_ts(s["start_time"])
    curve = balance_curve(deals, start, t0)
    m.update(start_balance=start, start_time=s["start_time"], multiple=round(raw["equity"] / start, 5),
             dd_balance={**max_drawdown(curve), "n": len(curve) - 1}, dd_equity=track.out() if track else None)
    if s.get("lot_base"):
        m["lot_mult"], m["lot_base"] = round(raw["balance"] / s["lot_base"], 4), s["lot_base"]
    if s.get("floor"):
        m["floor"] = {"line": s["floor"], "distance": round(raw["equity"] - s["floor"], 2), "pct": round(raw["equity"] / s["floor"] - 1, 5)}
    return m


def make_card(s: dict, raw: dict | None, err: str | None, now: float, track: EquityTrack | None, prev: dict | None) -> dict:
    """一张卡。出错或终端离线时保留上一次读到的数字（页面灰显并标明是哪时的），不拿旧数当新数。"""
    card = {"id": s["id"], "name": s["name"], "sub": s.get("sub", ""), "kind": s.get("kind", "sim"),
            "short": s.get("short") or s["name"], "tz": s.get("server_utc_offset_h", 0), "fetched_at": now,
            "cum_pnl": (prev or {}).get("cum_pnl"), "daily": (prev or {}).get("daily")}
    prev_m = (prev or {}).get("metrics")
    prev_at = (prev or {}).get("metrics_at")
    if err or raw is None:
        return {**card, "status": "error", "error": err or "没有读到数据", "metrics": prev_m, "metrics_at": prev_at,
                "terminal": None, "ea": {"state": "unknown", "basis": "读取失败", "inferred": True}}
    if not raw.get("terminal_running"):
        return {**card, "status": "offline", "error": None, "metrics": prev_m, "metrics_at": prev_at,
                "terminal": {"running": False, "connected": False, "algo": False},
                "ea": ea_state(raw, s, int(now))}
    if raw.get("error"):
        return {**card, "status": "error", "error": raw["error"], "metrics": prev_m, "metrics_at": prev_at,
                "terminal": {"running": True, "connected": False, "algo": False}, "ea": {"state": "unknown", "basis": "读取失败", "inferred": True}}
    srv_now = int(now + s.get("server_utc_offset_h", 0) * 3600)
    deals = raw.get("deals", [])
    card.update(cum_pnl=trading_pnl(deals, srv_ts(since(s)[0])), daily=daily(s, deals, srv_now))
    return {**card, "status": "ok", "error": None, "metrics": metrics(s, raw, now, track), "metrics_at": now,
            "terminal": {"running": True, "connected": raw["connected"], "algo": raw["algo_allowed"], "real_account": raw.get("real")},
            "ea": ea_state(raw, s, srv_now)}


def _good(v, rule) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and rule(v)


def thresholds(ov, interval: int) -> dict:
    """默认阈值 + quant-live.json 的 alerts。按白名单逐项校验：不合法的回退默认值并记日志，不认识的键丢掉不往外带。"""
    out = {**THRESHOLDS, "stale_s": 3 * interval, "qualify": dict(THRESHOLDS["qualify"])}
    if ov is None:
        return out
    if not isinstance(ov, dict):
        log.warning("quant-live.json 的 alerts 不是对象，全部用默认阈值")
        return out
    q = ov.get("qualify", {})
    if not isinstance(q, dict):
        log.warning("quant-live.json 的 alerts.qualify 不是对象，用默认值")
        q = {}
    for src, dst, rules, where in ((ov, out, ALERT_RULES, ""), (q, out["qualify"], QUALIFY_RULES, "qualify.")):
        for k, rule in rules.items():
            if k not in src:
                continue
            if _good(src[k], rule):
                dst[k] = src[k]
            else:
                log.warning("quant-live.json 的 alerts.%s%s 不是合法的数，用默认值", where, k)
    return out


# ---------- 子进程 + 缓存 ----------

def run_reader(cfg: dict, s: dict) -> dict:
    spec = {"exe": s["exe"], "login": s.get("login"), "ea": s.get("ea"), "inst_dir": str(Path(s["exe"]).parent),
            "from_ts": srv_ts(s.get("history_from") or s.get("start_time") or s["cum_from"])}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.run([cfg["python"], str(READER)], input=json.dumps(spec), capture_output=True, text=True,
                       timeout=CHILD_TIMEOUT, creationflags=flags, encoding="utf-8", errors="replace")
    if p.returncode:
        tail = (p.stderr.strip().splitlines() or [""])[-1][:140]
        raise RuntimeError(f"读取脚本出错（退出码 {p.returncode}）{tail}")
    return json.loads(p.stdout)


class Tracker:
    def __init__(self, cfg: dict, runner=run_reader, snap_path: Path | None = SNAPSHOTS, clock=time.time):
        self.cfg, self.runner, self.snap_path, self.clock = cfg, runner, snap_path, clock
        self.interval = max(30, min(120, cfg.get("interval_s", 45)))
        self.thresholds = thresholds(cfg.get("alerts"), self.interval)
        self.cards: dict[str, dict] = {}
        self.tracks = {s["id"]: EquityTrack() for s in cfg["strategies"]}
        self.hist: dict[str, list] = {}  # 成交重建的倍数曲线，每轮读到成交就整条换掉
        self.snaps: dict[str, list] = {s["id"]: [] for s in cfg["strategies"]}  # (t, 净值)，和快照文件同一份
        self.updated_at: float | None = None
        self._views: dict = {}  # (范围, updated_at) → 结果：曲线只在刷新后才变；出事汇总还要另算一份 all
        self._lock = threading.Lock()
        self._replay()

    def _replay(self):
        """重启后从本机快照文件把净值峰值和回撤接上。"""
        try:
            for ln in Path(self.snap_path).read_text(encoding="utf-8").splitlines():
                r = json.loads(ln)
                if r["id"] in self.tracks:
                    self.tracks[r["id"]].add(r["t"], r["eq"])
                    self.snaps[r["id"]].append((r["t"], r["eq"]))
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _one(self, s: dict) -> dict:
        now = self.clock()
        raw = err = None
        try:
            raw = self.runner(self.cfg, s)
        except subprocess.TimeoutExpired:
            err = f"读取超过 {CHILD_TIMEOUT} 秒没回，已放弃这一次"
        except Exception as e:  # noqa: BLE001 -- 一个账户的任何错都只留在它自己那张卡上
            err = f"{type(e).__name__}: {e}"[:200]
        track = self.tracks[s["id"]]
        good = raw and raw.get("terminal_running") and not raw.get("error")
        if good:
            try:
                h = history_points(s, raw.get("deals", []))
                if h and s.get("kind") == "real":
                    h.append((now, h[-1][1]))  # 真钱账户不记净值快照：把最后的累计盈亏延到现在，线才画到此刻
                with self._lock:
                    self.hist[s["id"]] = h
            except Exception:  # noqa: BLE001 -- 曲线算不出来不影响卡上的数字
                pass
        if good and s.get("kind") != "real":
            track.add(now, raw["equity"])
            with self._lock:
                self.snaps[s["id"]].append((now, raw["equity"]))
            if self.snap_path:
                try:
                    with open(self.snap_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps({"id": s["id"], "t": round(now), "eq": raw["equity"], "bal": raw["balance"]}) + "\n")
                except OSError:
                    pass
        try:
            card = make_card(s, raw, err, now, track, self.cards.get(s["id"]))
        except Exception as e:  # noqa: BLE001
            card = make_card(s, None, f"算数字时出错：{type(e).__name__}", now, track, self.cards.get(s["id"]))
        with self._lock:
            self.cards[s["id"]] = card
        return card

    def refresh_once(self):
        with ThreadPoolExecutor(max_workers=len(self.cfg["strategies"])) as ex:
            list(ex.map(self._one, self.cfg["strategies"]))
        self.updated_at = self.clock()

    def run_forever(self, stop: threading.Event):
        while True:
            try:
                self.refresh_once()
            except Exception:  # noqa: BLE001 -- 后台线程不能因为一轮出错就死掉
                pass
            if stop.wait(self.interval):
                return

    def views(self, rng: str) -> dict:
        """每个策略在这个时间范围里的曲线和数字；同一轮刷新里重复请求直接用上次算的。"""
        key = (rng, self.updated_at)
        if key in self._views:
            return self._views[key]
        with self._lock:
            series = {s["id"]: join_series(self.hist.get(s["id"], []), list(self.snaps[s["id"]]), s.get("start_balance"))
                      for s in self.cfg["strategies"]}
        r0 = range_start(rng, self.updated_at or self.clock())
        out = {}
        for k, v in series.items():
            try:
                out[k] = view(v, rng, r0)
            except Exception:  # 一张卡算不出来只让它没有曲线，别让整页 500
                log.exception("量化曲线 %s 算不出来", k)
                out[k] = None
        self._views = {k: v for k, v in self._views.items() if k[1] == self.updated_at} | {key: out}
        return out

    def snapshot(self, rng: str = "all") -> dict:
        rng = rng if rng in RANGES else "all"
        vs = self.views(rng)
        with self._lock:
            cards = [{**(self.cards.get(s["id"]) or {"id": s["id"], "name": s["name"], "sub": s.get("sub", ""), "kind": s.get("kind", "sim"),
                                                     "short": s.get("short") or s["name"], "status": "loading"}), "view": vs.get(s["id"]),
                      "color": i, "since": since(s)[0], "since_ts": since(s)[1], "compound": s.get("kind") != "real"}
                     for i, s in enumerate(self.cfg["strategies"])]
        # 按这段的增长速度从快到慢；没有曲线的排最后
        order = [c["id"] for c in sorted(cards, key=lambda c: -c["view"]["rate"] if c["view"] and c["view"]["rate"] is not None else float("inf"))]
        now, va, th = self.clock(), self.views("all"), self.thresholds
        for c, s in zip(cards, self.cfg["strategies"]):
            if s.get("kind") != "real":
                c["qualify"] = qualify(va.get(s["id"]), c.get("metrics"), th["qualify"])
        alerts = [a for c in cards for a in card_alerts(c, va.get(c["id"]), th, now)]
        alerts.sort(key=lambda a: a["level"] != "bad")  # 稳定排序：同级保持账户顺序
        return {"configured": True, "now": now, "interval": self.interval, "updated_at": self.updated_at, "range": rng,
                "range_start": range_start(rng, self.updated_at or now), "order": order, "cards": cards,
                "thresholds": th, "alerts": alerts}


_tracker: Tracker | None = None
_stop = threading.Event()


def start(path: Path = CONFIG) -> bool:
    """服务启动时调一次：配好了就起后台刷新线程；没配返回 False。"""
    global _tracker
    cfg = load(path)
    if not cfg or _tracker:
        return bool(_tracker)
    _tracker = Tracker(cfg)
    threading.Thread(target=_tracker.run_forever, args=(_stop,), daemon=True, name="quant-live").start()
    return True


def stop():
    _stop.set()


def snapshot(rng: str = "all") -> dict:
    return _tracker.snapshot(rng) if _tracker else {"configured": False}


if __name__ == "__main__":  # 只想看一眼：python -m workbench.quant → 读一轮打印（不写快照文件）
    c = load()
    if not c:
        sys.exit("没配 data/quant-live.json")
    t = Tracker(c, snap_path=None)
    t.refresh_once()
    print(json.dumps(t.snapshot(), ensure_ascii=False, indent=1))
