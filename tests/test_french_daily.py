"""法语每日练习：每天挑新卡、积压时不加新的、自评后排期、换一句、本周重点规则。内容都是编的。"""
import json
import pytest
from datetime import date

from workbench import french_daily as fd
from workbench.config import Config

NOTE = """# 法语纠错本

## 2026-11-20
- **le page** → **la page**：阴性 #règle/genre-des-noms
- **un fois** → **une fois**：阴性 #règle/genre-des-noms
- **connecté avec** → **connecté à**：介词 #règle/bonne-préposition
- **heures** → **erreurs**：听错 #règle/prononciation

## 2026-11-24
- **le voiture** → **la voiture**：阴性 #règle/genre-des-noms
- **parler ce que** → **dire ce que**：dire #règle/parler-ou-dire
"""
RULES = "# 法语规则表\n\n- #règle/genre-des-noms：Genre des noms ｜ 名词阴阳性 ｜ Noun gender\n"
T = date(2026, 11, 30)  # 周一


def cfg(tmp_path, exprs=()):
    d = tmp_path / "07-个人档案" / "法语"
    d.mkdir(parents=True)
    (d / "法语纠错本.md").write_text(NOTE, encoding="utf-8")
    (d / "法语规则表.md").write_text(RULES, encoding="utf-8")
    c = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    c.vault_dir = tmp_path
    (tmp_path / "french-expressions.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in exprs), encoding="utf-8")
    return c


def ex(i, day, zh="今天我们去超市买菜吧", fr="On va faire les courses ?"):
    return {"id": f"e{i}", "date": day, "time": "10:00", "zh": zh, "fr": fr, "mots": []}


def test_picks_five_expressions_and_two_focus_sentences(tmp_path):
    c = cfg(tmp_path, [ex(i, "2026-11-29") for i in range(8)] + [ex(9, "2026-11-30"), ex(10, "2026-11-29", zh="改一下 src/app.py 的 bug"),
                                                                ex(11, "2026-11-29", zh="方案 1 书桌（健身页按这个改）")])
    r = fd.today(c, T)
    xs = [x for x in r["cards"] if x["kind"] == "x"]
    fs = [x for x in r["cards"] if x["kind"] == "f"]
    assert len(xs) == 5 and all(x["new"] and x["good"] == 1 for x in xs)  # 新卡点「会了」是 1 天后
    assert "x:e9" not in {x["id"] for x in xs}  # 今天说的明天才进
    assert not {"x:e10", "x:e11"} & {x["id"] for x in xs}  # 带路径的、带括号编号的开发聊天跳过
    assert len(fs) == 2 and {f["rule"]["regle"] for f in fs} <= {x["regle"] for x in r["focus"]}
    assert [x["kind"] for x in r["cards"]][:4] == ["x", "f", "x", "f"]  # 两种交替
    assert len(r["picks"]) == 5
    # 同一天再打开不会再加
    assert len(fd.today(c, T)["cards"]) == 7


def test_focus_skips_pronunciation_and_counts_weeks(tmp_path):
    fo = fd.focus(cfg(tmp_path), T)
    assert [f["regle"] for f in fo][0] == "genre-des-noms"
    assert all(f["regle"] != "prononciation" for f in fo)
    g = fo[0]
    assert g["zh"] == "名词阴阳性" and g["week"] == 0 and g["prev"] == 1  # 11-24 那周一条
    assert g["example"]["faux"] == "le voiture"


def test_grade_schedules_and_requeues(tmp_path):
    c = cfg(tmp_path, [ex(1, "2026-11-29")])
    fd.today(c, T)
    assert fd.grade(c, "x:e1", "good", T)["due"] == "2026-12-01"  # 新卡会了：1 天后
    d1 = date(2026, 12, 1)
    assert "x:e1" in {x["id"] for x in fd.today(c, d1)["cards"] if not x["new"]}
    assert fd.grade(c, "x:e1", "good", d1)["due"] == "2026-12-04"  # 再会了：3 天
    assert fd.grade(c, "x:e1", "again", d1)["due"] == "2026-12-02"  # 又错了：回到 1 天
    assert fd.grade(c, "x:e1", "good", d1)["due"] == "2026-12-02"  # 同一天再来一次答对了也不升档
    r = fd.today(c, d1)
    assert r["done"] == 1 and r["week"][1]["done"]
    assert r["progress"]["first_try"] == {"ok": 1, "n": 1}  # 当天第一次评的才算


def test_bad_grade_or_unknown_card(tmp_path):
    c = cfg(tmp_path)
    import pytest
    with pytest.raises(ValueError):
        fd.grade(c, "x:e1", "maybe", T)
    with pytest.raises(KeyError):
        fd.grade(c, "x:nope", "good", T)


def test_swap_replaces_a_pick(tmp_path):
    c = cfg(tmp_path, [ex(i, "2026-11-29") for i in range(7)])
    first = {x["id"] for x in fd.today(c, T)["picks"]}
    gone = sorted(first)[0]
    fd.swap(c, gone.removeprefix(""), T)
    after = {x["id"] for x in fd.today(c, T)["picks"]}
    assert gone not in after and len(after) == 5
    fd.grade(c, sorted(after)[0], "good", T)
    import pytest
    with pytest.raises(KeyError):  # 练过的不能换
        fd.swap(c, sorted(after)[0], T)


def test_backlog_stops_new_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(fd, "MAX_DUE", 1)
    c = cfg(tmp_path, [ex(i, "2026-11-28") for i in range(9)])
    d0 = date(2026, 11, 29)
    for x in fd.today(c, d0)["cards"]:
        fd.grade(c, x["id"], "again", d0)  # 全部明天到期 → 积压 7 张 > 1
    assert not any(x["new"] for x in fd.today(c, T)["cards"])


def test_grade_wrong_resets_rule(tmp_path):
    from workbench import french
    c = cfg(tmp_path)
    fid = "f:2026-11-24|le voiture"
    fd.grade(c, fid, "again", T)
    r = {x["regle"]: x for x in french.stats(c, T)["rules"]}["genre-des-noms"]
    assert r["level"] == 1 and r["next"] == "2026-12-01"


def test_keep_chunk_comes_back_tomorrow_once(tmp_path):
    c = cfg(tmp_path)
    cid = fd.keep(c, "Ça fait un bail !", "好久不见！", "对聊 · 遇到老朋友", T)["id"]
    assert cid.startswith("c:") and fd.keep(c, "ça  fait un BAIL", "好久不见", "", T)["id"] == cid  # 同一句收两次不重复
    assert cid not in [x["id"] for x in fd.today(c, T)["cards"]]  # 今天刚见过，明天再来
    card = next(x for x in fd.today(c, date(2026, 12, 5))["cards"] if x["id"] == cid)
    assert (card["kind"], card["front"], card["back"], card["new"]) == ("c", "好久不见！", "Ça fait un bail !", False)
    assert fd.grade(c, cid, "good", date(2026, 12, 5))["due"] == "2026-12-08"
    with pytest.raises(ValueError):
        fd.keep(c, "  ", "空的", "", T)


def test_used_checks_content_words_not_accents(tmp_path):
    assert fd.used("Ah ca fait un bail, mec !", "Ça fait un bail !")
    assert not fd.used("Bonjour, ça va ?", "Ça fait un bail !")
    assert not fd.used("", "Ça fait un bail !") and not fd.used("je le", "Je le")  # 全是虚词的目标不算
