"""计划跟着人走：用户说「晚了 / 超时了 / 今晚不做了」，把今天剩下的推后或一次改几件。
shift / classify 是纯函数；replan / undo 一次原子写 日程.json、只给清晨排程留一行话、能撤销一步。
行是 日程.json 里的 [开始, 结束, 文字, 类型]。"""
import json
from datetime import date
from pathlib import Path

from workbench.schedule_edit import Conflict, _norm, _note, _write_atomic, apply

# 日程.json 的类型分不出通勤、吃饭、自由时间，只能看标题；标题里写线路号之类的词，在 config 的 day_words 里写，接在这些默认词后面
WORDS = {
    "fixed": ["睡觉", "出门", "回家", "大巴", "公交"],
    "free": ["自由", "放松", "休息", "歇"],
    "meal": ["早饭", "午饭", "晚饭", "吃饭"],
}
MIN_FREE = 15  # 自由时间压缩到最短多少分钟


def _m(hm: str) -> int:
    return int(hm[:2]) * 60 + int(hm[3:])


def _hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def classify(row: list, words: dict | None = None) -> str:
    """fixed（课、通勤、睡觉，推后不动）/ free / meal / flex / proj / other（习惯、健身……）。"""
    w = {k: [*v, *((words or {}).get(k) or [])] for k, v in WORDS.items()}
    t = row[2]
    if row[3] == "class" or any(k in t for k in w["fixed"]):
        return "fixed"
    if any(k in t for k in w["free"]):
        return "free"
    if any(k in t for k in w["meal"]):
        return "meal"
    return {"flex": "flex", "proj": "proj"}.get(row[3], "other")


def shift(rows: list[list], start: str, title: str, minutes: int, words: dict | None = None):
    """把 start+title 那一行往后推 minutes 分钟，后面的跟着挤，挤到下一个固定事项为止。
    固定事项：课、通勤、睡觉，以及没写结束时间、跨午夜的行。挤的时候：自由时间先压（最短 15 分钟）；
    吃饭和认不出的生活行照实往后（不删）；项目和习惯越过固定事项就挪到它后面第一个够长、睡觉前的空档；
    可选的（flex）放不下就进「今天放不下」。返回（新的当天 rows，[(改前行, 改后行或 None)]，今天放不下的标题）。"""
    if not isinstance(minutes, int) or minutes <= 0:
        raise ValueError("推后的分钟数要是正整数")
    rows = sorted(rows, key=lambda r: r[0])
    i = next((k for k, r in enumerate(rows) if r[0] == start and _norm(r[2]) == _norm(title)), None)
    if i is None:
        raise Conflict("日程刚被改过，请刷新后再试")

    def barrier(r) -> bool:
        return classify(r, words) == "fixed" or not r[1] or r[1] <= r[0]

    j = next((k for k in range(i + 1, len(rows)) if barrier(rows[k])), len(rows))
    limit = _m(rows[j][0]) if j < len(rows) else 24 * 60
    sleep = max((_m(r[0]) for r in rows if "睡觉" in r[2]), default=24 * 60)  # 最后一行：「收拾、准备睡觉」在睡觉前面

    r = rows[i]
    if r[3] == "class":  # 11-26 硬规则，和 apply() 里的 fixed() 一样
        raise ValueError("课的时间是老师定的，不能挪也不能删")
    if r[1] and r[1] <= r[0]:
        raise ValueError("跨午夜的行不能推")
    s = _m(r[0]) + minutes
    e = s + (_m(r[1]) - _m(r[0]) if r[1] else 0)
    if e > 24 * 60 or (classify(r, words) != "fixed" and e > sleep):  # 推到睡觉以后：今天放不下
        return [x for x in rows if x is not r], [(r, None)], [r[2]]
    new = {i: [_hm(s), _hm(e) if r[1] else "", r[2], r[3]]}  # 下标 -> 改后行（None = 移出今天）
    end = e if r[1] else s
    relocate = []
    for k in range(i + 1, j):
        r = rows[k]
        if _m(r[0]) >= end:
            break
        kind, dur = classify(r, words), _m(r[1]) - _m(r[0])
        if kind == "free" and _m(r[1]) - end >= MIN_FREE:
            new[k] = [_hm(end), r[1], r[2], r[3]]
            break
        if kind == "free":
            dur = min(dur, MIN_FREE)
        s, e = end, end + dur
        keep = kind == "meal" or (kind == "other" and r[3] == "life")  # 吃饭、洗澡这类：照实往后，不删
        if e <= limit or (keep and e <= 24 * 60):
            new[k] = [_hm(s), _hm(e), r[2], r[3]]
            end = e
        elif kind in ("proj", "other"):
            relocate.append(k)
        else:
            new[k] = None

    pending = set(relocate)  # 还没找到位置的，不算占着时间

    def now_rows():
        return [new.get(k, x) for k, x in enumerate(rows) if k not in pending and new.get(k, x) is not None]

    def busy(m0: int, m1: int) -> bool:
        return any(c[1] and c[1] > c[0] and _m(c[0]) < m1 and m0 < _m(c[1]) for c in now_rows())

    for k in relocate:
        dur = _m(rows[k][1]) - _m(rows[k][0])
        starts = sorted({limit} | {_m(c[1]) for c in now_rows() if c[1] and c[1] > c[0]})
        slot = next((t for t in starts if t >= limit and t + dur <= sleep and not busy(t, t + dur)), None)
        new[k] = None if slot is None else [_hm(slot), _hm(slot + dur), rows[k][2], rows[k][3]]
        pending.discard(k)
    out = sorted((new.get(k, x) for k, x in enumerate(rows) if new.get(k, x) is not None), key=lambda x: x[0])
    pairs = [(rows[k], new[k]) for k in sorted(new) if new[k] != rows[k]]
    over = [rows[k][2] for k in sorted(new) if new[k] is None]
    return out, pairs, over


def _load(p: Path):
    raw = p.read_bytes()
    return raw, json.loads(raw.decode("utf-8-sig"))


def _save(p: Path, raw: bytes, data: dict, line: str, today: date) -> None:
    if p.read_bytes() != raw:  # 读完以后文件又被改了（比如清晨的导出）：一行都不写
        raise Conflict("日程刚被改过，请刷新后再试")
    _write_atomic(p, json.dumps(data, ensure_ascii=False, indent=1), raw.startswith(b"\xef\xbb\xbf"))
    try:
        _note(p, line, today)
    except (OSError, ValueError):  # ValueError：备注文件不是 UTF-8。备注只是给清晨排程的提示；写不进去不能让已经改好的日程「看起来没改」、也撤不回
        pass


def _say(old, new) -> str:
    """一件改动的短说明，记进 change，每周建议靠它看出用户的判断。"""
    if old and new:
        if old[0] != new[0]:
            return f"「{old[2]}」{old[0]}→{new[0]}"
        return f"{old[0]}「{old[2]}」改成「{new[2]}」"
    return f"删掉「{old[2]}」" if old else f"加了 {new[0]}「{new[2]}」"


def replan(schedule_json: Path, *, day: str, push: dict | None = None, ops: list[dict] | None = None,
           reason: str | None = None, undo_path: Path, today: date | None = None, words: dict | None = None) -> dict:
    """push = {"start", "title", "minutes"}：从那一行起推后；ops = schedule_edit.apply 认的 op 列表（只能动 day 这天）。
    二者给且只给一个。返回 {"rows", "pairs": [(改前, 改后)], "overflow": [今天放不下的], "note"}。"""
    if (push is None) == (ops is None):
        raise ValueError("推后和改几件给且只给一个")
    today = today or date.today()
    p = Path(schedule_json)
    raw, data = _load(p)
    days = data["days"]
    if day not in days:
        raise ValueError(f"日程里没有 {day} 这一天")
    before = [list(r) for r in days[day]["rows"]]
    over = []
    if push is not None:
        rows, pairs, over = shift(before, push["start"], push["title"], int(push["minutes"]), words)
        days[day]["rows"] = rows
        what = f"从「{_norm(push['title'])}」起推后 {int(push['minutes'])} 分钟"
    else:
        pairs = []
        for op in ops:
            if op.get("to_day") not in (None, day):
                raise ValueError("重排只改今天；挪到别的日子用 edit_schedule")
            line, _, old, new = apply(days, {**op, "day": day})
            if line:
                pairs.append((old, new))
        what = f"改了 {len(pairs)} 件：" + "；".join(_say(o, n) for o, n in pairs)
    if over:
        what += "，今天放不下：" + "、".join(over)
    note = f"今天按变化重排：{what}" + (f"；原因：{_norm(reason)}" if reason and reason.strip() else "") + "。"
    _save(p, raw, data, note, today)
    try:  # 日程已经改了：撤销记录写不进去也不能报失败；旧的 undo.json 对不上今天的行，undo 自己会报 Conflict
        _write_atomic(Path(undo_path), json.dumps({"day": day, "before": before, "after": days[day]["rows"], "pairs": pairs},
                                                  ensure_ascii=False), False)
    except OSError:
        pass
    return {"rows": days[day]["rows"], "pairs": pairs, "overflow": over, "note": note}


def undo(schedule_json: Path, undo_path: Path, today: date | None = None) -> dict:
    """撤销最近一次 replan：今天的行还和那次改完时一样才恢复，否则抛 Conflict（不覆盖新的改动）。"""
    u = Path(undo_path)
    if not u.exists():
        raise Conflict("没有可以撤销的重排")
    last = json.loads(u.read_text(encoding="utf-8"))
    p = Path(schedule_json)
    raw, data = _load(p)
    day = last["day"]
    if day != (today or date.today()).isoformat():
        raise Conflict("只能撤销今天的重排")
    if data["days"].get(day, {}).get("rows") != last["after"]:
        raise Conflict("今天又被改过，没法撤销了")
    data["days"][day]["rows"] = last["before"]
    note = "撤销了刚才的重排。"
    _save(p, raw, data, note, today or date.today())
    u.unlink()
    return {"day": day, "rows": last["before"], "pairs": [(b, a) for a, b in last["pairs"]], "note": note}
