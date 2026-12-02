"""法语纠错复习（用户 11-24 定）：每句错在第 1、3、7 天各复习一轮，没点「复习过了」就留到第二天（11-25）。
纠错本是 Claude Code 的钩子追加的 Markdown（07-个人档案/法语/法语纠错本.md）；复习过的记在 data/french.db。
11-26 起：行尾 #règle/<slug> 标规则，按规则计数、算每日错误率（每 100 词几个错，字数来自钩子写的 data/french-words.jsonl）。
11-29 起：整段话和中文说法一样按第 1、3、7 天复习；点「复习了」同时在笔记里那一段的「### HH:MM」后面加「✓ 月-日」，笔记和工作台对得上。
以前的单句不再在工作台复习，整理在 07-个人档案/法语/法语旧单句.md。"""
import json
import os
import re
import tempfile
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

NOTE = Path("07-个人档案/法语/法语纠错本.md")
RULES = Path("07-个人档案/法语/法语规则表.md")
EXPR_NOTE = Path("07-个人档案/法语/法语表达本.md")
AGO = (1, 3, 7)
PRON = "prononciation"  # 转写听错的词：单独数，不算进错误率
_DAY = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$")
# 「- **错句**（附注） → **改法** / **另一种**：原因」：→ 左边是错句，右边第一个「：」前是改法，后面是原因
_ITEM = re.compile(r"^- (\*\*.+?) → (\*\*.+?\*\*)(?:：\s*(.*))?$")
_TAG = re.compile(r"\s*#règle/([a-zà-ÿ0-9-]+)\s*$")
_RULE = re.compile(r"^- #règle/([a-zà-ÿ0-9-]+)：(.*)$")


def _read(cfg) -> dict[str, list[dict]]:
    """{日期: [{faux, correct, why, regle, msg}]}；msg = 在「### HH:MM」（一段话）下面。"""
    if not cfg.vault_dir:
        return {}
    try:
        text = (Path(cfg.vault_dir) / NOTE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    days, cur, msg = {}, None, False
    for line in text.splitlines():
        if m := _DAY.match(line):
            cur, msg = days.setdefault(m[1], []), False
        elif line.startswith("### "):
            msg = True
        elif cur is not None:
            tag = _TAG.search(line)  # 标签在行尾：先拿掉再按老格式解析
            if m := _ITEM.match(_TAG.sub("", line).strip()):
                cur.append({"faux": m[1].replace("**", "").strip(), "correct": m[2].replace("**", "").strip(),
                            "why": (m[3] or "").strip(), "regle": tag[1] if tag else None, "msg": msg})
    return {d: xs for d, xs in days.items() if xs}


def rule_names(cfg) -> dict[str, dict]:
    """规则表：{slug: {fr, zh, en}}。"""
    try:
        text = (Path(cfg.vault_dir) / RULES).read_text(encoding="utf-8", errors="replace") if cfg.vault_dir else ""
    except OSError:
        text = ""
    out = {}
    for line in text.splitlines():
        if m := _RULE.match(line.strip()):
            fr, zh, en = ([p.strip() for p in m[2].split("｜")] + ["", "", ""])[:3]
            out[m[1]] = {"fr": fr or m[1], "zh": zh or fr or m[1], "en": en or fr or m[1]}
    return out


def _jsonl(path: Path) -> list[dict]:
    """一行一个 JSON；坏行（写到一半）跳过。"""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _words(cfg) -> dict[str, int]:
    n = {}
    for r in _jsonl(Path(cfg.db_path).with_name("french-words.jsonl")):
        if isinstance(r, dict) and isinstance(r.get("date"), str) and isinstance(r.get("words"), int):
            n[r["date"]] = n.get(r["date"], 0) + r["words"]
    return n


def _rate(f: int, w: int | None) -> float | None:
    return round(f * 100 / w, 1) if w else None


def daily(cfg, today: date, days: int = 30) -> list[dict]:
    """最近 days 天，旧到新：当天错数（不算发音）、词数、每 100 词几个错。没字数的日子 mots/taux 是 None。"""
    notes, words = _read(cfg), _words(cfg)
    out = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        f = sum(1 for x in notes.get(d, []) if x["regle"] != PRON)
        w = words.get(d)
        out.append({"date": d, "fautes": f, "mots": w, "taux": _rate(f, w) if w is not None else None})
    return out


def _span_rate(rows: list[dict]) -> float | None:
    rows = [r for r in rows if r["mots"]]
    return _rate(sum(r["fautes"] for r in rows), sum(r["mots"] for r in rows)) if rows else None


def stats(cfg, today: date) -> dict:
    """每条规则：名字、总次数、最近 4 周每周次数（旧到新）、最近一次、最近 3 条例句；外加最近 7 天和前 7 天的错误率。"""
    notes, names = _read(cfg), rule_names(cfg)
    by = {}
    for d in sorted(notes):
        for x in notes[d]:
            if x["regle"]:
                by.setdefault(x["regle"], []).append((d, x))
    rules = []
    for slug, xs in by.items():
        if slug == PRON:
            continue
        weeks, n14, n28 = [0, 0, 0, 0], 0, 0
        for d, _ in xs:
            ago = (today - date.fromisoformat(d)).days
            if 0 <= ago < 28:
                weeks[3 - ago // 7] += 1
                n14, n28 = n14 + (ago < 14), n28 + (ago >= 14)
        name = names.get(slug, {"fr": slug, "zh": slug, "en": slug})
        rules.append({"regle": slug, **name, "total": len(xs), "weeks": weeks, "last": xs[-1][0], "_n14": n14, "_n28": n28,
                      "examples": [{k: x[k] for k in ("faux", "correct", "why")} for _, x in xs[::-1][:3]]})
    rules.sort(key=lambda r: -r["total"])
    _sched(cfg, rules, today)
    rows = daily(cfg, today, 14)
    return {"rules": rules, "rate7": _span_rate(rows[7:]), "rate7_prev": _span_rate(rows[:7]),
            "prononciation": len(by.get(PRON, []))}


def _db(cfg) -> sqlite3.Connection:
    db = sqlite3.connect(Path(cfg.db_path).with_name("french.db"), timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS seen(day TEXT, faux TEXT, at TEXT NOT NULL, PRIMARY KEY(day, faux))")
    # 按规则复习：level 是 LEVELS 的下标，last_review 是最近一次复习的日期
    db.execute("CREATE TABLE IF NOT EXISTS rules(regle TEXT PRIMARY KEY, level INTEGER NOT NULL, last_review TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS msg_seen(id TEXT PRIMARY KEY, at TEXT NOT NULL)")
    return db


def _msgs(cfg) -> list[dict]:
    return [r for r in _jsonl(Path(cfg.db_path).with_name("french-messages.jsonl"))
            if isinstance(r, dict) and r.get("id") and isinstance(r.get("date"), str)]


def _exprs(cfg) -> list[dict]:
    return [r for r in _jsonl(Path(cfg.db_path).with_name("french-expressions.jsonl"))
            if isinstance(r, dict) and r.get("id") and r.get("zh") and r.get("fr") and isinstance(r.get("date"), str)]


def _deck(cfg, rows: list[dict], today: date) -> tuple[list[dict], bool]:
    """第 1、3、7 天各一轮，那轮没点「复习了」就一直留着（新的在前）；都没到期但今天说过，就先给今天还没看的。"""
    with closing(_db(cfg)) as db:
        last = dict(db.execute("SELECT id, at FROM msg_seen"))
    t, out = today.isoformat(), []
    for r in rows:
        rounds = [x for n in AGO if (x := (date.fromisoformat(r["date"]) + timedelta(days=n)).isoformat()) <= t]
        if rounds and last.get(r["id"], "") < rounds[-1]:
            out.append(r)
    fallback = not out
    if fallback:
        out = [r for r in rows if r["date"] == t and r["id"] not in last]
    out.sort(key=lambda r: (r["date"], r.get("time", "")), reverse=True)
    return [{**r, "ago": (today - date.fromisoformat(r["date"])).days} for r in out], fallback and bool(out)


def _tick(path: Path, day: str, time: str, today: date) -> None:
    """笔记里「## day」下面第一个「### time」标题后加「 ✓ 月-日」（同一天不重复）。找不到就不动；写到临时文件再换，写一半不会坏。"""
    try:
        raw = path.read_bytes()
    except OSError:
        return
    text, mark = raw.decode("utf-8"), f" ✓ {today.month}-{today.day}"
    lines, in_day = text.split("\n"), False
    for i, ln in enumerate(lines):
        if _DAY.match(ln.rstrip("\r")):
            in_day = ln.rstrip("\r")[3:].strip() == day
        elif in_day and ln.rstrip("\r").split(" ✓")[0] == f"### {time}":
            if ln.rstrip("\r").endswith(mark):
                return
            lines[i] = ln.rstrip("\r") + mark + ("\r" if ln.endswith("\r") else "")
            break
    else:
        return
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write("\n".join(lines).encode("utf-8"))
        if path.read_bytes() != raw:  # 钩子刚追加过：这次不打勾，免得盖掉新记的（12-01 审计）
            Path(tmp).unlink(missing_ok=True)
            return
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def msg_seen(cfg, id: str, today: date) -> None:
    """一段话或一句中文说法点了「复习了」：数据库记下（正本），再在笔记那一段打 ✓（打不上不影响）。"""
    with closing(_db(cfg)) as db, db:
        db.execute("INSERT OR REPLACE INTO msg_seen VALUES(?,?)", (id, today.isoformat()))
    if not cfg.vault_dir:
        return
    for rows, note in ((_msgs(cfg), NOTE), (_exprs(cfg), EXPR_NOTE)):
        r = next((r for r in rows if r["id"] == id), None)
        if r and r.get("time"):
            try:
                _tick(Path(cfg.vault_dir) / note, r["date"], r["time"], today)
            except OSError:
                pass
            return


def messages(cfg, today: date) -> dict:
    """整段话复习（用户 11-26）：每段话第 1、3、7 天各一轮；每处错带上这条规则一共错过几次。"""
    out, fallback = _deck(cfg, _msgs(cfg), today)
    if out:
        counts = {r["regle"]: r["total"] for r in stats(cfg, today)["rules"]}
        out = [{**r, "fautes": [{**f, "n": counts.get(f.get("regle"))} for f in r.get("fautes", [])]} for r in out]
    return {"messages": out, "fallback": fallback}


def expressions(cfg, today: date, days: int = 14) -> dict:
    """用户说中文时记下的法语说法（用户 11-27：说中文就是这句还不会用法语说），和整段话一样按第 1、3、7 天复习。
    只看最近 days 天（第 7 天那轮之后就不用再看）。数据由钩子 fr-log.cjs 写进 data/french-expressions.jsonl。"""
    start = (today - timedelta(days=days - 1)).isoformat()
    out, fallback = _deck(cfg, [r for r in _exprs(cfg) if r["date"] >= start], today)
    return {"expressions": out, "fallback": fallback}


LEVELS = (1, 3, 7, 14, 30)


def _mark(cfg) -> Path:
    return Path(cfg.db_path).with_name("french-session")


def _sched(cfg, rules: list[dict], today: date) -> None:
    """给每条规则补上 level（天数）、next、status。重犯（复习之后的日子里又错了）就回到 1 天，从那次错算起。"""
    with closing(_db(cfg)) as db:
        rows = {r: (lv, lr) for r, lv, lr in db.execute("SELECT regle, level, last_review FROM rules")}
    for r in rules:
        lv, lr = rows.get(r["regle"], (0, None))
        if lr is None or r["last"] > lr:
            lv, base = 0, r["last"]
        else:
            base = lr
        r["_idx"] = lv
        r["level"] = LEVELS[lv]
        r["next"] = (date.fromisoformat(base) + timedelta(days=LEVELS[lv])).isoformat()
        quiet = (today - date.fromisoformat(r["last"])).days >= 14
        recent, before = r.pop("_n14"), r.pop("_n28")
        r["status"] = ("acquise" if lv == len(LEVELS) - 1 and quiet
                       else "en progrès" if LEVELS[lv] >= 7 or recent < before else "à travailler")


def due(cfg, today: date, limit: int = 5) -> list[dict]:
    """今天到期的规则（次数多的在前，最多 limit 条）。有到期的才放下「复习进行中」标记（没到期就不留，免得钩子白白不记错）。"""
    out = [r for r in stats(cfg, today)["rules"] if r["next"] <= today.isoformat()][:limit]
    if out:
        _mark(cfg).write_text(today.isoformat(), encoding="utf-8")
    return out


def record(cfg, results: list[dict], today: date, extra: bool = False) -> list[dict]:
    """复习结果：做对升一档，做错回到 1 天；加练（extra）做对什么都不改。删掉复习标记。"""
    known = {r["regle"]: r for r in stats(cfg, today)["rules"]}
    bad = [x.get("regle") for x in results if x.get("regle") not in known]
    if bad:
        raise ValueError(f"不认得的规则：{bad}")
    with closing(_db(cfg)) as db, db:
        for x in results:
            r = known[x["regle"]]
            if not x.get("ok"):
                db.execute("INSERT OR REPLACE INTO rules VALUES(?,?,?)", (r["regle"], 0, today.isoformat()))
            elif not extra:
                db.execute("INSERT OR REPLACE INTO rules VALUES(?,?,?)",
                           (r["regle"], min(r["_idx"] + 1, len(LEVELS) - 1), today.isoformat()))
    _mark(cfg).unlink(missing_ok=True)
    now = {r["regle"]: r["next"] for r in stats(cfg, today)["rules"]}
    return [{"regle": x["regle"], "next": now[x["regle"]]} for x in results]
