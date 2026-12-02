"""法语每日练习（用户 11-30 定，方案见知识库 05-产品开发/个人工作台/调研/2026-11-30｜调研｜法语每日学习页.md）。
每天约 15 分钟：① 开口卡片：先出声说，再翻开，自己点「又错了 / 差一点 / 会了」；② 今日一说在 Claude Code 里说（revision-francais 技能）。
卡片三种：x = 表达本里的一句中文 → 说法语；f = 纠错本里自己说错的一句 → 说出改法；c = 练习里点「收下」的句块（12-11 加）。
每天新进卡组：表达本 5 句 + 本周重点规则的错句 2 句；到期的积压超过 MAX_DUE 张就不再加新的（Anki 的做法）。
排期沿用规则复习的阶梯 1/3/7/14/30 天。卡片和每次自评记在 data/french.db（正本），笔记不动。"""
import hashlib
import math
import re
import unicodedata
from contextlib import closing
from datetime import date, timedelta

from workbench import french

NEW_X, NEW_F, MAX_DUE, SEC_PER_CARD = 5, 2, 25, 20
LEVELS = french.LEVELS
SKIP_RULES = {french.PRON, "vocabulaire"}  # 发音被听错、不会的词：不是能练的规则
GRADES = ("again", "hard", "good")

# 今日一说的场景，按日期轮换。想换成自己的，在 config.json 里填 french_scenes。
SCENES = [
    ("Présente-toi en une minute à un nouveau groupe.", "刚加入一个小组：一分钟自我介绍。"),
    ("Explique un projet dont tu es fier.", "讲一个你自己满意的项目。"),
    ("Tu appelles un magasin pour savoir où en est ta commande.", "打电话问商店你的订单到哪一步了。"),
    ("Explique à ton prof pourquoi tu as choisi ce sujet.", "跟老师解释你为什么选这个题目。"),
    ("Tu demandes à un camarade de t'expliquer un exercice du TP.", "请同学给你讲一道 TP 题。"),
    ("À la mairie : tu demandes ce qu'il faut pour obtenir une attestation.", "在市政厅问开一份证明要准备什么。"),
    ("À la banque : tu veux changer ton plafond de carte.", "在银行：想改银行卡的消费上限。"),
    ("Chez le médecin : tu expliques que tu dors mal depuis une semaine.", "看医生：说你这一周睡不好。"),
    ("À la salle de sport : tu demandes à un coach de corriger ton squat.", "在健身房：请教练帮你看深蹲动作。"),
    ("Tu racontes ta journée d'hier à un ami français.", "跟法国朋友讲你昨天一天干了什么。"),
    ("Tu expliques à un ami ce que tu as appris cette semaine.", "跟朋友讲你这周学到了什么。"),
    ("Tu proposes à ton colocataire un planning pour le ménage.", "跟室友商量打扫卫生的安排。"),
    ("Raconte un problème que tu as résolu récemment.", "讲一个你最近解决的问题。"),
    ("Tu expliques à quelqu'un comment tu utilises l'IA pour apprendre.", "跟别人讲你怎么用 AI 学习。"),
]


def scenes_ok(xs) -> bool:
    """config.json 的 french_scenes 是不是 [["法语", "中文"], …]。"""
    return isinstance(xs, list) and bool(xs) and all(
        isinstance(x, list) and len(x) == 2 and all(isinstance(s, str) and s.strip() for s in x) for x in xs)


def scene(cfg, today: date) -> dict:
    xs = cfg.french_scenes if scenes_ok(cfg.french_scenes) else SCENES  # 填错了由 health.check_config 指出来
    return dict(zip(("fr", "zh"), xs[today.toordinal() % len(xs)]))


def _db(cfg):
    db = french._db(cfg)
    # level：LEVELS 的下标，-1 = 用户点了「换一句」，以后不再出；last：上次自评的日期，None = 还没练过的新卡
    db.execute("CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, kind TEXT NOT NULL, added TEXT NOT NULL, level INTEGER NOT NULL, due TEXT NOT NULL, last TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS reviews(id TEXT NOT NULL, day TEXT NOT NULL, grade TEXT NOT NULL, was_new INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, fr TEXT NOT NULL, zh TEXT NOT NULL, ctx TEXT NOT NULL, day TEXT NOT NULL)")
    return db


def _sources(cfg) -> dict[str, dict]:
    """所有能做成卡的东西：{卡 id: 卡}。笔记里删掉的句子就不在这里，对应的卡自动不出。"""
    names, out = french.rule_names(cfg), {}
    for x in french._exprs(cfg):
        out["x:" + x["id"]] = {"kind": "x", "date": x["date"], "front": x["zh"], "back": x["fr"], "mots": x.get("mots") or []}
    for d, xs in french._read(cfg).items():
        for x in xs:
            if x["regle"] in SKIP_RULES:
                continue
            r = x["regle"]
            out[f"f:{d}|{x['faux']}"] = {"kind": "f", "date": d, "front": x["faux"], "back": x["correct"], "why": x["why"],
                                         "rule": {"regle": r, **names.get(r, {"fr": r, "zh": r})} if r else None}
    with closing(_db(cfg)) as db:
        for i, f, z, ctx, d in db.execute("SELECT id, fr, zh, ctx, day FROM chunks"):
            out["c:" + i] = {"kind": "c", "date": d, "front": z, "back": f, "ctx": ctx}
    return out


def keep(cfg, fr: str, zh: str, ctx: str, today: date) -> dict:
    """「收下」一个句块：直接进卡组，明天第一次回来（今天刚见过，算练过一次）。同一句收两次不重复。"""
    fr, zh, ctx = " ".join(fr.split()), " ".join(zh.split()), " ".join(ctx.split())
    if not fr or not zh:
        raise ValueError("句块是空的")
    cid = hashlib.sha1(" ".join(_toks(fr, stop=False)).encode()).hexdigest()[:12]
    t = today.isoformat()
    with closing(_db(cfg)) as db, db:
        db.execute("INSERT OR IGNORE INTO chunks VALUES(?,?,?,?,?)", (cid, fr, zh, ctx, t))
        db.execute("INSERT OR IGNORE INTO cards VALUES(?,?,?,?,?,?)", ("c:" + cid, "c", t, 0, (today + timedelta(days=LEVELS[0])).isoformat(), t))
    return {"id": "c:" + cid}


# 判「用上了没有」时不算的小词：只看实词有没有说出来
_STOP = set("je j tu il elle on nous vous ils elles le la les l un une des de du d a au aux et ou en y ne n pas que qu qui ce c ca est me m te t se s mon ma mes ton ta tes son sa ses pour par sur dans avec".split())


def _toks(s: str, stop: bool = True) -> list[str]:
    """小写、去重音、按字母切词（听写常把 é 写成 e，不能因为这个算没说）。"""
    s = "".join(ch for ch in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(ch))
    return [w for w in re.findall(r"[a-zœæ]+", s) if not (stop and w in _STOP)]


def used(said: str, target: str, need: float = 0.6) -> bool:
    """说的话里有没有用上目标表达：目标的实词至少 6 成说出来了。只比文字，不管发音。"""
    want = set(_toks(target))
    return bool(want) and len(want & set(_toks(said))) / len(want) >= need


def _everyday(x: dict) -> bool:
    """挑进卡组的表达：短的、生活里用得上的；带路径、代码、大段英文的跳过。"""
    zh, fr = x["front"], x["back"]
    latin = sum(c.isascii() and c.isalpha() for c in zh)
    # 括号、数字多半是开发聊天里的指代（「方案 1」「（健身页按这个改）」），不是日常说法
    return (4 <= len(zh) <= 60 and len(fr) <= 140 and latin <= len(zh) / 4
            and not any(c in zh for c in "/\\`{}<>()（）") and not any(c.isdigit() for c in zh))


def focus(cfg, today: date) -> list[dict]:
    """本周重点规则 2 条：周一之前 14 天里错得最多的（一周内不变）；那两周没数据就用总数最多的。带本周、上周各错几次。"""
    notes, names = french._read(cfg), french.rule_names(cfg)
    mon = today - timedelta(days=today.weekday())
    count = {}
    for d, xs in notes.items():
        for x in xs:
            if x["regle"] and x["regle"] not in SKIP_RULES:
                count.setdefault(x["regle"], []).append((date.fromisoformat(d), x))
    def n(r, a, b):
        return sum(a <= d < b for d, _ in count[r])
    ranked = sorted(count, key=lambda r: (-n(r, mon - timedelta(days=14), mon), -len(count[r])))[:2]
    out = []
    for r in ranked:
        last = max(count[r], key=lambda p: p[0])[1]
        out.append({"regle": r, **names.get(r, {"fr": r, "zh": r}), "week": n(r, mon, mon + timedelta(days=7)),
                    "prev": n(r, mon - timedelta(days=7), mon), "example": {"faux": last["faux"], "correct": last["correct"]}})
    return out


def _fill(db, src: dict, rules: list[str], today: date) -> None:
    """今天的新卡补到 NEW_X + NEW_F 张（同一天重复调只补差的）。积压太多就不补。"""
    t = today.isoformat()
    have = {i: (k, a, lv, last) for i, k, a, lv, last in db.execute("SELECT id, kind, added, level, last FROM cards")}
    if sum(1 for i, d in db.execute("SELECT id, due FROM cards WHERE level >= 0 AND due <= ?", (t,)) if i in src) > MAX_DUE:
        return
    def picked(kind):  # 今天挑过的 + 以前挑了还没练的（漏练几天，新卡不越堆越多）
        return sum(1 for i, (k, a, lv, last) in have.items() if k == kind and lv >= 0 and i in src and (a == t or last is None))
    # 最近一天的先；同一天里挑像一句完整话的（中文 18 字上下、带关键词的），「好，改吧」这种太短的排后面
    xs = sorted((i for i, c in src.items() if c["kind"] == "x" and i not in have and c["date"] < t and _everyday(c)),
                key=lambda i: (src[i]["date"], bool(src[i]["mots"]), -abs(len(src[i]["front"]) - 18)), reverse=True)
    fs = sorted((i for i, c in src.items() if c["kind"] == "f" and i not in have and c["rule"] and c["rule"]["regle"] in rules),
                key=lambda i: src[i]["date"], reverse=True)
    for kind, pool, cap in (("x", xs, NEW_X), ("f", fs, NEW_F)):
        for i in pool[:max(0, cap - picked(kind))]:
            db.execute("INSERT INTO cards VALUES(?,?,?,?,?,NULL)", (i, kind, t, 0, t))


def _mix(ids: list[str], src: dict) -> list[str]:
    """表达（x、c）和错句（f）交替出（规则混着练比一种练完再练另一种记得牢）。"""
    xs, fs = [i for i in ids if src[i]["kind"] != "f"], [i for i in ids if src[i]["kind"] == "f"]
    out = []
    while xs or fs:
        for q in (xs, fs):
            if q:
                out.append(q.pop(0))
    return out


def _week_rate(cfg, today: date, weeks: int = 6) -> list[dict]:
    """最近几周每周「每 100 词错几个」（只算有字数的日子），旧到新。"""
    rows, mon = french.daily(cfg, today, weeks * 7 + today.weekday()), today - timedelta(days=today.weekday())
    out = []
    for k in range(weeks - 1, -1, -1):
        a = mon - timedelta(days=7 * k)
        span = [r for r in rows if a.isoformat() <= r["date"] < (a + timedelta(days=7)).isoformat()]
        out.append({"week": a.isoformat(), "taux": french._span_rate(span)})
    return out


def today(cfg, today: date) -> dict:
    src, t = _sources(cfg), today.isoformat()
    fo = focus(cfg, today)
    with closing(_db(cfg)) as db, db:
        _fill(db, src, [r["regle"] for r in fo], today)
        rows = [(i, lv, due, last, added) for i, lv, due, last, added in db.execute("SELECT id, level, due, last, added FROM cards WHERE level >= 0") if i in src]
        revs = db.execute("SELECT id, day, grade, was_new FROM reviews WHERE day >= ?", ((today - timedelta(days=30)).isoformat(),)).fetchall()
    due = sorted((r for r in rows if r[3] and r[2] <= t), key=lambda r: r[2])[:MAX_DUE]
    new = [r for r in rows if not r[3]]
    ids = _mix([r[0] for r in due], src) + _mix([r[0] for r in new], src)
    lvl = {r[0]: (r[1], r[3]) for r in rows}
    cards = [{"id": i, **{k: v for k, v in src[i].items() if k != "date"}, "new": i in {r[0] for r in new},
              "good": _good_in(*lvl[i], t)} for i in ids]
    # 第一次就对：隔了几天再出现的卡（不是新卡），当天第一次自评就点「会了」的比例
    first = {}
    for i, d, g, wn in revs:  # 当天第一次评的那一下；新卡和「再来一次」都不算
        first.setdefault((i, d), (g, wn))
    first = {k: g for k, (g, wn) in first.items() if not wn}
    mon = today - timedelta(days=today.weekday())
    days = {d for _, d, _, _ in revs}
    st = french.stats(cfg, today)
    return {
        "cards": cards,
        "minutes": math.ceil(len(cards) * SEC_PER_CARD / 60),
        "done": len({i for i, d, _, _ in revs if d == t}),
        "picks": [{"id": r[0], "zh": src[r[0]]["front"], "done": bool(r[3])} for r in rows if r[4] == t and src[r[0]]["kind"] == "x"],
        "focus": fo,
        "scene": scene(cfg, today),
        "spoke": french._words(cfg).get(t, 0),
        "week": [{"date": (d := (mon + timedelta(days=k)).isoformat()), "done": d in days} for k in range(7)],
        "progress": {"rate": _week_rate(cfg, today),
                     "first_try": {"ok": sum(g == "good" for g in first.values()), "n": len(first)},
                     "acquired": sum(r["status"] == "acquise" for r in st["rules"]), "rules": len(st["rules"])},
    }


def _good_in(lv: int, last: str | None, t: str) -> int:
    """这张卡点「会了」几天后再见，写在自评按钮上；和 grade() 里升档的算法一样。"""
    return LEVELS[min(lv + 1, len(LEVELS) - 1) if last and last < t else lv if last else 0]


def grade(cfg, id: str, g: str, today: date) -> dict:
    """自评：会了 → 升一档（新卡第一次会了是 1 天后）；差一点 → 档不变，明天再来；又错了 → 回到 1 天。
    错句卡还连着规则复习：又错了，这条规则回到 1 天；会了而且这条规则今天到期，就算这条规则复习过、升一档。"""
    if g not in GRADES:
        raise ValueError(f"不认得的自评：{g}")
    src = _sources(cfg)
    if id not in src:
        raise KeyError(id)
    t = today.isoformat()
    with closing(_db(cfg)) as db, db:
        row = db.execute("SELECT level, last FROM cards WHERE id = ?", (id,)).fetchone()
        if row is None:  # 没进卡组的也能评（比如前端缓存了旧的卡）：当成新卡
            row = (0, None)
            db.execute("INSERT INTO cards VALUES(?,?,?,?,?,NULL)", (id, src[id]["kind"], t, 0, t))
        lv, last = row
        # 同一天又错又对（「又错了」那轮末尾再来一次）不升档：明天还得再见一次
        nl = (min(lv + 1, len(LEVELS) - 1) if last and last < t else lv if last else 0) if g == "good" else lv if g == "hard" else 0
        nd = (today + timedelta(days=LEVELS[nl] if g == "good" else 1)).isoformat()
        db.execute("UPDATE cards SET level = ?, due = ?, last = ? WHERE id = ?", (nl, nd, t, id))
        db.execute("INSERT INTO reviews VALUES(?,?,?,?)", (id, t, g, int(last is None)))
    rule = (src[id].get("rule") or {}).get("regle")
    if rule and g != "hard":
        st = {r["regle"]: r for r in french.stats(cfg, today)["rules"]}
        if rule in st and (g == "again" or st[rule]["next"] <= t):
            french.record(cfg, [{"regle": rule, "ok": g == "good"}], today)
    return {"id": id, "due": nd}


def swap(cfg, id: str, today: date) -> None:
    """「换一句」：今天新挑进来、还没练过的那句不要了（以后也不再挑它），下次打开再补一句。"""
    with closing(_db(cfg)) as db, db:
        n = db.execute("UPDATE cards SET level = -1 WHERE id = ? AND added = ? AND last IS NULL", (id, today.isoformat())).rowcount
    if not n:
        raise KeyError(id)
