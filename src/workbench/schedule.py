import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from workbench.config import Config
from workbench.schedule_edit import HM


Row = tuple[str, str, str, str]  # 开始, 结束, 文字, 类型

NOTHING_TODAY = "今天还没排，早上的定时任务跑完就有"


@dataclass
class Day:
    date: date
    head: str
    note: str
    rows: list[Row]
    source: Literal["schedule", "solver", "timetable"]


_cache: dict = {}


def schedule_data(cfg: Config) -> tuple[dict | None, str | None]:
    """(日程.json 的内容, 读不出来的原因)。文件不在 = (None, None)；按修改时间缓存，一周视图不用解析 7 遍。"""
    p = cfg.schedule_json
    try:
        st = p.stat()
    except OSError:
        return None, None
    key = (str(p), st.st_mtime_ns, st.st_size)
    if _cache.get("key") != key:
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            data["days"].get, datetime.fromisoformat(data["updated"])  # 结构不对也算坏
            problem = None
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            data, problem = None, f"日程.json 读不出来（{type(e).__name__}: {e}），打开这个文件看看"
        _cache.update(key=key, data=data, problem=problem)
    return _cache["data"], _cache["problem"]


def _from_schedule(cfg: Config, day: date) -> tuple[Day | None, datetime | None]:
    data, _ = schedule_data(cfg)
    entry = data["days"].get(day.isoformat()) if data else None
    if not isinstance(entry, dict):
        return None, None
    try:
        # 开始时间不是 HH:MM 的行跳过：字符串比较会排错（"9:00" > "10:30"）、null 会让今天页 500、提醒整天停掉
        rows = [(r[0], r[1], r[2], r[3]) for r in entry["rows"] if isinstance(r[0], str) and HM.fullmatch(r[0])]
    except (KeyError, TypeError, IndexError):
        return None, None
    return Day(day, entry.get("head", ""), entry.get("note", ""), rows, "schedule"), datetime.fromisoformat(data["updated"])


def _from_solver(cfg: Config, day: date) -> Day | None:
    try:
        data = json.loads((cfg.planner_out_dir / f"{day.isoformat()}.json").read_text(encoding="utf-8-sig"))
        rows = [(r[0], r[1], r[2] or "项目块", r[3]) for r in data["rows"]]
        return Day(day, "", "", rows, "solver")
    except Exception:
        return None


def load_day(cfg: Config, day: date) -> tuple[Day | None, datetime | None]:
    found, updated = _from_schedule(cfg, day)
    if found:
        return found, updated
    if schedule_data(cfg)[1]:  # 日程文件坏了：不拿排程器的旧输出顶上，让页面说出来
        return None, None
    return _from_solver(cfg, day) or _from_timetable(cfg, day), None


def _from_timetable(cfg: Config, day: date) -> Day | None:
    """还没排的日子，先把导出的学校课表摆上，往后几周也看得到哪天有课。"""
    from workbench import timetable
    rows = [(c["start"], c["end"], " · ".join(x for x in (c["title"], c["room"]) if x), "class") for c in timetable.on(cfg, day)]
    return Day(day, "还没排，先列出学校课表", "", rows, "timetable") if rows else None


def today_view(cfg: Config, now: datetime) -> dict:
    day, updated = load_day(cfg, now.date())
    rows = day.rows if day else []
    planned_on = None
    if updated and updated.date() != now.date():
        planned_on = f"{updated.month:02d}-{updated.day:02d}"
    t = now.strftime("%H:%M")
    later = [r for r in rows if r[0] > t]
    # 行可能重叠（通勤时听英语）：取开始时间在现在之后最早的一行，并列取先出现的
    nxt = min(later, key=lambda r: r[0]) if later else None
    return {
        "date": now.date().isoformat(),
        "source": day.source if day else None,
        "planned_on": planned_on,
        "rows": [list(r) for r in rows],
        "next": list(nxt) if nxt else None,
        "error": None if rows else (schedule_data(cfg)[1] or NOTHING_TODAY),
    }


def week_view(cfg: Config, start: date, n: int = 7) -> dict:
    days = []
    for i in range(n):
        d = start + timedelta(days=i)
        day, _ = load_day(cfg, d)
        days.append({
            "date": d.isoformat(),
            "head": day.head if day else "",
            "note": day.note if day else "",
            "rows": [list(r) for r in day.rows] if day else [],
            "source": day.source if day else None,
        })
    return {"start": start.isoformat(), "days": days}


def gym_days(cfg: Config, week_start: date) -> list[tuple[date, str]]:
    """这周哪几天健身，和那一格的文字（写着练什么部位）。
    只认「健身」开头的行：「晚饭（今天不健身）」「收拾去健身房」不算。"""
    out = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        day, _ = load_day(cfg, d)
        row = next((r for r in day.rows if r[2].startswith("健身")), None) if day else None
        if row:
            out.append((d, row[2]))
    return out
