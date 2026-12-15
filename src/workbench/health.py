"""健康检查和配置检查。

/api/health 真的干一点活（SQLite select 1、读日程、查配置），证明服务能处理请求，不只是进程还在。
状态只有 ok / degraded：配置错、路径不对、读得慢都是 degraded，重启修不好；
「卡死」由自启脚本判断（这个接口根本不应答），只有那时才重启。
配置检查在服务启动时也跑一次，写进 data/autostart.log。
只返回状态和人话：不带配置值、路径、密钥、账户名、账户号；账户只说「第 N 个」。
"""
import asyncio
import dataclasses
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from workbench import quant, schedule
from workbench.config import RETIRED, Config, from_raw, unknown_key

CONFIG = Path("data/config.json")
STARTUP_LOG = Path("data/autostart.log")  # 和 autostart.ps1 同一个文件
CHECK_TIMEOUT = 2.0  # 每项子检查超过这么久算「慢」（degraded）；读配置 + 其余并发，合起来也在自启脚本的 5 秒内

CONFIG_KEYS = {f.name for f in dataclasses.fields(Config)}
CONFIG_REQUIRED = {f.name for f in dataclasses.fields(Config)
                   if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING} - {"map_html"}  # load_config 给 map_html 补了空串
CONFIG_PATHS = ("schedule_json", "map_html", "courses_dir",
                "map_progress_json", "gcal_dir", "memory_dir", "vault_dir", "practice_dir")
# 没配就关掉的功能
CONFIG_OPTIONAL = {
    "map_progress_json": "训练地图进度、AI 学习课和编码课用不了",
    "gcal_dir": "不同步 Google 日历",
    "memory_dir": "AI 不读写记忆文件",
    "vault_dir": "健身记录、没懂的问题不抄进知识库，法语纠错本读不到",
}
# quant.py 认识的键（tests/test_health.py 用 ast 扫 quant.py，新增的键没登记就失败）
QUANT_TOP = {"python", "interval_s", "strategies", "alerts"}
QUANT_STRATEGY = {"id", "name", "short", "sub", "kind", "exe", "login", "ea", "magics", "start_balance", "start_time",
                  "history_from", "server_utc_offset_h", "lot_base", "ea_log_max_min", "ea_deal_max_h", "floor",
                  "capital", "cum_from"}
_MISSING = object()  # 文件不在
_UNSET = object()    # 没传 raw，自己去读


def _item(level: str, kind: str, msg: str) -> dict:
    """level：error 读不了 / warn 能跑但有问题 / info 只是提示。kind：missing unknown path off capital bad。"""
    return {"level": level, "kind": kind, "msg": msg}


def _unknown(raw: dict, known: set, where: str) -> list[dict]:
    # 下划线开头的是注释（示例文件里的 _说明）
    return [_item("warn", "unknown", f"{where}里有{unknown_key(k)}（拼错了？已忽略）")
            for k in raw if k not in known and not str(k).startswith("_")]


def _read(path: Path):
    """JSON 内容；文件不在是 _MISSING，读不出来是那个异常。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig") or "null")
    except FileNotFoundError:
        return _MISSING
    except (OSError, ValueError) as e:
        return e


def _missing_path(v) -> bool:
    return isinstance(v, str) and bool(v) and not Path(v).exists()


def check_config(path: Path = CONFIG, raw=_UNSET) -> list[dict]:
    raw = _read(path) if raw is _UNSET else raw
    if raw is _MISSING:
        return [_item("error", "missing", "没有 data/config.json（照 config.example.json 抄一份）")]
    if isinstance(raw, Exception):
        return [_item("error", "bad", f"data/config.json 读不出来（{type(raw).__name__}）")]
    if not isinstance(raw, dict):
        return [_item("error", "bad", "data/config.json 顶层不是对象")]
    out = [_item("error", "missing", f"config.json 缺必填项 {k}") for k in sorted(CONFIG_REQUIRED - raw.keys())]
    out += _unknown(raw, CONFIG_KEYS | RETIRED.keys(), "config.json ")
    out += [_item("info", "off", f"config.json 的 {k} 已不用（{why}），可以删掉") for k, why in RETIRED.items() if k in raw]
    out += [_item("warn", "path", f"config.json 的 {k} 指向的路径不存在") for k in CONFIG_PATHS if _missing_path(raw.get(k))]
    if isinstance(raw.get("db_path"), str) and not Path(raw["db_path"]).parent.exists():
        out.append(_item("warn", "path", "config.json 的 db_path 所在的文件夹不存在"))
    out += [_item("info", "off", f"没配 {k}：{why}") for k, why in CONFIG_OPTIONAL.items() if not raw.get(k)]
    return out


def check_quant(path: Path = quant.CONFIG) -> list[dict]:
    """和 quant.load 同一套规则：它会关掉量化的情况，这里都报「量化已关闭」；它跳过的账户，这里报「已跳过」。"""
    raw = _read(path)
    if raw is _MISSING:
        return [_item("info", "off", "没配 data/quant-live.json：量化页和首页小卡不显示")]
    if isinstance(raw, Exception):
        return [_item("error", "bad", f"data/quant-live.json 读不出来（{type(raw).__name__}），量化已关闭")]
    if not isinstance(raw, dict):
        return [_item("error", "bad", "data/quant-live.json 顶层不是对象，量化已关闭")]
    out = []
    if not raw.get("python"):
        out.append(_item("error", "missing", "quant-live.json 缺必填项 python，量化已关闭"))
    elif _missing_path(raw["python"]):
        out.append(_item("warn", "path", "quant-live.json 的 python 指向的路径不存在"))
    out += _unknown(raw, QUANT_TOP, "quant-live.json ")
    al = raw.get("alerts")
    if al is not None and not isinstance(al, dict):
        out.append(_item("warn", "bad", "quant-live.json 的 alerts 不是对象，已忽略，用默认阈值"))
    elif al:
        out += _unknown(al, set(quant.ALERT_RULES) | {"qualify"}, "quant-live.json 的 alerts ")
        q = al.get("qualify")
        if q is not None and not isinstance(q, dict):
            out.append(_item("warn", "bad", "quant-live.json 的 alerts.qualify 不是对象，已忽略，用默认值"))
        elif q:
            out += _unknown(q, set(quant.QUALIFY_RULES), "quant-live.json 的 alerts.qualify ")
    strategies = raw.get("strategies")
    if not isinstance(strategies, list) or not strategies:
        return out + [_item("error", "bad", "quant-live.json 的 strategies 不是非空列表，量化已关闭")]
    n_real = 0
    for i, s in enumerate(strategies, 1):
        if not isinstance(s, dict):
            out.append(_item("error", "bad", f"quant-live.json 第 {i} 个账户不是对象，已跳过"))
            continue
        real = s.get("kind") == "real"
        n_real += real
        who = f"第 {n_real} 个真钱账户" if real else f"第 {i} 个账户"  # 名字和 id 可能就是账户号，不往外说
        skip = [k for k in ("id", "name", "exe") if not s.get(k)]
        if skip:
            out.append(_item("error", "missing", f"quant-live.json {who}缺必填项 {'、'.join(skip)}，已跳过"))
            continue
        out += [_item("error", "missing", f"quant-live.json {who}缺必填项 {k}")
                for k in (["cum_from"] if real else ["start_balance", "start_time"]) if s.get(k) in (None, "")]
        out += _unknown(s, QUANT_STRATEGY, f"quant-live.json {who}")
        if _missing_path(s["exe"]):
            out.append(_item("warn", "path", f"quant-live.json {who}的 exe 指向的路径不存在"))
        if real and not s.get("capital"):
            out.append(_item("warn", "capital", f"{who}没填本金 capital，倍数曲线不会显示"))
    if not any(quant.usable(s) for s in strategies):
        out.append(_item("error", "bad", "quant-live.json 没有一个能用的账户，量化已关闭"))
    return out


def config_items() -> list[dict]:
    return check_config(CONFIG) + check_quant(quant.CONFIG)  # 调用时再取，测试能换路径


def log_startup() -> None:
    """服务启动时调一次：配置检查结果（包括没开的可选功能）追加进 data/autostart.log。检查本身出错也不能拦住启动。"""
    try:
        items = config_items()
    except Exception as e:  # noqa: BLE001
        items = [_item("error", "bad", f"配置检查本身出错：{type(e).__name__}")]
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n = sum(i["level"] != "info" for i in items)
    lines = [f"{stamp} 配置检查：" + (f"{n} 个问题" if n else "没问题")]
    lines += [f"{stamp}   [{i['level']}] {i['msg']}" for i in items]
    try:
        with open(STARTUP_LOG, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass


def _prepare() -> tuple[str, str, list[dict], Config | None]:
    """这次请求只读一遍配置：(状态, 说明, 检查结果, 给后面子检查用的 Config；读不出来是 None)。"""
    raw = _read(CONFIG)
    items = check_config(raw=raw) + check_quant(quant.CONFIG)
    try:
        cfg = from_raw(dict(raw)) if isinstance(raw, dict) else None
    except (KeyError, TypeError, ValueError):
        cfg = None
    return (*_summary(items), items, cfg)


def _summary(items: list[dict]) -> tuple[str, str]:
    n = {lv: sum(i["level"] == lv for i in items) for lv in ("error", "warn", "info")}
    if n["error"] or n["warn"]:
        return "warn", f"{n['error']} 个错误、{n['warn']} 个警告（见 config）"
    return "ok", f"没问题（{n['info']} 个可选功能没开）"


def _db(cfg: Config) -> tuple[str, str]:
    p = Path(cfg.db_path)
    if not p.exists():
        return "ok", "还没有数据库文件（第一次记健身时建）"
    db = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=CHECK_TIMEOUT)
    try:
        db.execute("select 1").fetchone()
    finally:
        db.close()
    return "ok", "数据库能查"


def _schedule(cfg: Config) -> tuple[str, str]:
    data, problem = schedule.schedule_data(cfg)
    if problem:
        return "warn", "日程文件读不出来"
    if data is None:
        return "warn", "找不到日程文件"
    return "ok", f"日程能读，{len(data['days'])} 天"


CHECKS = [("数据库", _db), ("日程", _schedule)]


async def _run(name: str, fn, *args) -> tuple[dict, object]:
    """跑一项子检查，超过 CHECK_TIMEOUT 算慢；出错和慢都只是 warn（degraded），不让脚本重启。"""
    t0, value = time.perf_counter(), None
    try:
        value = await asyncio.wait_for(asyncio.to_thread(fn, *args), CHECK_TIMEOUT)
        status, detail = value[:2]
    except TimeoutError:
        status, detail = "warn", f"慢：超过 {CHECK_TIMEOUT:g} 秒没做完"
    except Exception as e:  # noqa: BLE001 -- 只报类型，异常文字里可能有路径
        status, detail = "warn", f"出错：{type(e).__name__}"
    return {"name": name, "status": status, "detail": detail, "ms": round((time.perf_counter() - t0) * 1000)}, value


async def report() -> dict:
    """status：ok 全好 / degraded 能用但有问题。不应答才是卡死，那由自启脚本判断。"""
    conf, prepared = await _run("配置", _prepare)
    items, cfg = prepared[2:] if prepared else ([], None)
    if cfg is None:
        checks = [{"name": n, "status": "warn", "detail": "配置读不出来，没法查", "ms": 0} for n, _ in CHECKS]
    else:
        checks = [c for c, _ in await asyncio.gather(*(_run(n, f, cfg) for n, f in CHECKS))]
    checks.append(conf)
    return {"status": "ok" if all(c["status"] == "ok" for c in checks) else "degraded", "checks": checks, "config": items}
