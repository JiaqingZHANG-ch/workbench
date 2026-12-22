"""在工作台里改日程：挪时间、改文字、加一件、删一件。
立刻改 日程.json（页面马上看到），同时在同目录的「给日程助手的话.md」末尾记一行，
第二天清晨的排程照着改两周日程表.html，再导出时就不会把用户的改动冲掉。"""
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

NOTES = "给日程助手的话.md"
KINDS = {"class", "must", "proj", "flex", "life"}
HM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
WD = "一二三四五六日"


class Conflict(Exception):
    pass


def _norm(s: str) -> str:
    return " ".join((s or "").split())


def _hm(s: str, empty_ok: bool = False) -> str:
    if empty_ok and not s:
        return ""
    if not isinstance(s, str) or not HM.fullmatch(s):
        raise ValueError(f"时间要写成 HH:MM：{s!r}")
    return s


def _label(day: str) -> str:
    d = date.fromisoformat(day)
    return f"周{WD[d.weekday()]} {d.month}-{d.day}"


def _write_atomic(p: Path, text: str, bom: bool) -> None:
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())  # 先落盘再换名：不然拔盘断电时可能换上一个空文件
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _note(schedule_json: Path, line: str, today: date) -> None:
    p = schedule_json.parent / NOTES
    raw = p.read_bytes() if p.exists() else b""
    nl = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8-sig")
    if text and not text.endswith(("\n", "\r")):
        text += nl
    text += f"- {today.month}-{today.day}（工作台改动）：{line}{nl}"
    _write_atomic(p, text, raw.startswith(b"\xef\xbb\xbf"))


def apply(days: dict, op: dict) -> tuple[str, str, list | None, list | None]:
    """在内存里改 days（日程.json 的 "days"），不碰文件。
    返回（留给排程的那句话，改完落在哪天，改前那一行，改后那一行）；add 没有改前，delete 没有改后，没变化时那句话是空的。"""
    kind = op.get("op")
    day = op.get("day")
    if day not in days:
        raise ValueError(f"日程里没有 {day} 这一天")

    def find(d: str) -> int:
        rows = days[d]["rows"]
        for i, r in enumerate(rows):
            if r[0] == op.get("start") and _norm(r[2]) == _norm(op.get("title")):
                return i
        raise Conflict("日程刚被改过，请刷新后再试")

    def fixed(r: list) -> None:  # 用户 11-26 硬规则：课的时间跟老师的课表一模一样，不能挪、不能删
        if r[3] == "class":
            raise ValueError("课的时间是老师定的，不能挪也不能删")

    if kind == "add":
        title = _norm(op.get("title"))
        if not title:
            raise ValueError("要写做什么")
        k = op.get("kind") or "flex"
        if k not in KINDS:
            raise ValueError("类型不对")
        s, e = _hm(op.get("start")), _hm(op.get("end"))
        if e <= s:
            raise ValueError("结束要晚于开始")
        new = [s, e, title, k]
        days[day]["rows"].append(new)
        line = f"在{_label(day)} {s}–{e} 加了「{title}」。"
        out_day, old = day, None
    elif kind == "delete":
        fixed(days[day]["rows"][find(day)])
        old = days[day]["rows"].pop(find(day))
        line = f"删掉了{_label(day)} {old[0]} 的「{old[2]}」。"
        out_day, new = day, None
    elif kind == "move":
        i = find(day)
        r = days[day]["rows"][i]
        fixed(r)
        to = op.get("to_day") or day
        if to not in days:
            raise ValueError(f"日程里没有 {to} 这一天")
        s, e = _hm(op.get("to_start")), _hm(op.get("to_end"), empty_ok=not r[1])
        if e and e <= s:
            raise ValueError("结束要晚于开始")
        old, new = days[day]["rows"].pop(i), [s, e, r[2], r[3]]
        days[to]["rows"].append(new)
        line = f"把{_label(day)} {r[0]}–{r[1] or '?'}「{r[2]}」挪到{_label(to)} {s}–{e or '?'}，按这个时间排。"
        out_day = to
    elif kind == "update":
        i = find(day)
        r = days[day]["rows"][i]
        title = _norm(op.get("new_title") or r[2])
        k = op.get("kind") or r[3]
        if k not in KINDS:
            raise ValueError("类型不对")
        if k != r[3]:
            fixed(r)
        if title == _norm(r[2]) and k == r[3]:
            return "", day, r, r
        old, new = r, [r[0], r[1], title, k]
        days[day]["rows"][i] = new
        line = f"{_label(day)} {r[0]} 的「{r[2]}」改成「{title}」。"
        out_day = day
    else:
        raise ValueError("op 只能是 move / update / add / delete")

    for d in {day, out_day}:
        days[d]["rows"].sort(key=lambda x: x[0])
    return line, out_day, old, new


def edit(schedule_json: Path, op: dict, today: date | None = None) -> dict:
    """op = {"op": "move"|"update"|"add"|"delete", "day", ...}。
    move/update/delete 用 day + start + title 找到原来那一行（标题比较时压掉多余空白），找不到抛 Conflict。
    返回改完后的那一天 {"rows", "note", "old", "new"}（没变化时只有 rows）。"""
    today = today or date.today()
    p = Path(schedule_json)
    raw = p.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    days = data["days"]
    line, out_day, old, new = apply(days, op)
    if not line:
        return {"rows": days[out_day]["rows"]}
    if p.read_bytes() != raw:  # 读完以后文件又被改了（比如清晨的导出）：不硬写
        raise Conflict("日程刚被改过，请刷新后再试")
    _write_atomic(p, json.dumps(data, ensure_ascii=False, indent=1), raw.startswith(b"\xef\xbb\xbf"))
    try:
        _note(p, line, today)
    except (OSError, ValueError):  # 日程已经写好了：备注写不进去不能报「写不了」，不然用户再点一次就多一行
        pass
    return {"rows": days[out_day]["rows"], "note": line, "old": old, "new": new}
