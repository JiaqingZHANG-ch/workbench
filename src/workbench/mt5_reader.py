"""MT5 只读读取脚本：量化页的后台用 mt5-strategy-reverser 的 .venv python 在子进程里跑它（那里才装了 MetaTrader5）。

  python mt5_reader.py < 一个实例的 JSON 说明 > 一份 JSON 结果

硬规则（量化页全部只读，其中有真钱账户）：
- 终端没在跑就直接返回「离线」，根本不调用 initialize：initialize(path) 会把关着的终端拉起来。
- 只放行下面 ALLOWED 里的读取函数，下单、平仓、login、改设置一律走不到（RO 代理会直接抛错）。
- 不传账号密码，只附着到已经登录好的终端；不输出账号。
只用标准库；MetaTrader5 在 main() 里才 import，所以主环境也能 import 本文件跑测试。
"""
import ctypes
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

ALLOWED = {"initialize", "shutdown", "last_error", "account_info", "terminal_info", "positions_get", "history_deals_get"}


class RO:
    """MetaTrader5 模块的只读代理：名单外的函数（order_send、login……）一律拒绝。"""

    def __init__(self, mt5):
        self._m = mt5

    def __getattr__(self, name):
        if name in ALLOWED:
            return getattr(self._m, name)
        raise PermissionError(f"量化页只读，不允许调用 mt5.{name}")


def running_exes() -> set[str]:
    """本机所有在跑的 terminal64.exe 的完整路径（小写、反斜杠）。不起 PowerShell，几毫秒。"""
    if os.name != "nt":
        return set()
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    pids = (ctypes.c_ulong * 4096)()
    got = ctypes.c_ulong()
    if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(got)):
        return set()
    out = set()
    for pid in pids[: got.value // ctypes.sizeof(ctypes.c_ulong)]:
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) and buf.value.lower().endswith("terminal64.exe"):
                out.add(norm(buf.value))
        finally:
            k32.CloseHandle(h)
    return out


def norm(p: str) -> str:
    return os.path.normpath(p).lower()


def ea_log_age(inst_dir: str, ea: str, now: datetime) -> float | None:
    """EA 最近一次往终端日志写东西离现在多少秒（本机时间）；找不到返回 None。日志是 UTF-16、制表符分隔、行里只有时分秒。"""
    d = os.path.join(inst_dir, "MQL5", "Logs")
    try:
        logs = sorted(f for f in os.listdir(d) if re.fullmatch(r"\d{8}\.log", f))
    except OSError:
        return None
    for f in reversed(logs[-2:]):  # 今天没有就看前一天
        try:
            with open(os.path.join(d, f), "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 262144) // 2 * 2)  # UTF-16 按两字节对齐
                raw = fh.read()
        except OSError:
            continue
        text = raw.decode("utf-16-le", "ignore") if b"\x00" in raw[:64] else raw.decode("utf-8", "ignore")
        last = None
        for ln in text.splitlines():
            if f"\t{ea} (" in ln:
                m = re.search(r"\t(\d\d):(\d\d):(\d\d)", ln)
                if m:
                    last = (f[:8], *map(int, m.groups()))
        if last:
            day = datetime.strptime(last[0], "%Y%m%d")
            t = day.replace(hour=last[1], minute=last[2], second=last[3])
            return max(0.0, (now - t).total_seconds())
    return None


def read_instance(spec: dict, mt5, running: set[str], now: datetime | None = None) -> dict:
    """spec: exe（terminal64.exe 完整路径）、from_ts（成交历史起点，秒）、可选 login（只用来核对，不输出）、ea、inst_dir。"""
    now = now or datetime.now()
    out: dict = {"terminal_running": norm(spec["exe"]) in running}
    if not out["terminal_running"]:
        return out  # 终端没开：不 initialize、不连，页面显示「离线」
    ro = RO(mt5)
    if not ro.initialize(path=spec["exe"], portable=True, timeout=20000):
        out["error"] = f"连不上终端：{ro.last_error()}"
        return out
    try:
        a, ti = ro.account_info(), ro.terminal_info()
        if a is None or ti is None:
            out["error"] = f"读不到账户：{ro.last_error()}"
            return out
        if spec.get("login") and a.login != spec["login"]:
            out["error"] = "终端登录的不是登记的那个账户，没读"
            return out
        out.update(connected=bool(ti.connected), algo_allowed=bool(ti.trade_allowed), balance=a.balance, equity=a.equity,
                   margin=a.margin, profit=a.profit, real=a.trade_mode == 2, currency=a.currency)
        out["positions"] = [dict(magic=p.magic, symbol=p.symbol, type=p.type, volume=p.volume, profit=p.profit, swap=p.swap,
                                 time=p.time) for p in ro.positions_get() or []]
        t0 = datetime.fromtimestamp(spec["from_ts"], timezone.utc).replace(tzinfo=None)
        hist = ro.history_deals_get(t0, datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)) or []
        # 成交行压成数组省体积：时间、类型、进出、magic、原因、盈亏、佣金、隔夜费、手续费、手数
        out["deals"] = [[d.time, d.type, d.entry, d.magic, d.reason, d.profit, d.commission, d.swap, d.fee, d.volume] for d in hist]
        if spec.get("ea") and spec.get("inst_dir"):
            out["ea_log_age_s"] = ea_log_age(spec["inst_dir"], spec["ea"], now)
        out["read_at"] = time.time()
    finally:
        ro.shutdown()
    return out


def main() -> int:
    spec = json.load(sys.stdin)
    import MetaTrader5 as mt5  # noqa: PLC0415 -- 只有 mt5-strategy-reverser 的 .venv 装了
    json.dump(read_instance(spec, mt5, running_exes()), sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
