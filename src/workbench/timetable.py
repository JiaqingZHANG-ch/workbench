"""学校课表的本地副本：学校日历（webmail「Emploi du temps」）导出一次 .ics，存成 data/school-timetable.json，
周计划和清晨排程都读这份，不再每天上 webmail 同步（学校登录只管 10 小时，06:15 时总是过期）。学校改课了就重新导出一次。

  python -m workbench.timetable import <课表.ics>   导入（整份替换，只留今天往后的）
  python -m workbench.timetable weeks               按周列出往后的课
  python -m workbench.timetable fixed YYYY-MM-DD    这天的课，照求解器 data/in 的 fixed 格式打印

重新导出：登录 webmail 后在同一个浏览器打开
  https://webmail.unicaen.fr/home/~/Emploi%20du%20temps.ics?start=2026/11/29&end=2027/08/31（日期换成今天和学年末）
存下 .ics 再 import。学校这份日历只排到几周以后（11-29 导出时到 12-18），后面的课出来了要再导一次。"""
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

FILE = "school-timetable.json"  # 放在 db_path 同一个 data/ 里（不进 git）
EXAM = re.compile(r"\b(CC\d*|examen|partiel|contr[ôo]le|soutenance)\b", re.I)


def _unescape(s: str) -> str:
    s = s.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
    return " ".join(re.sub(r"\s*\([A-Z0-9]{6,}\)\s*$", "", s).split())  # 去掉 ADE 结尾的课程代码「(SMIIA3F1)」


def _when(prop: str, value: str, tz: ZoneInfo) -> datetime | None:
    """DTSTART;TZID=Europe/Paris:20261201T080000 / DTSTART:20261201T070000Z → 本地时间；全天事件（只有日期）返回 None。"""
    if "T" not in value:
        return None
    if value.endswith("Z"):
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
    m = re.search(r"TZID=([^;:]+)", prop)
    return datetime.strptime(value[:15], "%Y%m%dT%H%M%S").replace(tzinfo=ZoneInfo(m.group(1).strip('"')) if m else tz).astimezone(tz)


def parse_ics(text: str, tz: str = "Europe/Paris") -> list[dict]:
    """.ics → [{date, start, end, title, room}]，按时间排序。重复规则（RRULE）不展开：学校导出的是一节一条，碰到就报错，别悄悄漏课。"""
    zone = ZoneInfo(tz)
    lines = re.sub(r"\r?\n[ \t]", "", text).splitlines()  # 续行：下一行以空格开头的接回上一行
    out, ev = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            ev = {}
        elif line == "END:VEVENT" and ev is not None:
            if "RRULE" in ev:
                raise ValueError(f"课表里有重复规则（{ev.get('SUMMARY', '')}），这个导入还不会展开")
            s, e = ev.get("DTSTART"), ev.get("DTEND")
            if ev.get("STATUS", "").upper() != "CANCELLED" and s and e and s[1] and e[1]:
                out.append({"date": s[1].date().isoformat(), "start": s[1].strftime("%H:%M"), "end": e[1].strftime("%H:%M"),
                            "title": _unescape(ev.get("SUMMARY", "")), "room": _unescape(ev.get("LOCATION", ""))})
            ev = None
        elif ev is not None and ":" in line:
            prop, value = line.split(":", 1)
            name = prop.split(";", 1)[0].upper()
            ev[name] = (prop, _when(prop, value, zone)) if name in ("DTSTART", "DTEND") else value
    return sorted(out, key=lambda c: (c["date"], c["start"]))


def path(cfg) -> Path:
    return Path(cfg.db_path).parent / FILE


def save(cfg, ics_text: str, today: date | None = None) -> dict:
    """整份替换成这次导出的（学校删掉的课也跟着没了），只留今天往后的。写临时文件再换，写到一半不会留下半份。"""
    today = today or date.today()
    classes = [c for c in parse_ics(ics_text, getattr(cfg, "timezone", "Europe/Paris")) if c["date"] >= today.isoformat()]
    if not classes:
        raise ValueError("导出的课表里没有今天往后的课，没覆盖旧的：看看导出的是不是 Emploi du temps、时间范围够不够")
    data = {"exported": datetime.now().isoformat(timespec="minutes"), "classes": classes}
    p = path(cfg)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return data


def load(cfg) -> dict | None:
    try:
        return json.loads(path(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def on(cfg, day: date) -> list[dict]:
    data = load(cfg)
    return [c for c in data["classes"] if c["date"] == day.isoformat()] if data else []


def fixed(cfg, day: date) -> list[dict]:
    """这天的课，直接能放进求解器 data/in/YYYY-MM-DD.json 的 fixed。"""
    return [{"id": f"class-{c['start'].replace(':', '')}", "title": " · ".join(x for x in (c["title"], c["room"]) if x),
             # 没写教室的在校外（比如 Baclesse 中心的 TP），不能按去 Campus 2 的班次排
             "start": c["start"], "end": c["end"], "where": "campus" if c["room"] else "other", "kind": "exam" if EXAM.search(c["title"]) else "class"}
            for c in on(cfg, day)]


def weeks(cfg) -> dict[str, list[dict]]:
    """{这周一的日期: [课…]}，按周分好。"""
    out: dict[str, list[dict]] = {}
    for c in (load(cfg) or {}).get("classes", []):
        d = date.fromisoformat(c["date"])
        out.setdefault((d - timedelta(days=d.weekday())).isoformat(), []).append(c)
    return out


def main(argv: list[str]) -> int:
    from workbench.config import load_config
    cfg = load_config()
    if argv[:1] == ["import"] and len(argv) == 2:
        data = save(cfg, Path(argv[1]).read_text(encoding="utf-8-sig"))
        print(f"导入 {len(data['classes'])} 节课（{data['classes'][0]['date']} 到 {data['classes'][-1]['date']}），存在 {path(cfg)}")
    elif argv == ["weeks"]:
        data = load(cfg)
        if not data:
            print("还没导出过课表")
            return 1
        print(f"课表导出于 {data['exported']}")
        for monday, cs in weeks(cfg).items():
            print(f"\n{monday} 那周（{len(cs)} 节）")
            for c in cs:
                print(f"  {c['date'][5:]} {c['start']}–{c['end']} {c['title']} {c['room']}")
    elif argv[:1] == ["fixed"] and len(argv) == 2:
        if not load(cfg):
            print("还没导出过课表", file=sys.stderr)
            return 1
        print(json.dumps(fixed(cfg, date.fromisoformat(argv[1])), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
