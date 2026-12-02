"""到点提醒（用户 11-24 定：不用 Google 日历，改由工作台经 Bark 推到 iPhone）。
工作台在跑时每 30 秒看一眼今天的日程：快到点的推一条。提前几分钟照原来日历的规矩（gcal._look）：
课 15、通勤 10、项目和习惯 5，吃饭、自由时间、起床睡觉不提醒。已经开始的不补发。
设备密钥只从环境变量 BARK_KEY 读；没设就什么都不做。"""
import asyncio
import json
import logging
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from workbench.config import env
from workbench.gcal import SKIP, _look
from workbench.schedule import _from_schedule
from workbench.schedule_edit import _write_atomic

BARK = "https://api.day.app/push"
log = logging.getLogger(__name__)
_warned: set[str] = set()  # 同一个原因只记一次，不每 30 秒刷一遍


def due(rows, now: datetime, sent: set[str], words: dict | None = None) -> list[tuple[str, str, str]]:
    """[(去重用的 key, 标题, 正文)]：now 落在「开始前 N 分钟」到「开始」之间、还没发过的。"""
    out = []
    for r in rows:
        start, end, title = r[0], r[1], r[2]
        if not start or any(k in title for k in SKIP):
            continue
        h, m = map(int, start.split(":"))
        t0 = now.replace(hour=h, minute=m, second=0, microsecond=0)
        for lead in _look(list(r), words)[1]:
            key = f"{now:%Y-%m-%d} {start} {title} -{lead}"
            if key not in sent and t0 - timedelta(minutes=lead) <= now < t0:
                out.append((key, title, f"{lead} 分钟后 · {start}" + (f"–{end}" if end else "")))
    return out


def send(key: str, title: str, body: str) -> None:
    req = urllib.request.Request(BARK, method="POST", headers={"Content-Type": "application/json; charset=utf-8"},
                                 data=json.dumps({"device_key": key, "title": title, "body": body,
                                                  "group": "工作台"}, ensure_ascii=False).encode("utf-8"))
    urllib.request.urlopen(req, timeout=10).close()  # nosec B310 -- 地址是写死的 https 常量


def device(raw: str | None) -> str | None:
    """BARK_KEY 里贴的是整段网址（https://api.day.app/<密钥>/…）也认：取 day.app/ 后面那一段。"""
    if raw and "day.app/" in raw:
        return raw.split("day.app/", 1)[1].split("/", 1)[0] or None
    return raw


def _sent_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("remind_sent.json")


def tick(cfg, now: datetime, key: str | None) -> int:
    """发这一刻该发的，返回发了几条。发过的记进 data/remind_sent.json（只留当天），工作台重启也不重发。"""
    if not key:
        return 0
    d, _ = _from_schedule(cfg, now.date())
    if d is None:
        return 0
    p, today = _sent_path(cfg), now.date().isoformat()
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        sent = set(old["sent"]) if old.get("day") == today else set()
    except (OSError, ValueError, KeyError, TypeError):
        sent = set()
    n = 0
    for k, title, body in due(d.rows, now, sent, getattr(cfg, "day_words", None)):
        try:
            send(key, title, body)
        except OSError as e:  # 网络不通或密钥不对：这一条下一轮再试，开始以后就不补了
            if str(e) not in _warned:
                _warned.add(str(e))
                log.warning("Bark 提醒没发出去：%s", e)
            continue
        sent.add(k)
        n += 1
    if n:
        try:  # 推送已经发了，写不进也不能抛（12-01 审计：以前 U 盘卡一下就每 30 秒重推）
            p.parent.mkdir(parents=True, exist_ok=True)
            _write_atomic(p, json.dumps({"day": today, "sent": sorted(sent)}, ensure_ascii=False), False)
        except OSError as e:
            log.warning("提醒记录写不进：%s", e)
    return n


async def loop(load_config) -> None:
    while True:
        try:
            await asyncio.to_thread(tick, load_config(), datetime.now(), device(env("BARK_KEY")))
        except Exception as e:  # 提醒出错不能拖垮工作台，但要留一行日志
            if repr(e) not in _warned:
                _warned.add(repr(e))
                log.exception("Bark 提醒出错")
        await asyncio.sleep(30)
