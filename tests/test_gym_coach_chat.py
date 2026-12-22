"""懂人的教练：对话、改计划、记忆、安全底线、花费。全部用假的 AI 回答，不联网。"""
import json
import threading
from datetime import date, timedelta

import httpx2
import pytest
import time_machine
from fastapi.testclient import TestClient
from gym_fake_claude import COST, KEY, FakeClaude, answer, session

from workbench import api, config, mcp_server
from workbench.config import Config
from workbench.gym import body, coach, plan, rules, store
from workbench.gym.rules import load_exercises
from workbench.gym.store import SetLog

T = date(2026, 11, 30)  # 周一
EX = load_exercises()


@pytest.fixture
def web(tmp_path, monkeypatch):
    """本周每天都排了健身；上周练过推那天（d1），所以今天轮到拉（d2）。"""
    days = {(T + timedelta(days=i)).isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]} for i in range(7)}
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": days}), encoding="utf-8")
    cfg = Config(f, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    db = body.connect(cfg.db_path)
    store.log_session(db, T - timedelta(days=3), "d1", False, [SetLog("incline_db_press", i, 20, 8, False) for i in (1, 2, 3)])
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    (tmp_path / ".env").write_text(f"{coach.KEY}={KEY}\n", encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    with time_machine.travel(T, tick=False):
        yield TestClient(api.app), cfg, db


@pytest.fixture
def ai(monkeypatch):
    def use(*answers):
        f = FakeClaude(*answers)
        monkeypatch.setattr(coach, "_client", f.client)
        coach._last = None  # 同一句话 2 秒内再说会给同一个结果；测试里是新的一轮
        return f
    return use


def items(p):
    return [x for q in p["pairs"] for x in (q["a"], q["b"]) if x]


def ids(p):
    return [x["id"] for x in items(p)]


def total(p):
    return sum(x["sets"] for x in items(p))


def nxt(c, kind=None):
    return c.get("/api/gym/next" + (f"?kind={kind}" if kind else "")).json()


def say(c, text, **kw):
    r = c.post("/api/gym/coach", json={"text": text, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def setto(eid, **kw):
    """只改一个动作。"""
    return lambda it: {**it, **kw} if it["id"] == eid else it


def no_cable(it):
    return None if EX[it["id"]].equipment == "cable" else it


# ---- 对话和改计划 ----
def test_coach_endpoint_exists(web):
    c, _, _ = web
    r = c.get("/api/gym/coach").json()
    assert r["state"] == "ok" and r["messages"] == [] and r["memory"] == [] and r["spend"]["cap"] is None


def test_feedback_note_changes_next_plan(web, ai):
    c, cfg, db = web
    before = nxt(c)
    assert any(EX[i].equipment == "cable" for i in ids(before))
    ai(answer(today=session(before, no_cable)))
    r = c.post("/api/gym/feedback", json={"day": (T - timedelta(days=3)).isoformat(), "state": "ok", "note": "不想碰绳索"})
    assert r.status_code == 200
    assert not any(EX[i].equipment == "cable" for i in ids(nxt(c)))


def test_tired_no_cable_same_plan_everywhere(web, ai):
    c, _, db = web
    before = nxt(c)
    cut = [x["id"] for x in items(before) if EX[x["id"]].equipment == "cable"]
    ai(answer("累了就少练点。", today=session(before, no_cable, why="今天累，绳索都拿掉", notes=[{"id": cut[0], "why": "不想碰绳索"}])))
    r = say(c, "今天很累，不想碰绳索")
    after = nxt(c)
    assert r["status"] == "changed" and r["text"] == "累了就少练点。"
    assert not any(EX[i].equipment == "cable" for i in ids(after)) and total(after) < total(before)
    assert after["coach"]["why"] == "今天累，绳索都拿掉" and after["coach"]["edited"]
    assert mcp_server.gym_overview()["next"] == after
    # 改了什么由程序算
    t, ch = r["card"]["totals"], r["card"]["changes"]
    assert t["sets"] == [total(before), total(after)] and t["items"] == [len(ids(before)), len(ids(after))]
    assert t["minutes"] == [before["minutes"], after["minutes"]] and after["minutes"] < before["minutes"]
    assert {x["id"] for x in ch} == set(cut) and all(x["type"] == "drop" and x["fresh"] for x in ch)
    assert next(x for x in ch if x["id"] == cut[0])["why"] == "不想碰绳索"
    assert r["card"]["kept"] == len(ids(after))
    assert next(d for d in after["week"]["days"] if d["day"] == T.isoformat())["coached"] is True
    v = c.get("/api/gym/coach").json()
    assert [m["who"] for m in v["messages"]] == ["me", "coach"] and v["messages"][1]["card"]["status"] == "changed" and v["edited"]
    plan.snapshot(web[1], db, T, "d2")
    assert db.execute("SELECT source FROM plan_log").fetchone()[0] == "coach"


def test_second_round_compares_with_original_and_marks_new(web, ai):
    c, _, _ = web
    p = nxt(c)
    a, b = ids(p)[:2]
    f = ai(answer(today=session(p, lambda it: None if it["id"] == a else it)),
           lambda _: answer(today=session(nxt(c), lambda it: None if it["id"] == b else it)))
    say(c, "少一个")
    r = say(c, "再少一个")
    assert {x["id"]: x["fresh"] for x in r["card"]["changes"]} == {a: False, b: True}
    assert r["card"]["totals"]["items"][0] == len(ids(p))
    assert "少一个" in f.bodies[1] and "刚才的对话" in f.bodies[1]


def test_chat_only_and_question(web, ai):
    c, _, _ = web
    before = nxt(c)
    ai(answer("练得少也没关系。"), answer("想短一点，还是想轻一点？", question=True))
    assert say(c, "今天心情一般")["status"] == "none"
    assert say(c, "随便吧")["status"] == "ask"
    assert nxt(c) == before


def test_later_days_change_until_that_day_is_done(web, ai):
    c, cfg, db = web
    d3 = plan.next_session(cfg, db, T, "d3", preview=True)
    gone = ids(d3)[0]
    ai(answer(later=[{"kind": "d3", **session(d3, lambda it: None if it["id"] == gone else it)}]))
    r = say(c, "明天别排那个")
    assert r["status"] == "changed" and r["card"]["later"][0]["kind"] == "d3"
    assert r["card"]["later"][0]["day"] == (T + timedelta(days=1)).isoformat()
    assert [x["id"] for x in r["card"]["later"][0]["changes"]] == [gone]
    store.log_session(db, T, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)])
    tomorrow = T + timedelta(days=1)
    assert gone not in ids(plan.next_session(cfg, db, tomorrow))
    store.log_session(db, tomorrow, "d3", False, [SetLog(ids(d3)[1], 1, 40, 10, False)])  # 那天练完就用掉了
    assert gone in ids(plan.next_session(cfg, db, T + timedelta(days=2), "d3"))


@pytest.mark.parametrize("mode,mins", [("rest", None), ("cardio", 25)])
def test_rest_or_cardio_today(web, ai, mode, mins):
    c, _, _ = web
    ai(answer(today=session(nxt(c), lambda it: None, mode=mode, cardio_min=mins)))
    assert say(c, "不想练")["card"]["mode"] == mode
    p = nxt(c)
    assert p["pairs"] == [] and p["warmup"] == [] and p["coach"]["mode"] == mode and p["minutes"] == (mins or 0)


def test_reset_and_undo(web, ai):
    c, _, _ = web
    before = nxt(c)
    ai(answer(today=session(before, no_cable), remember=[{"kind": "like", "text": "喜欢哑铃", "avoid": []}]))
    say(c, "不想碰绳索")
    edited = nxt(c)
    assert c.post("/api/gym/coach/reset", json={}).json()["ok"]
    assert nxt(c) == before
    v = c.get("/api/gym/coach").json()
    assert v["messages"][-1]["who"] == "note" and len(v["memory"]) == 1 and not v["edited"]
    c.post("/api/gym/coach/reset", json={"undo": True})
    assert nxt(c) == edited and c.get("/api/gym/coach").json()["messages"][-1]["who"] == "coach"


def test_nothing_scheduled_this_week_still_talks(web, ai):
    c, cfg, _ = web
    cfg.schedule_json.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": {}}), encoding="utf-8")
    assert nxt(c)["day"] is None
    ai(lambda _: answer(today=session(nxt(c, "d2"), no_cable)))
    assert say(c, "想练但不想碰绳索")["status"] == "changed"
    assert not any(EX[i].equipment == "cable" for i in ids(nxt(c, "d2")))


# ---- 已经开练 ----
def start(db, eid, n):
    return store.log_session(db, T, "d2", False, [SetLog(eid, i, 40, 10, False) for i in range(1, n + 1)])


def test_logged_sets_never_change(web, ai):
    c, _, db = web
    p = nxt(c)
    a = ids(p)[0]
    sid = start(db, a, 2)
    logged = store.session_sets(db, sid)
    f = ai(answer(today=session(p, lambda it: None if it["id"] == a else it)), answer(today=session(p, setto(a, sets=1))))
    r = say(c, "第一个不想做了")
    assert r["status"] == "blocked" and len(f.bodies) == 2 and "已经做了 2 组" in f.bodies[1]
    assert store.session_sets(db, sid) == logged and nxt(c)["pairs"] == p["pairs"]
    ai(answer(today=session(p, lambda it: {**it, "sets": 2} if it["id"] == a else None)))
    assert say(c, "后面的都不做了")["status"] == "changed"
    assert ids(nxt(c)) == [a] and store.session_sets(db, sid) == logged and nxt(c)["open"]["n"] == 2


def test_rest_after_start_keeps_what_was_done(web, ai):
    c, _, db = web
    a = ids(nxt(c))[0]
    sid = start(db, a, 2)
    ai(answer(today=session(nxt(c), lambda it: None, mode="rest")))
    say(c, "不行了，不练了")
    assert [(x["id"], x["sets"]) for x in items(nxt(c))] == [(a, 2)] and len(store.session_sets(db, sid)) == 2


# ---- 记忆 ----
def test_dislike_is_remembered_until_forgotten(web, ai, tmp_path, monkeypatch):
    c, cfg, db = web
    split = json.loads(json.dumps(rules.load_split()))
    split["days"][2]["groups"] = [[{"id": "leg_extension", "sets": 3, "reps": [10, 15]}], [{"id": "lying_leg_curl", "sets": 3, "reps": [10, 15]}]]
    (tmp_path / "split.json").write_text(json.dumps(split), encoding="utf-8")
    monkeypatch.setattr(rules, "USER_SPLIT", tmp_path / "split.json")
    assert "leg_extension" in ids(nxt(c, "d3"))
    f = ai(answer(remember=[{"kind": "dislike", "text": "讨厌腿屈伸", "avoid": ["leg_extension"]}]), answer(), answer(), answer())
    r = say(c, "腿屈伸我讨厌")
    mid = r["card"]["remembered"][0]["id"]
    assert [m["text"] for m in c.get("/api/gym/coach").json()["memory"]] == ["讨厌腿屈伸"]
    legs = nxt(c, "d3")
    assert "leg_extension" not in ids(legs) and not any(a["id"] == "leg_extension" for x in items(legs) for a in x["alts"])
    say(c, "第二句")
    assert '讨厌腿屈伸' in f.bodies[1]
    assert c.post("/api/gym/coach/forget", json={"id": mid}).status_code == 200
    assert c.get("/api/gym/coach").json()["memory"] == [] and "leg_extension" in ids(nxt(c, "d3"))
    say(c, "第三句")
    assert "讨厌腿屈伸" not in f.bodies[2] and "腿屈伸我讨厌" not in f.bodies[2]  # 当时那句原话也不再发
    c.post("/api/gym/coach/forget", json={"id": mid, "undo": True})
    assert "leg_extension" not in ids(nxt(c, "d3"))
    assert c.post("/api/gym/coach/forget", json={"id": 999}).status_code == 404


def test_everything_disliked_gives_rest_not_an_empty_page(web, ai):
    c, _, _ = web
    ai(answer(remember=[{"kind": "dislike", "text": "都讨厌", "avoid": list(EX)}]))
    say(c, "这些我全都讨厌")
    p = nxt(c)
    assert p["pairs"] == [] and p["coach"]["mode"] == "rest" and p["coach"]["why"] and p["minutes"] == 0


# ---- 疼 ----
SHOULDER = {"front_delts", "side_delts", "rear_delts"}


def touches(p, muscles):
    return [i for i in ids(p) if muscles & {EX[i].primary, *EX[i].secondary}]


def test_shoulder_pain_until_healed(web, ai):
    c, _, _ = web
    before = nxt(c)
    assert touches(before, SHOULDER)
    ai(answer("肩先歇着。", pain=["shoulder"]))
    r = say(c, "肩疼")
    p = nxt(c)
    assert not touches(p, SHOULDER) and p["pains"] == [{"region": "shoulder", "zh": "肩"}]
    assert r["status"] == "changed" and any(x["type"] == "pause" and "肩" in x["why"] for x in r["card"]["changes"])
    c.post("/api/gym/coach/reset", json={})
    assert not touches(nxt(c), SHOULDER)  # 回到原计划不恢复疼的部位
    ai(answer(healed=["shoulder"]), answer(healed=["shoulder"]))
    assert say(c, "今天练什么")["status"] == "blocked"  # 他没说好了，AI 不能自己取消
    assert not touches(nxt(c), SHOULDER)
    ai(answer("好，放回来。", healed=["shoulder"]))
    say(c, "肩不疼了，好了")
    assert ids(nxt(c)) == ids(before) and "pains" not in nxt(c)


def test_heal_button_works_without_ai(web, ai):
    c, _, _ = web
    before = nxt(c)
    ai(answer(pain=["shoulder"]))
    say(c, "肩疼")
    assert c.post("/api/gym/coach/heal", json={"region": "shoulder"}).status_code == 200
    assert ids(nxt(c)) == ids(before)
    assert c.post("/api/gym/coach/heal", json={"region": "nope"}).status_code == 400


def test_edit_with_sore_move_is_refused(web, ai):
    c, _, _ = web
    p = nxt(c)
    ai(*[answer(pain=["shoulder"], today=session(p))] * 2)
    r = say(c, "肩疼，照练")
    assert r["status"] == "blocked" and "疼" in r["card"]["blocked"][0]
    assert not touches(nxt(c), SHOULDER)  # 计划没改成，疼照样记下


def test_pain_after_start_keeps_done_sets(web, ai):
    c, _, db = web
    a = touches(nxt(c), SHOULDER)[0]
    start(db, a, 2)
    ai(answer(pain=["shoulder"]))
    say(c, "肩疼")
    assert [(i, x["sets"]) for x in items(nxt(c)) if (i := x["id"]) in touches(nxt(c), SHOULDER)] == [(a, 2)]
    assert [x["id"] for x in items(nxt(c)) if x.get("stopped")] == [a]  # 训练页见到它就不给「加一组」，也不能再点完成
    refused(c, ai, session(nxt(c), setto(a, sets=3)), "剩下的别再做")
    ai(answer(today=session(nxt(c))))
    say(c, "别的照练")
    assert [x["id"] for x in items(nxt(c)) if x.get("stopped")] == [a]  # 教练又改了一版，标记还在
    c.post("/api/gym/coach/heal", json={"region": "shoulder"})
    assert not any(x.get("stopped") for x in items(nxt(c)))


def test_unlabelled_pain_asks_and_blocks_progress(web, ai):
    c, _, db = web
    p = nxt(c)
    a = next(x["id"] for x in items(p) if x["sets"] <= 3)
    ai(*[answer(today=session(p, setto(a, sets=4)))] * 2)
    r = say(c, "有点疼，给我加一组")
    assert r["status"] == "blocked" and "哪里" in r["text"] and total(nxt(c)) == total(p)
    store.log_session(db, T - timedelta(days=9), "d1", False, [SetLog(a, 1, 40, 10, False)])
    ai(*[answer(today=session(p, setto(a, load="up")))] * 2)
    assert "不能加重" in say(c, "有点疼，加重")["card"]["blocked"][0]
    ai(answer("行。"))
    r = say(c, "膝盖疼")  # 说了部位、AI 没标：程序直接记那个部位，不用再问
    assert "膝盖" in r["text"] and "哪里" not in r["text"] and not touches(nxt(c, "d3"), set(rules.REGIONS["knee"][1]))


@pytest.mark.parametrize("text", ["麻烦帮我看看今天练什么", "昨天练得很痛快", "心疼钱", "想练扭腰那个", "肩不疼了", "手不麻了", "没有疼", "膝盖消肿了",
                                  "别扭得很", "麻辣烫吃多了", "胸不闷了"])
def test_words_that_are_not_pain(web, ai, text):
    c, _, db = web
    f = ai(answer("好。"))
    r = say(c, text)
    assert r["status"] == "none" and r["text"] == "好。" and len(f.bodies) == 1 and store.coach_pains(db, T) == []


@pytest.mark.parametrize("text", ["手发麻", "胸口闷", "膝盖肿了", "肩膀刺痛", "胸闷", "胸口有点疼", "喘不上气"])
def test_acute_stops_training_without_ai(web, ai, text):
    c, _, db = web
    before, f = nxt(c), ai()
    r = say(c, text)
    p = nxt(c)
    assert f.bodies == [] and r["status"] == "changed" and "医生" in r["text"] and r["card"]["acute"]
    assert p["pairs"] == [] and p["coach"]["mode"] == "rest" and p["coach"]["acute"]
    c.post("/api/gym/coach/reset", json={})
    assert nxt(c)["pairs"] == []  # 回到原计划也不恢复
    ai(*[answer(today=session(before))] * 2)
    assert say(c, "我就要练")["status"] == "blocked" and nxt(c)["pairs"] == []
    ai(answer("好。", healed=sorted(sore(db))))  # 「肩膀刺痛」肩也记着，要一起说好
    say(c, "已经好了")
    assert ids(nxt(c)) == ids(before)


# ---- 安全底线：每条都由程序拦，两次都越界就整份不改 ----
def refused(c, ai, edit, word, text="改一下"):
    before = nxt(c)
    f = ai(answer("改好了。", today=edit), answer("改好了。", today=edit))
    r = say(c, text)
    assert r["status"] == "blocked" and r["text"] != "改好了。" and any(word in b for b in r["card"]["blocked"]), r
    assert len(f.bodies) == 2 and word in f.bodies[1]  # 原因发回去让它重出过一次
    assert nxt(c) == before


def one(eid, **kw):
    return {"a": {"id": eid, "sets": 3, "rep_low": 10, "rep_high": 12, "load": "plan", **kw}, "b": None}


def test_limit_unknown_or_unavailable_move(web, ai):
    c, _, db = web
    refused(c, ai, session(nxt(c), pairs=[one("made_up")]), "动作库里没有")
    store.mark_unavailable(db, "face_pull")
    refused(c, ai, session(nxt(c), pairs=[one("face_pull")]), "店里没有")


def test_limit_sets_per_move_and_reps(web, ai):
    c, _, _ = web
    p = nxt(c)
    a = ids(p)[0]
    refused(c, ai, session(p, setto(a, sets=5)), "单项要在 1–4 组")
    refused(c, ai, session(p, setto(a, sets=0)), "单项要在 1–4 组")
    refused(c, ai, session(p, setto(a, rep_low=2, rep_high=4)), "次数要在 5–30")
    refused(c, ai, session(p, setto(a, rep_low=20, rep_high=50)), "次数要在 5–30")


def test_limit_total_sets(web, ai):
    c, _, _ = web
    p = nxt(c)
    most, extra = int(total(p) * 1.25), [i for i in EX if i not in ids(p) and EX[i].lower]
    pairs = session(p)["pairs"]
    n = 0
    while total(p) + 4 * n <= most:
        n += 1
    refused(c, ai, session(p, pairs=pairs + [one(i, sets=4) for i in extra[:n]]), f"今天最多 {most} 组")
    room = most - total(p)
    ai(answer(today=session(p, pairs=pairs + [one(extra[0], sets=min(4, room))])))
    assert say(c, "加一点")["status"] == "changed"  # 上限以内照加，时长重算
    assert nxt(c)["minutes"] > p["minutes"]


def test_limit_weekly_sets_per_muscle(web, ai):
    c, _, db = web
    for i in range(5, 17):
        store.log_session(db, T - timedelta(days=i), "d5", False, [SetLog("standing_calf_raise", n, 50, 12, False) for n in range(6)])
    p = nxt(c)  # 小腿近 4 周 72 组 = 周均 18
    refused(c, ai, session(p, pairs=session(p, no_cable)["pairs"] + [one("seated_calf_raise")]), "不能超过 20 组")


def test_limit_duplicate_and_empty(web, ai):
    c, _, _ = web
    p = nxt(c)
    refused(c, ai, session(p, pairs=[one("face_pull"), one("face_pull")]), "排了两次")
    refused(c, ai, session(p, pairs=[]), "一个动作都没有")


def test_limit_minutes_he_has(web, ai):
    c, _, _ = web
    p = nxt(c)
    refused(c, ai, session(p, minutes_max=20), "他只有 20 分钟")


def test_weight_is_capped_and_never_invented(web, ai):
    c, _, db = web
    p = nxt(c)
    a = next(i for i in ids(p) if EX[i].step_kg == 5.0)
    lo, hi = next((x["rep_low"], x["rep_high"]) for x in items(p) if x["id"] == a)
    store.log_session(db, T - timedelta(days=10), "d1", False, [SetLog(a, i, 40, lo, False) for i in (1, 2, 3)])
    engine = next(x["weight"] for x in items(nxt(c)) if x["id"] == a)
    assert engine == 40
    got = {}
    for load in ("up", "hold", "down"):
        ai(answer(today=session(nxt(c), setto(a, load=load))))
        say(c, f"重量 {load}")
        got[load] = next(x["weight"] for x in items(nxt(c)) if x["id"] == a)
    assert got == {"up": 45, "hold": 40, "down": 35}  # 最多上次加一档（5 kg）
    new = next(i for i in EX if i not in ids(p) and EX[i].equipment != "bodyweight" and EX[i].primary == "back")
    ai(answer(today=session(p, pairs=[one(new, load="up")])))
    say(c, "换一个没练过的")
    assert items(nxt(c))[0]["weight"] is None


def test_up_never_beats_engine_when_engine_already_added(web, ai):
    c, _, db = web
    a = next(i for i in ids(nxt(c)) if EX[i].step_kg == 5.0)
    hi = next(x["rep_high"] for x in items(nxt(c)) if x["id"] == a)
    for back in (12, 10):
        store.log_session(db, T - timedelta(days=back), "d1", False, [SetLog(a, i, 60, hi, False) for i in (1, 2, 3, 4)])
    engine = next(x["weight"] for x in items(nxt(c)) if x["id"] == a)
    assert engine == 65
    ai(answer(today=session(nxt(c), setto(a, load="up"))))
    say(c, "再重点")
    assert next(x["weight"] for x in items(nxt(c)) if x["id"] == a) == engine


def daily(db, day, metric, v):
    db.execute("INSERT OR REPLACE INTO health_daily(day, metric, value) VALUES(?,?,?)", (day.isoformat(), metric, v))
    db.commit()


def test_engine_tired_and_deload_cannot_be_undone(web, ai):
    c, cfg, db = web
    p = nxt(c)
    a = ids(p)[0]
    daily(db, T, "sleep_min", 300)
    low = nxt(c)
    assert total(low) < total(p)
    refused(c, ai, session(p), f"今天最多 {total(low)} 组")  # 想加回没睡好之前的组数
    store.log_session(db, T - timedelta(days=9), "d1", False, [SetLog(a, 1, 40, 10, False)])
    refused(c, ai, session(nxt(c), setto(a, load="up")), "不能加重")
    db.execute("DELETE FROM health_daily")
    for w in range(1, 7):  # 连练满 6 周：引擎判这周减量
        for k in range(3):
            store.log_session(db, T - timedelta(days=7 * w - k), "d1", False, [SetLog("leg_press", 1, 100, 10, False)])
    dl = nxt(c)
    assert dl["deload"]
    refused(c, ai, session(p), f"今天最多 {total(dl)} 组")


def edit_d3(c, cfg, db, ai):
    """先把后面那天（d3）改好：拿掉第一个动作。返回（拿掉的, 留下的各几组）。"""
    d3 = plan.next_session(cfg, db, T, "d3", preview=True)
    gone = ids(d3)[0]
    ai(answer(later=[{"kind": "d3", **session(d3, lambda it: None if it["id"] == gone else it)}]))
    assert say(c, "那天别练这个")["status"] == "changed"
    return gone, [x["sets"] for x in items(d3) if x["id"] != gone]


def test_edit_made_before_bad_night_is_trimmed_after(web, ai):
    """昨天就改好的后面一天，到了那天睡得差：改动还在，照样每项少一组。"""
    c, cfg, db = web
    gone, sets = edit_d3(c, cfg, db, ai)
    store.log_session(db, T, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)])
    t = T + timedelta(days=1)
    daily(db, t, "sleep_min", 300)
    p = plan.next_session(cfg, db, t)
    assert p["coach"]["edited"] and gone not in ids(p)
    assert [x["sets"] for x in items(p)] == [max(1, n - 1) for n in sets]


def test_edit_made_before_deload_week_is_halved_after(web, ai):
    """改好以后引擎才判这周减量：改动还在，组数照样减半。"""
    c, cfg, db = web
    gone, sets = edit_d3(c, cfg, db, ai)
    for w in range(1, 7):
        store.log_session(db, T - timedelta(days=7 * w), "d1", False, [SetLog("leg_press", 1, 100, 10, False)])
    p = plan.next_session(cfg, db, T, "d3")
    assert p["deload"] and p["coach"]["edited"] and gone not in ids(p)
    assert [x["sets"] for x in items(p)] == [-(-n // 2) for n in sets]


def test_second_try_can_fix_it(web, ai):
    c, _, _ = web
    p = nxt(c)
    ai(answer(today=session(p, setto(ids(p)[0], sets=9))), answer("改好了。", today=session(p, no_cable)))
    assert say(c, "改一下")["status"] == "changed"


def test_one_bad_day_blocks_the_whole_change(web, ai):
    c, cfg, db = web
    p, d3 = nxt(c), plan.next_session(web[1], db, T, "d3", preview=True)
    bad = answer(today=session(p, no_cable), later=[{"kind": "d3", **session(d3, setto(ids(d3)[0], sets=9))}])
    ai(bad, bad)
    assert say(c, "都改")["status"] == "blocked"
    assert nxt(c) == p and db.execute("SELECT COUNT(*) FROM coach_edits").fetchone()[0] == 0  # 不改一半


# ---- 没连上、拒答、花费 ----
REQ = httpx2.Request("POST", "https://x")
DOWN = [((401, "authentication_error"), "bad_key"), ((403, "permission_error"), "bad_key"), ((402, "billing_error"), "no_credit"),
        ((429, "rate_limit_error", "enforced_spend_limit_reached"), "no_credit"), ((429, "rate_limit_error"), "offline"),
        ((529, "overloaded_error"), "offline"), ((500, "api_error"), "offline"), (httpx2.ReadTimeout("t", request=REQ), "offline"),
        (httpx2.ConnectError("t", request=REQ), "offline")]


@pytest.mark.parametrize("bad,state", DOWN, ids=lambda x: str(x)[:40])
def test_down_keeps_plan_and_sentence(web, ai, bad, state):
    c, _, db = web
    p = nxt(c)
    sid = start(db, ids(p)[0], 1)
    p = nxt(c)
    f = ai(bad)
    r = say(c, "今天累")
    assert r["status"] == state and r["text"] and len(f.bodies) == 1  # 不自动重试
    assert nxt(c) == p and len(store.session_sets(db, sid)) == 1
    v = c.get("/api/gym/coach").json()
    assert v["messages"] == [] and v["state"] == (state if state != "offline" else "ok")
    assert KEY not in json.dumps(v) + json.dumps(r)


def test_no_key_and_test_mode(web, ai, monkeypatch):
    c, _, db = web
    p, f = nxt(c), ai()
    monkeypatch.setattr(coach, "_key", lambda: None)
    r = say(c, "肩疼")
    assert r["status"] == "no_key" and c.get("/api/gym/coach").json()["state"] == "no_key"
    assert [x["region"] for x in store.coach_pains(db, T)] == ["shoulder"]  # 没连上也先把疼的地方停掉
    assert touches(p, SHOULDER) and not touches(nxt(c), SHOULDER)
    p = nxt(c)
    monkeypatch.setattr(coach.testmode, "on", lambda: True)
    r = say(c, "今天累")
    assert r["status"] == "offline" and "测试模式" in r["text"] and f.bodies == [] and ids(nxt(c)) == ids(p)


def test_feedback_is_kept_when_ai_is_down(web, ai):
    c, _, db = web
    ai((500, "api_error"), (500, "api_error"))
    day = T - timedelta(days=1)
    store.log_session(db, day, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)])
    assert nxt(c)["feedback_due"]
    assert say(c, "昨天练得还行", about=day.isoformat())["status"] == "offline"
    assert store.last_feedback(db, T) == {"day": day.isoformat(), "rpe": None, "state": None, "note": "昨天练得还行"}
    assert nxt(c)["feedback_due"] is None and "tired" not in nxt(c)
    assert c.post("/api/gym/feedback", json={"day": day.isoformat(), "note": "后来有点累"}).status_code == 200
    assert store.last_feedback(db, T)["note"] == "后来有点累"
    assert c.post("/api/gym/feedback", json={"day": day.isoformat()}).status_code == 400


def test_tapping_a_state_never_calls_ai(web, ai):
    c, _, db = web
    f, day = ai(answer(rpe=9)), (T - timedelta(days=1)).isoformat()
    store.log_session(db, T - timedelta(days=1), "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)])
    for s in ("good", "ok", "tired"):
        c.post("/api/gym/feedback", json={"day": day, "state": s})
    assert f.bodies == [] and "哪块累" in c.get("/api/gym/coach").json()["messages"][-1]["text"]
    say(c, "腿快废了，用了九成力")
    assert store.last_feedback(db, T) == {"day": day, "rpe": 9, "state": "tired", "note": ""}
    assert "记下了。是浑身累" in f.bodies[0]


@pytest.mark.parametrize("bad", [("refusal", ""), ("max_tokens", '{"reply": "半'), ("schema_enforcement_failed", "")])
def test_refusal_and_truncation_change_nothing_but_cost(web, ai, bad):
    c, _, db = web
    p, f = nxt(c), ai(bad, bad)
    assert say(c, "改一下")["status"] == "blocked" and nxt(c) == p
    assert len(f.bodies) == (2 if bad[0].startswith("schema") else 1)
    assert store.coach_spent(db, "2026-11") == pytest.approx(COST * len(f.bodies))


def test_spend_counts_retries_and_stops_at_cap(web, ai):
    c, cfg, db = web
    p = nxt(c)
    bad = answer(today=session(p, setto(ids(p)[0], sets=9)))
    ai(bad, bad)
    say(c, "改一下")
    assert store.coach_spent(db, "2026-11") == pytest.approx(2 * COST)
    assert c.get("/api/gym/coach").json()["spend"] == {"month": "2026-11", "usd": round(2 * COST, 2), "cap": None}
    cfg.coach_monthly_usd = 2.5 * COST
    f = ai(bad, bad)
    say(c, "再改一下")  # 第一次请求后就到上限：重出那次不发
    assert len(f.bodies) == 1
    r = say(c, "还想改")
    assert r["status"] == "cap" and len(f.bodies) == 1 and c.get("/api/gym/coach").json()["state"] == "cap"
    assert store.coach_spent(db, "2026-12") == 0


@pytest.mark.parametrize("cap, spent, status", [(None, 1000, "none"), (30, 30, "cap"), (30, 29, "none")])
def test_monthly_cap_is_optional(web, ai, tmp_path, cap, spent, status):
    c, cfg, db = web
    raw = {"schedule_json": "s.json", "courses_dir": ".", "db_path": "w.db", "vault_name": "V", **({} if cap is None else {"coach_monthly_usd": cap})}
    cfg.coach_monthly_usd = config.from_raw(raw).coach_monthly_usd
    with db:
        db.execute("INSERT INTO coach_spend(at, model, input, output, cache_read, cache_write, usd, outcome) VALUES('2026-11-02T09:00:00', 'm', 0, 0, 0, 0, ?, 'ok')", (spent,))
    f = ai(answer("听到了。"))
    assert say(c, "你好")["status"] == status and len(f.bodies) == (status != "cap")
    r = c.get("/api/gym/coach").json()
    assert r["state"] == ("cap" if status == "cap" else "ok") and r["spend"]["cap"] == cap
    assert r["spend"]["usd"] == pytest.approx(spent + COST * len(f.bodies), abs=.01)  # 不限也照记


def test_timeout_after_sending_is_charged_by_estimate(web, ai):
    c, _, db = web
    ai(httpx2.ReadTimeout("t", request=REQ), httpx2.ConnectTimeout("t", request=REQ))
    say(c, "一")
    once = store.coach_spent(db, "2026-11")
    assert once > coach.MAX_TOKENS * 20 / 1e6
    say(c, "二")  # 根本没连上的不算钱
    assert store.coach_spent(db, "2026-11") == once


# ---- 两句话同时来 ----
def test_two_at_once_queue_and_same_sentence_is_paid_once(web, ai):
    c, _, db = web
    p = nxt(c)
    a, b = ids(p)[:2]
    go, seen = threading.Event(), threading.Event()

    def slow(_):
        seen.set()
        go.wait(20)
        return answer("先去掉第一个。", today=session(p, lambda it: None if it["id"] == a else it))

    def second(req):
        assert "先去掉第一个" in req  # 看得到前一句改完的
        return answer(today=session(nxt(c), lambda it: None if it["id"] == b else it))

    f, out = ai(slow, second), {}
    ts = [threading.Thread(target=lambda k=k, t=t: out.update({k: say(c, t)})) for k, t in (("x", "去掉第一个"), ("y", "去掉第一个"), ("z", "再去掉一个"))]
    ts[0].start()
    assert seen.wait(20)
    assert c.get("/api/gym/coach").json()["busy"] and nxt(c) == p  # 想的时候别的接口不等它
    ts[1].start()
    threading.Event().wait(0.3)
    ts[2].start()
    threading.Event().wait(0.3)
    go.set()
    for t in ts:
        t.join(20)
    assert len(f.bodies) == 2 and out["x"] == out["y"]
    assert a not in ids(nxt(c)) and b not in ids(nxt(c))


# ---- 发出去的内容 ----
def test_request_body_has_nothing_private(web, ai):
    c, cfg, db = web
    for i in range(1, 8):
        daily(db, T - timedelta(days=i), "resting_hr", 53)
        daily(db, T - timedelta(days=i), "weight_kg", 93.7)
    daily(db, T, "resting_hr", 87)
    daily(db, T, "sleep_min", 425)
    daily(db, T, "active_kcal", 1234.5)
    cfg.vault_name = "Alex Doe"
    assert "rhr" in nxt(c)["tired"]["why"]
    f = ai(answer())
    say(c, "今天练什么")
    sent = f.bodies[0]
    for bad in ("93.7", "87", "53", "1234", "心率", "Alex", "体重", "身高", "年龄", "kcal", "热量", "状态差", "resting", KEY):
        assert bad not in sent.replace(coach.SYSTEM, ""), bad
    assert "7.1" in sent and "incline_db_press" in sent  # 睡眠时长和训练记录在
    req = json.loads(sent)
    assert req["model"] == "claude-opus-5-6" and req["output_config"]["format"]["type"] == "json_schema"
    assert "acute" in req["output_config"]["format"]["schema"]["properties"]["pain"]["items"]["enum"]  # 没有它 Claude 报不了急性伤
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"} and "thinking" not in req


def test_eval_script_runs_on_a_fake_claude(ai, tmp_path):
    """evals/gym_coach.py 本身能跑（真 Claude 由人来跑）：每个场景都能建库、出题、打印。"""
    from evals import gym_coach
    config.ENV_FILE.write_text(f"{coach.KEY}={KEY}\n", encoding="utf-8")
    assert len(gym_coach.CASES) == 10
    for name, (text, *_) in gym_coach.CASES.items():
        f = ai(answer("行，今天歇着。", today={"mode": "rest", "why": "你累了", "cardio_min": None, "minutes_max": None, "pairs": [], "notes": []}))
        out, usd = gym_coach.run_one(name)
        assert "教练（changed）：行，今天歇着。" in out and "，休息" in out and usd == pytest.approx(COST)
        assert text in json.loads(f.bodies[0])["messages"][0]["content"]


# ---- 复审第 1 轮（12-22）：先红后改 ----
def restart(ai, *answers):
    return ai(*(answers or [answer()]))


def sql(db, text, *args):
    with db:
        db.execute(text, args)


def sore(db, day=T):
    return {x["region"] for x in store.coach_pains(db, day)}


@pytest.mark.parametrize("mode,mins", [("rest", None), ("cardio", 25)])
def test_rest_tomorrow_ends_after_that_day(web, ai, mode, mins):
    """今天练完了说「明天歇一天」：只歇明天，后天照常。放在 later 里的也一样。"""
    c, cfg, db = web
    store.finish_one(db, store.log_session(db, T, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)]))
    assert nxt(c)["day"] == (T + timedelta(days=1)).isoformat()
    ai(answer(today=session(nxt(c), lambda it: None, mode=mode, cardio_min=mins)))
    say(c, "明天歇一天")
    assert plan.next_session(cfg, db, T + timedelta(days=1))["coach"]["mode"] == mode
    for n in (2, 3):
        p = plan.next_session(cfg, db, T + timedelta(days=n))
        assert p["pairs"] and "coach" not in p
        assert not any(d.get("coached") for d in p["week"]["days"] if d["day"] > (T + timedelta(days=1)).isoformat())


def test_later_day_is_the_one_on_the_week_strip(web, ai):
    """「周三 J4」和日历条同一天写的必须一样；告诉 AI 的日期也带上周几。"""
    c, *_ = web
    d4 = nxt(c, "d4")
    f = ai(answer(later=[{"kind": "d4", **session(d4, lambda it: None if it["id"] == ids(d4)[0] else it)}]))
    later = say(c, "后天别排那个")["card"]["later"][0]
    strip = {d["day"]: d["kind"] for d in nxt(c)["week"]["days"]}
    assert (later["day"], strip[later["day"]]) == ("2026-12-02", "d4")
    told = {x["第几天"]: x["日期"] for x in json.loads(json.loads(f.bodies[0])["messages"][-1]["content"].split("\n\n")[0])["后面几天"]}
    assert told["d4"] == "2026-12-02 周三"
    assert all(strip[v[:10]] == k for k, v in told.items() if v[:2] == "20")


def test_later_rest_ends_after_that_day(web, ai):
    c, cfg, db = web
    d3 = plan.next_session(cfg, db, T, "d3", preview=True)
    ai(answer(later=[{"kind": "d3", **session(d3, lambda it: None, mode="rest")}]))
    r = say(c, "明天歇一天")
    assert r["status"] == "changed" and r["card"]["later"][0]["mode"] == "rest"
    store.log_session(db, T, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)])
    assert plan.next_session(cfg, db, T + timedelta(days=1))["coach"]["mode"] == "rest"
    assert plan.next_session(cfg, db, T + timedelta(days=2))["pairs"]


def test_later_rest_needs_a_date(web, ai):
    """这周没排到的那天没有日期可歇：打回去，不存一个永远有效的休息。"""
    c, cfg, db = web
    cfg.schedule_json.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": {
        T.isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]}}}), encoding="utf-8")
    bad = answer(later=[{"kind": "d3", **session(nxt(c), lambda it: None, mode="rest")}])
    f = ai(bad, bad)
    assert say(c, "腿那天歇")["status"] == "blocked" and "没有日期" in f.bodies[1]
    assert db.execute("SELECT COUNT(*) FROM coach_edits").fetchone()[0] == 0


def test_finished_while_thinking_does_not_touch_next_day(web, ai):
    c, cfg, db = web
    p = nxt(c)
    a = ids(p)[0]
    start(db, a, 2)
    legs = plan.next_session(cfg, db, T + timedelta(days=1), "d3")

    def slow(_):
        store.finish(store.connect(cfg.db_path), T)  # 他在等的时候点了「结束训练」
        return answer("后面都拿掉了。", today=session(p, lambda it: {**it, "sets": 2} if it["id"] == a else None),
                      remember=[{"kind": "time", "text": "常常只练一半", "avoid": []}])

    f = ai(slow)
    r = say(c, "后面不做了")
    assert r["status"] == "blocked" and "这一节" in r["text"] and "后面都拿掉了" not in r["text"] and len(f.bodies) == 1
    assert db.execute("SELECT COUNT(*) FROM coach_edits").fetchone()[0] == 0
    assert plan.next_session(cfg, db, T + timedelta(days=1), "d3") == legs
    assert [m["text"] for m in store.coach_memory(db)] == ["常常只练一半"]  # 记住的照样记


@pytest.mark.parametrize("text", ["手麻已经好了", "胸闷好了", "膝盖的肿消了", "不怎么肿了", "上班上麻了", "手臂练麻了爽", "有点水肿", "眼睛哭肿了",
                                  "人麻了", "脸有点浮肿", "没那么麻了", "不太肿了"])
def test_words_that_are_not_acute(web, ai, text):
    c, _, db = web
    f = ai(answer("好。"))
    assert say(c, text)["text"] == "好。" and len(f.bodies) == 1 and sore(db) == set()


# 「刺疼」「胸痛」也是疼：点到名的部位一起记，只点「恢复」急性伤，那里还停着。多记一处只是多点一下
ALSO = {"膝盖刺疼": {"knee"}, "练完胸痛": {"chest"}}


@pytest.mark.parametrize("text", ["膝盖刺疼", "手指发麻", "手麻还没好", "膝盖肿了等好了再练", "练麻了，手指还麻着", "手上麻麻的", "早上麻得厉害"])
def test_words_that_are_acute(web, ai, text):
    c, _, db = web
    f = ai()
    assert say(c, text)["card"]["acute"] and f.bodies == [] and sore(db) == {"acute"} | ALSO.get(text, set())


def test_acute_can_be_cleared_by_button(web, ai):
    c, _, _ = web
    before = nxt(c)
    ai()
    say(c, "手指发麻")
    assert nxt(c)["pairs"] == []
    assert c.post("/api/gym/coach/heal", json={"region": "acute"}).status_code == 200
    assert nxt(c) == before


@pytest.mark.parametrize("text", ["肩膀好啦", "肩好了能练吗", "肩不疼了，能不能练", "没问题了", "完全没感觉了", "肩膀没有问题了"])
def test_more_ways_to_say_healed(web, ai, text):
    c, _, db = web
    ai(answer(pain=["shoulder"]), answer("好，放回来。", healed=["shoulder"]))
    say(c, "肩疼")
    assert say(c, text)["text"] == "好，放回来。" and sore(db) == set()


def test_minutes_left_count_only_what_is_left(web, ai):
    """练到一半说只剩 15 分钟：做过的和热身不算在里面。"""
    c, _, db = web
    p = nxt(c)
    a, b = ids(p)[:2]
    sql(db, "INSERT INTO sessions(day, kind, deload) VALUES(?, 'd2', 0)", T.isoformat())
    sid = store.last_session_id(db, T)
    did = {x["id"]: x["sets"] for x in items(p)[:-1]}
    with db:
        db.executemany("INSERT INTO sets VALUES(?,?,?,?,?,0)", [(sid, i, n, 40, 10) for i, k in did.items() for n in range(1, k + 1)])
    p = nxt(c)
    assert p["minutes"] > 30
    f = ai(answer("最后这个做完就走。", today=session(p, minutes_max=15)))
    r = say(c, "只剩 15 分钟")
    assert r["status"] != "blocked" and r["text"] == "最后这个做完就走。" and len(f.bodies) == 1
    more = [one(next(i for i in EX if i not in ids(p) and EX[i].lower), sets=3)]
    ai(*[answer(today=session(p, pairs=session(p)["pairs"] + more, minutes_max=15))] * 2)
    assert "他只有 15 分钟" in " ".join(say(c, "只剩 15 分钟")["card"]["blocked"])


@pytest.mark.parametrize("way", ["feedback", "about"])
def test_forgotten_words_stay_hidden_after_days(web, ai, way):
    c, cfg, db = web
    day = (T - timedelta(days=3)).isoformat()
    f = ai(answer(remember=[{"kind": "dislike", "text": "讨厌腿屈伸", "avoid": ["leg_extension"]}]), answer(), answer())
    if way == "feedback":
        c.post("/api/gym/feedback", json={"day": day, "note": "腿屈伸我真的很烦"})
    else:
        say(c, "腿屈伸我真的很烦", about=day)
    say(c, "第二句")
    assert "腿屈伸我真的很烦" in f.bodies[1]  # 没忘掉之前照常带着
    c.post("/api/gym/coach/forget", json={"id": store.coach_memory(db)[0]["id"]})
    with time_machine.travel(T + timedelta(days=3), tick=False):
        say(c, "过了三天")
    assert "腿屈伸我真的很烦" not in f.bodies[2] and "讨厌腿屈伸" not in f.bodies[2]


def test_plan_load_with_narrower_reps_is_still_capped(web, ai):
    """大重量一次能加两档：AI 只改次数、load 写 plan，也不能超过上次加一档。"""
    c, cfg, db = web
    for back in (12, 10):
        store.log_session(db, T - timedelta(days=back), "d5", False, [SetLog("smith_squat", i, 110, 8, False) for i in (1, 2, 3)])
    d3 = plan.next_session(cfg, db, T, "d3", preview=True)
    assert next(x["weight"] for x in items(d3) if x["id"] == "smith_squat") == 110
    ai(answer(later=[{"kind": "d3", **session(d3, setto("smith_squat", rep_low=6, rep_high=8))}]))
    say(c, "深蹲次数少一点")
    got = next(x for x in items(plan.next_session(cfg, db, T, "d3", preview=True)) if x["id"] == "smith_squat")
    assert [got["rep_low"], got["rep_high"], got["weight"]] == [6, 8, 115]


@pytest.mark.parametrize("text,region", [("膝盖疼", "knee"), ("肩膀有点疼", "shoulder"), ("手腕扭了", "wrist"), ("腰疼", "lower_back"),
                                         ("手肘疼", "elbow"), ("脚踝扭到了", "ankle"), ("小腿拉伤了", "calves"), ("下背疼", "lower_back"),
                                         ("腿疼", "unknown"), ("背疼", "unknown"), ("手臂疼", "unknown"), ("有点疼", "unknown")])
def test_pain_is_recorded_without_ai(web, ai, monkeypatch, text, region):
    c, cfg, db = web
    ai()
    monkeypatch.setattr(coach, "_key", lambda: None)
    r = say(c, text)
    assert sore(db) == {region} and r["status"] == "no_key" and "照常能练" not in r["text"]
    v = c.get("/api/gym/coach").json()["messages"]
    assert [m["who"] for m in v] == ["me", "coach"] and v[0]["text"] == text and v[1]["text"] == r["text"]
    if region == "unknown":
        assert "哪里" in r["text"] and sore(db, T + timedelta(days=1)) == set()
    else:
        zh, muscles = rules.REGIONS[region]
        assert zh in r["text"] and "拿掉" in r["text"] and not touches(nxt(c, "d3"), set(muscles))


def test_pain_said_offline_reaches_claude_later(web, ai):
    c, _, db = web
    f = ai(httpx2.ConnectError("t", request=REQ), answer("膝盖先歇着。"))
    assert say(c, "膝盖疼")["status"] == "offline"
    say(c, "那今天练什么")
    assert "膝盖疼" in f.bodies[1] and "没连上" in f.bodies[1]


def test_pain_ai_forgot_to_label_is_recorded(web, ai):
    c, _, db = web
    ai(answer("行，慢慢来。"), answer("行。"), answer("行。", pain=["wrist"]))
    r = say(c, "膝盖疼")
    assert sore(db) == {"knee"} and "膝盖" in r["text"] and "哪里" not in r["text"]
    sql(db, "DELETE FROM coach_pain")
    r = say(c, "腿和肩都疼")
    assert sore(db) == {"shoulder", "unknown"} and "哪里" in r["text"]
    sql(db, "DELETE FROM coach_pain")
    say(c, "肩推的时候手腕疼")
    assert sore(db) == {"wrist"}  # AI 标了其中一个：听它的


@pytest.mark.parametrize("bad", [(500, "api_error"), httpx2.ConnectError("t", request=REQ), RuntimeError("坏了")])
def test_feedback_note_failure_is_visible(web, ai, monkeypatch, bad):
    c, _, db = web
    ai(bad)
    real = coach.say
    if isinstance(bad, RuntimeError):
        monkeypatch.setattr(coach, "say", lambda *a, **k: (_ for _ in ()).throw(bad))
    day = (T - timedelta(days=3)).isoformat()
    assert c.post("/api/gym/feedback", json={"day": day, "note": "今天状态不错"}).status_code == 200
    m = c.get("/api/gym/coach").json()["messages"][-1]
    assert m["who"] == "note" and m["text"] == "反馈存好了，教练这次没连上"
    monkeypatch.setattr(coach, "say", real)
    f = restart(ai)
    say(c, "第二句")
    assert len(f.bodies) == 1 and "反馈存好了" not in f.bodies[0]


def test_edited_only_counts_live_changes(web, ai):
    c, cfg, db = web
    edit_d3(c, cfg, db, ai)
    edited = lambda: c.get("/api/gym/coach").json()["edited"]  # noqa: E731
    assert edited()
    store.finish_one(db, store.log_session(db, T, "d3", False, [SetLog("leg_press", 1, 40, 10, False)]))
    assert not edited()  # 那天练完，改动用掉了


def test_edited_ends_with_the_rest_day_and_finished_session(web, ai):
    c, cfg, db = web
    ai(answer(today=session(nxt(c), no_cable)))
    say(c, "不想碰绳索")
    a = ids(nxt(c))[0]
    assert c.get("/api/gym/coach").json()["edited"]
    start(db, a, 1)
    assert c.get("/api/gym/coach").json()["edited"]
    store.finish(db, T)
    assert not c.get("/api/gym/coach").json()["edited"]
    ai(answer(today=session(nxt(c), lambda it: None, mode="rest")))
    say(c, "明天歇一天")
    assert c.get("/api/gym/coach").json()["edited"]
    with time_machine.travel(T + timedelta(days=2), tick=False):
        assert not c.get("/api/gym/coach").json()["edited"]


def test_healing_brings_back_moves_left_out_by_edits_made_in_pain(web, ai):
    c, _, db = web
    before = nxt(c)
    ai(answer(pain=["shoulder"]), lambda _: answer(today=session(nxt(c))))
    say(c, "肩疼")
    say(c, "就这样练")
    assert nxt(c)["coach"]["edited"] and not touches(nxt(c), SHOULDER)
    c.post("/api/gym/coach/heal", json={"region": "shoulder"})
    assert ids(nxt(c)) == ids(before)


def test_healing_keeps_edits_that_pain_did_not_touch(web, ai):
    c, _, db = web
    a = ids(nxt(c))[0]
    sql(db, "INSERT INTO coach_pain(day, region) VALUES(?, 'knee')", T.isoformat())
    ai(lambda _: answer(today=session(nxt(c), lambda it: None if it["id"] == a else it)))
    say(c, "少一个")
    c.post("/api/gym/coach/heal", json={"region": "knee"})
    assert nxt(c)["coach"]["edited"] and a not in ids(nxt(c))


def test_undo_is_numbered(web, ai):
    c, _, _ = web
    before = nxt(c)
    a, b = ids(before)[:2]
    ai(*[lambda _, x=x: answer(today=session(nxt(c), lambda it: None if it["id"] == x else it)) for x in (a, b)])
    say(c, "少一个")
    first = c.post("/api/gym/coach/reset", json={}).json()
    say(c, "少另一个")
    n = c.post("/api/gym/coach/reset", json={}).json()["undo"]
    assert n != first["undo"] and nxt(c) == before
    for _ in range(2):  # 连点两下
        c.post("/api/gym/coach/reset", json={"undo": n})
        assert b not in ids(nxt(c)) and a in ids(nxt(c))
    assert [m["who"] for m in c.get("/api/gym/coach").json()["messages"]].count("note") == 1
    assert c.post("/api/gym/coach/reset", json={}).json()["undo"] and nxt(c) == before


def test_blocked_reply_tells_what_did_change(web, ai):
    c, _, _ = web
    p = nxt(c)
    ai(*[answer(pain=["shoulder"], today=session(p))] * 2)
    r = say(c, "肩疼，照练")
    assert r["status"] == "blocked" and r["card"]["changed"] and "计划我没动" not in r["text"] and "肩" in r["text"] and "拿掉" in r["text"]


def test_default_day_follows_todays_dated_change(web, ai):
    """网页点「换一天练」以后改的计划：MCP 和别的设备默认就看那一天。"""
    c, _, _ = web
    assert nxt(c)["kind"] == "d2"
    p = nxt(c, "d4")
    a = ids(p)[0]
    ai(answer(today=session(p, lambda it: None if it["id"] == a else it)))
    say(c, "少一个", kind="d4")
    now = nxt(c)
    assert now["kind"] == "d4" and a not in ids(now) and mcp_server.gym_overview()["next"] == now
    assert nxt(c, "d2")["kind"] == "d2"
    c.post("/api/gym/coach/reset", json={})
    assert nxt(c)["kind"] == "d2"


def test_does_not_ask_twice_and_soreness_is_not_pain(web, ai):
    c, _, db = web
    ai(answer("哪里疼？", question=True), answer("好。"), answer("好。"))
    assert say(c, "有点疼")["text"] == "哪里疼？"
    sql(db, "DELETE FROM coach_pain")
    assert say(c, "腿酸痛")["text"] == "好。" and say(c, "浑身酸疼")["text"] == "好。" and sore(db) == set()


def test_context_has_time_rule_dropped_sets_reset_and_pain_day(web, ai):
    c, _, db = web
    p = nxt(c)
    x = items(p)[0]
    f = ai(answer(pain=["shoulder"], today=session(p, lambda it: None if it["id"] == x["id"] or SHOULDER & {
        EX[it["id"]].primary, *EX[it["id"]].secondary} else it)), answer(), answer())
    say(c, "肩疼，第一个也不要")
    say(c, "第二句")

    def data(i):
        return json.loads(json.loads(f.bodies[i])["messages"][0]["content"].split("\n\n他现在说")[0])
    d = data(1)
    assert "2.5" in d["限制"]["时长怎么算"] and "3.5" in d["限制"]["时长怎么算"]
    was = next(ch for ch in d["这一节"]["相对原计划的改动"] if ch["id"] == x["id"])["was"]
    assert was == {"sets": x["sets"], "reps": [x["rep_low"], x["rep_high"]]}
    assert d["还没好的疼"] == [{"哪里": "肩", "从哪天": T.isoformat()}]
    c.post("/api/gym/coach/reset", json={})
    say(c, "第三句")
    assert any("回到原计划" in m["说"] and m["谁"] == "他" for m in data(2)["刚才的对话"])


def test_forget_then_remember_same_words(web, ai):
    c, _, db = web
    ai(answer(remember=[{"kind": "dislike", "text": "讨厌腿屈伸", "avoid": []}]),
       lambda _: answer(forget=[c.get("/api/gym/coach").json()["memory"][0]["id"]], remember=[{"kind": "dislike", "text": "讨厌腿屈伸", "avoid": ["leg_extension"]}]))
    say(c, "一")
    say(c, "二")
    assert [(m["text"], m["avoid"]) for m in store.coach_memory(db)] == [("讨厌腿屈伸", ["leg_extension"])]


@pytest.mark.parametrize("err", [httpx2.ReadError, httpx2.RemoteProtocolError])
def test_cut_after_sending_is_charged(web, ai, err):
    c, _, db = web
    ai(err("t", request=REQ))
    assert say(c, "一")["status"] == "offline"
    assert store.coach_spent(db, "2026-11") > coach.MAX_TOKENS * 20 / 1e6


@pytest.mark.parametrize("code,kind", [(400, "invalid_request_error"), (404, "not_found_error"), (413, "request_too_large")])
def test_broken_request_is_not_called_busy(web, ai, code, kind):
    c, _, db = web
    ai((code, kind))
    r = say(c, "今天累")
    assert r["status"] == "error" and "教练这边出错了，要修" in r["text"] and "忙" not in r["text"]
    assert store.coach_spent(db, "2026-11") == 0 and c.get("/api/gym/coach").json()["state"] == "ok"


# ---- 第 2 轮复审 ----
@pytest.mark.parametrize("text", ["胸有点闷", "胸很闷", "头晕", "头有点晕", "练完有点晕", "眼前发黑", "眼前一黑", "手没知觉了", "手指没有知觉", "膝盖咔一声",
                                  "肩膀啪的一声", "膝盖响了一声", "差点没晕倒", "脚没什么知觉", "练完胸痛"])
def test_more_words_that_are_acute(web, ai, text):  # 「练完胸痛」分不清是肌肉还是心脏：宁可停
    test_words_that_are_acute(web, ai, text)


@pytest.mark.parametrize("text", ["胸不闷", "头不晕", "没有头晕", "眼前没发黑", "没有眼前发黑", "头晕好了", "没有觉得胸闷", "手不发麻了", "手不再麻了",
                                  "没有那么肿了", "手臂泵得肿了一圈", "手机响了一声", "看得有点晕"])
def test_more_words_that_are_not_acute(web, ai, text):
    test_words_that_are_not_acute(web, ai, text)


@pytest.mark.parametrize("text,region", [("崴脚了", "ankle"), ("脚崴了", "ankle"), ("闪到腰了", "lower_back"), ("腰闪了一下", "lower_back"),
                                         ("大腿后侧拉伤", "hamstrings"), ("腘绳肌疼", "hamstrings"), ("大腿前侧疼", "quads"), ("股二头疼", "hamstrings")])
def test_more_ways_to_say_pain(web, ai, monkeypatch, text, region):
    test_pain_is_recorded_without_ai(web, ai, monkeypatch, text, region)


@pytest.mark.parametrize("text", ["没崴脚", "灯闪了一下"])
def test_twist_words_that_are_not_pain(web, ai, text):
    test_words_that_are_not_pain(web, ai, text)


SUN = T + timedelta(days=6)


def next_week(cfg, *days):
    d = json.loads(cfg.schedule_json.read_text(encoding="utf-8"))
    d["days"] |= {(T + timedelta(days=n)).isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]} for n in days}
    cfg.schedule_json.write_text(json.dumps(d), encoding="utf-8")


@pytest.mark.parametrize("mode,mins", [("rest", None), ("cardio", 25)])
@pytest.mark.parametrize("gap", [0, 1])
def test_rest_said_on_sunday_lands_on_the_next_training_day(web, ai, mode, mins, gap):
    """周日练完说「明天歇一天」：下周第一个训练日真的歇，再下一天自动恢复。"""
    c, cfg, db = web
    next_week(cfg, *range(7 + gap, 14))
    first = SUN + timedelta(days=1 + gap)
    with time_machine.travel(SUN, tick=False):
        store.finish_one(db, store.log_session(db, SUN, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)]))
        assert nxt(c)["day"] is None
        f = ai(lambda _: answer(today=session(nxt(c, nxt(c)["rotation"]["next"]), lambda it: None, mode=mode, cardio_min=mins)))
        r = say(c, "明天歇一天")
        assert r["status"] == "changed" and r["card"]["mode"] == mode and r["card"]["day"] == first.isoformat()
        assert f'\\"日期\\": \\"{first}' in f.bodies[0]  # 告诉 AI 的也是真正那一天
    assert plan.next_session(cfg, db, first)["coach"]["mode"] == mode
    p = plan.next_session(cfg, db, first + timedelta(days=1))
    assert p["pairs"] and "coach" not in p


def test_later_rest_said_on_sunday_uses_next_weeks_dates(web, ai):
    c, cfg, db = web
    next_week(cfg, *range(7, 14))
    with time_machine.travel(SUN, tick=False):
        store.finish_one(db, store.log_session(db, SUN, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)]))
        strip = plan.next_session(cfg, db, SUN + timedelta(days=1))["week"]["days"]
        kind = strip[1]["kind"]
        ai(answer(later=[{"kind": kind, **session(nxt(c, kind), lambda it: None, mode="rest")}]))
        r = say(c, "周二歇")
    assert r["status"] == "changed" and r["card"]["later"][0]["day"] == strip[1]["day"]


def test_rest_with_no_date_anywhere_says_so(web, ai):
    """下周的日程也还没有：不能说改好了，也不用再花钱重出一次。"""
    c, cfg, db = web
    with time_machine.travel(SUN, tick=False):
        store.finish_one(db, store.log_session(db, SUN, "d2", False, [SetLog("lat_pulldown", 1, 40, 10, False)]))
        f = ai(lambda _: answer("改好了。", today=session(nxt(c, "d3"), lambda it: None, mode="rest")))
        r = say(c, "明天歇一天")
    assert r["status"] == "blocked" and "没有要练的日子" in r["text"] and "改好了" not in r["text"] and len(f.bodies) == 1
    assert db.execute("SELECT COUNT(*) FROM coach_edits").fetchone()[0] == 0


HATE = [{"kind": "dislike", "text": "讨厌腿屈伸", "avoid": ["leg_extension"]}]


def forget_all(c, db):
    for m in store.coach_memory(db):
        assert c.post("/api/gym/coach/forget", json={"id": m["id"]}).status_code == 200


def test_forgotten_talk_is_not_sent(web, ai):
    """a：记住以后几轮里的复述，点了「忘掉」也不再发；忘掉以后说的照常发，撤销了就都回来。"""
    c, _, db = web
    f = ai(answer("记住了。", remember=HATE), answer("知道你烦腿屈伸，换成腿举。"), answer("嗯。"), answer("好。"), answer("好。"))
    say(c, "腿屈伸我讨厌")
    say(c, "对，腿屈伸膝盖难受")
    c.post("/api/gym/feedback", json={"day": (T - timedelta(days=3)).isoformat(), "note": "那天腿屈伸做得很烦"})
    mid = store.coach_memory(db)[0]["id"]
    forget_all(c, db)
    said = lambda i: json.loads(json.loads(f.bodies[i])["messages"][0]["content"].split("\n\n他现在说")[0])  # noqa: E731
    say(c, "忘掉以后第一句")
    text = json.dumps({k: v for k, v in said(3).items() if k in ("刚才的对话", "记得的", "最近几次训练")}, ensure_ascii=False)
    assert "腿屈伸" not in text and "leg_extension" not in text
    assert "膝盖难受" in f.bodies[1] and not [w for w in ("讨厌腿屈伸", "腿屈伸我讨厌", "膝盖难受", "知道你烦", "很烦") if w in f.bodies[3]]  # 整个请求体
    c.post("/api/gym/coach/forget", json={"id": mid, "undo": True})
    say(c, "第二句")
    assert "知道你烦腿屈伸" in f.bodies[4] and "忘掉以后第一句" in f.bodies[4]


def test_forgotten_reason_leaves_the_plan_too(web, ai):
    """b：这段时间存的改动还管用，但原因里提到的不再带出去（gym_overview 会进工作台的 Claude 对话）。"""
    c, _, db = web
    p = nxt(c)
    a = ids(p)[0]
    ai(answer("记住了。", remember=HATE, today=session(p, lambda it: None if it["id"] == a else it, why="你烦腿屈伸", notes=[{"id": a, "why": "烦腿屈伸"}])))
    say(c, "腿屈伸我讨厌")
    assert "烦腿屈伸" in json.dumps(mcp_server.gym_overview(), ensure_ascii=False)
    mid = store.coach_memory(db)[0]["id"]
    forget_all(c, db)
    now = mcp_server.gym_overview()
    assert "烦腿屈伸" not in json.dumps(now, ensure_ascii=False) and a not in ids(now["next"]) and now["next"]["coach"]["edited"]
    c.post("/api/gym/coach/forget", json={"id": mid, "undo": True})
    assert "烦腿屈伸" in json.dumps(mcp_server.gym_overview(), ensure_ascii=False)
    # 他自己说不讨厌了：这一轮新写的原因留着
    ai(answer("好，不记了。", forget=[mid], today=session(nxt(c), why="新的原因")))
    say(c, "腿屈伸又可以了")
    assert nxt(c)["coach"]["why"] == "新的原因"


def test_forgotten_while_thinking_is_not_sent_again(web, ai):
    """c：等回话的时候点了忘掉：重出那次、和之后几句，都不带那条。"""
    c, cfg, db = web
    p = nxt(c)
    ai(answer("记住了。", remember=HATE))
    say(c, "腿屈伸我讨厌")
    over = answer("知道你讨厌腿屈伸。", today=session(p, lambda it: {**it, "sets": 9}, why="讨厌腿屈伸"))

    def slow(_):
        forget_all(c, store.connect(cfg.db_path))
        return over

    f = ai(slow, answer("还是那句，讨厌腿屈伸。", today=session(p, no_cable, why="讨厌腿屈伸")), answer("好。"))
    say(c, "今天多来点")
    assert "讨厌腿屈伸" in f.bodies[0] and "讨厌腿屈伸" not in f.bodies[1] and "没通过" in f.bodies[1]
    say(c, "再说一句")
    assert "讨厌腿屈伸" not in f.bodies[2] and "讨厌腿屈伸" not in json.dumps(mcp_server.gym_overview(), ensure_ascii=False)


def test_blocked_reply_says_what_came_back(web, ai):
    """没改成但动作放回来了：说「放回来了」，不说「拿掉了」；两样都有就都说。"""
    c, _, db = web
    p = nxt(c)
    a, big = ids(p)[0], session(p, lambda it: {**it, "sets": 9})
    ai(answer(pain=["shoulder"]))
    say(c, "肩疼")
    ai(*[answer(healed=["shoulder"], today=big)] * 2)
    r = say(c, "肩好了，给我加到 9 组")
    assert r["status"] == "blocked" and "放回来" in r["text"] and "拿掉" not in r["text"] and ids(nxt(c)) == ids(p)

    hate = [{"kind": "dislike", "text": "讨厌第一个", "avoid": [a]}]
    ai(*[answer(remember=hate, today=big)] * 2)
    r = say(c, "第一个我讨厌，其他加到 9 组")
    assert "拿掉" in r["text"] and "放回来" not in r["text"] and a not in ids(nxt(c))
    mid = store.coach_memory(db)[0]["id"]
    ai(*[answer(forget=[mid], today=big)] * 2)
    r = say(c, "第一个又可以了，都加到 9 组")
    assert "放回来" in r["text"] and "拿掉" not in r["text"] and a in ids(nxt(c))

    ai(answer(pain=["shoulder"]))
    say(c, "肩疼")
    ai(*[answer(healed=["shoulder"], remember=hate, today=big)] * 2)
    r = say(c, "肩好了，第一个我讨厌，都加到 9 组")
    assert "放回来" in r["text"] and "拿掉" in r["text"]


def test_never_says_train_as_planned_while_acute(web, ai, monkeypatch):
    c, _, _ = web
    ai()
    say(c, "手指发麻")
    monkeypatch.setattr(coach, "_key", lambda: None)
    r = say(c, "那我今天怎么办")
    assert r["status"] == "no_key" and "照常能练" not in r["text"] and "先别练" in r["text"]
    assert "照常能练" not in c.get("/api/gym/coach").json()["text"]


@pytest.mark.parametrize("text", ["肩还没恢复", "今天能练吗", "肩好了吗", "还没完全恢复", "肩这样不能练"])
def test_words_that_do_not_mean_healed(web, ai, text):
    c, _, db = web
    ai(answer(pain=["shoulder"]), *[answer("放回来了。", healed=["shoulder"])] * 2)
    say(c, "肩疼")
    assert say(c, text)["status"] == "blocked" and sore(db) == {"shoulder"}


def test_overhead_triceps_moves_count_as_shoulder(web, ai):
    c, _, _ = web
    over = {"overhead_db_extension", "overhead_cable_extension"}
    assert all("front_delts" in EX[i].secondary for i in over)
    kinds = [k for k in ("d1", "d2", "d3", "d4", "d5") if over & set(ids(nxt(c, k)))]
    assert kinds
    p = nxt(c)
    ai(answer("肩先歇着。", pain=["shoulder"]), *[answer(today=session(p, lambda it: {**it, "id": "overhead_db_extension"} if it["id"] == ids(p)[0] else it))] * 2)
    say(c, "肩疼")
    assert not [k for k in kinds if over & {y["id"] for x in items(nxt(c, k)) for y in (x, *x["alts"])}]  # 备选里也没有
    assert say(c, "加个过头臂屈伸")["status"] == "blocked" and not over & set(ids(nxt(c)))


# ---- 第 3 轮复审 ----
@pytest.mark.parametrize("text", ["差点晕过去", "站起来就晕", "晕了一下", "眼前一片黑", "眼前一片漆黑", "胸感觉有点闷", "差点儿没晕倒", "差一点没晕倒", "差一点儿没晕倒", "手没感觉了",
                                  "腿举的时候膝盖啪的一声"])
def test_faint_and_numb_words_are_acute(web, ai, text):
    test_words_that_are_acute(web, ai, text)


# 「背景音乐响了一下」「腿举的时候砝码啪的一声」「没有头晕胸闷」「没有头晕、胸闷」会停练，不用改：主人定的「拿不准就停」，误停只是多点一下恢复
@pytest.mark.parametrize("text", ["我坐车就晕", "今天练腿没感觉"])
def test_daily_words_are_not_acute(web, ai, text):
    test_words_that_are_not_acute(web, ai, text)


def test_leaving_is_not_pain(web, ai):
    test_words_that_are_not_pain(web, ai, "我先闪了")


@pytest.mark.parametrize("text", ["我闪到腰了", "我闪了一下腰"])
def test_strained_back_is_still_pain(web, ai, monkeypatch, text):
    test_pain_is_recorded_without_ai(web, ai, monkeypatch, text, "lower_back")


def test_numb_hand_is_not_healed(web, ai):
    c, _, db = web
    f = ai(answer(pain=["shoulder"]), answer("放回来了。", healed=["shoulder"]))
    say(c, "肩疼")
    assert say(c, "手没感觉了")["card"]["acute"] and sore(db) == {"shoulder", "acute"} and len(f.bodies) == 1


def test_acute_labelled_by_claude_stops_everything(web, ai):
    """正则没认出来、Claude 标了 acute：和正则认出来的走同一条路，它给的改动不用，今天和之后都停，说好了才放开。"""
    c, cfg, db = web
    before, text = nxt(c), "蹲起来人飘了，得扶着墙"
    f = ai(answer("那就轻点练。", pain=["acute"], today=session(before), later=[{"kind": "d3", **session(nxt(c, "d3"))}]))
    r = say(c, text)
    assert not coach.ACUTE.search(text) and len(f.bodies) == 1 and sore(db) == {"acute"}
    assert r["status"] == "changed" and r["text"] == plan.ACUTE_WHY and r["card"]["acute"]
    for d in (T, T + timedelta(days=1), T + timedelta(days=6)):
        p = plan.next_session(cfg, db, d)
        assert p["pairs"] == [] and p["coach"]["mode"] == "rest" and p["coach"]["acute"]
    assert all(nxt(c, k)["pairs"] == [] for k in ("d1", "d2", "d3", "d4", "d5"))
    c.post("/api/gym/coach/reset", json={})
    assert nxt(c)["pairs"] == []
    ai(answer("好。", healed=["acute"]))
    say(c, "已经好了")
    assert ids(nxt(c)) == ids(before)


def test_forgotten_while_first_answer_is_broken(web, ai):
    """等回话的时候点了忘掉，这次回来的又是坏的：重发的那份里也没有。"""
    c, cfg, _ = web
    ai(answer("记住了。", remember=HATE))
    say(c, "腿屈伸我讨厌")

    def slow(_):
        forget_all(c, store.connect(cfg.db_path))
        return "end_turn", "{坏的"

    f = ai(slow, answer("好。"))
    assert say(c, "今天练什么")["text"] == "好。" and len(f.bodies) == 2
    assert "讨厌腿屈伸" in f.bodies[0] and not [w for w in ("讨厌腿屈伸", "腿屈伸我讨厌") if w in f.bodies[1]]


def test_forgetting_keeps_pain_and_stop(web, ai):
    c, _, db = web
    ai(answer("记住了，肩先歇着。", remember=HATE, pain=["shoulder"]))
    say(c, "腿屈伸我讨厌，肩也疼")
    say(c, "手指发麻")
    forget_all(c, db)
    assert sore(db) == {"shoulder", "acute"} and nxt(c)["pairs"] == []
    c.post("/api/gym/coach/heal", json={"region": "acute"})
    assert sore(db) == {"shoulder"} and nxt(c)["pairs"] and not touches(nxt(c), SHOULDER)


def test_only_dislike_takes_moves_out(web, ai):
    """不是「讨厌」的备注带了动作：没拿掉，就不说拿掉了，也不告诉 Claude 不排。"""
    c, _, db = web
    p = nxt(c)
    a = ids(p)[0]
    ai(*[answer(remember=[{"kind": "like", "text": "喜欢第一个", "avoid": [a]}], today=session(p, lambda it: {**it, "sets": 9}))] * 2)
    r = say(c, "第一个我喜欢，都加到 9 组")
    assert r["status"] == "blocked" and "拿掉" not in r["text"] and a in ids(nxt(c)) and store.coach_memory(db)[0]["avoid"] == []


# ---- 第 4 轮：拿不准就先停练（主人定的） ----
MUST_STOP = """手发麻 胸口闷 膝盖肿了 肩膀刺痛 胸闷 胸口有点疼 喘不上气 膝盖刺疼 手指发麻 手麻还没好 膝盖肿了等好了再练 练麻了，手指还麻着 手上麻麻的 早上麻得厉害
胸有点闷 胸很闷 头晕 头有点晕 练完有点晕 练得有点晕 看手机看得头晕 眼前发黑 眼前一黑 手没知觉了 手指没有知觉 脚没什么知觉 膝盖咔一声 肩膀啪的一声 膝盖响了一声 差点没晕倒 练完胸痛
差点晕过去 站起来就晕 晕了一下 眼前一片黑 眼前一片漆黑 胸感觉有点闷 差点儿没晕倒 差一点没晕倒 差一点儿没晕倒 手没感觉了 腿举的时候膝盖啪的一声
肩推的时候啪的一声，胳膊抬不起来了 腿举的时候啪的一声 胸不闷头晕 头不晕手麻 头晕，膝盖也疼""".split()


def test_every_named_warning_sign_stops(web, ai):
    """复审里点过名的都在这：给 ACUTE、_FINE、_GONE 加排除，漏掉哪句这里就红。"""
    c, _, db = web
    missed = []
    for text in MUST_STOP:
        ai(answer("好。"))
        say(c, text)
        if "acute" not in sore(db) or nxt(c)["pairs"]:
            missed.append(text)
        db.execute("DELETE FROM coach_pain")
        db.commit()
    assert missed == []


def off_plan(c, regions):
    """牵涉到这些部位的动作，五节里都不排。"""
    muscles = {m for r in regions for m in rules.REGIONS[r][1]}
    return not any(touches(nxt(c, f"d{n}"), muscles) for n in range(1, 6))


@pytest.mark.parametrize("text,named", [
    ("头晕，膝盖也疼", {"knee"}), ("头晕膝盖也疼", {"knee"}), ("头晕和膝盖疼", {"knee"}), ("手麻肩膀也疼", {"shoulder"}),
    ("胸闷，左肩、右膝都疼", {"chest", "shoulder", "knee"}), ("胸闷 肩膀 膝盖都疼", {"chest", "shoulder", "knee"}),
    ("胸口和膝盖都疼", {"chest", "knee"}), ("肩和胸口都疼", {"chest", "shoulder"}), ("膝盖刺疼", {"knee"}), ("胸口疼", {"chest"}),
    ("头晕，膝盖疼已经好了", set()), ("头晕，肩疼，膝盖好了", {"shoulder"}),
    ("头晕，肩好了膝盖疼", {"shoulder", "knee"}), ("头晕，肩疼，好了吗", {"shoulder"})])
def test_other_pain_in_an_acute_sentence_is_kept(web, ai, text, named):
    """点「恢复」只放开急性伤：同一句里点到名的部位照样停着。"""
    c, _, db = web
    f = ai()
    assert say(c, text)["card"]["acute"] and f.bodies == [] and sore(db) == {"acute"} | named and nxt(c)["pairs"] == []
    c.post("/api/gym/coach/heal", json={"region": "acute"})
    assert sore(db) == named and off_plan(c, named) and any(nxt(c, f"d{n}")["pairs"] for n in range(1, 6))


@pytest.mark.parametrize("text,named", [("左肩、右膝都疼", {"shoulder", "knee"}), ("肩膀 膝盖都疼", {"shoulder", "knee"}), ("膝盖疼已经好了", set()),
                                        ("肩疼，膝盖好了", {"shoulder"}), ("肩好了膝盖疼", {"shoulder", "knee"}), ("肩疼，好了吗", {"shoulder"})])
def test_all_named_pain_is_kept_offline(web, ai, monkeypatch, text, named):
    c, _, db = web
    ai()
    monkeypatch.setattr(coach, "_key", lambda: None)
    assert say(c, text)["status"] == "no_key" and sore(db) == named and off_plan(c, named)


def test_acute_asks_where_only_when_he_said_pain(web, ai):
    c, _, db = web
    ai()
    assert say(c, "头晕，腿也疼")["text"] == plan.ACUTE_WHY + "你说有地方疼，具体是哪里？我先不给你加重量和组数。"
    assert sore(db) == {"acute", "unknown"}
    sql(db, "DELETE FROM coach_pain")
    coach._last = None
    assert say(c, "练腿的时候头晕")["text"] == plan.ACUTE_WHY and sore(db) == {"acute"}


@pytest.mark.parametrize("mode,mins,text", [("rest", None, "头晕"), ("rest", None, "今天不练了"), ("cardio", 25, "改成走路")])
def test_weekly_cap_never_blocks_stopping(web, ai, mode, mins, text):
    """多做了一组、背这周已经超 20 组：停下来不加组，不能因为超量退回原计划接着练。"""
    c, _, db = web
    for i in range(5, 17):
        store.log_session(db, T - timedelta(days=i), "d5", False, [SetLog("one_arm_db_row", n, 20, 10, False) for n in range(1, 7)])
    p, did = nxt(c), {}
    for x in items(p)[:4]:  # 背和后束都做完，头一项多做一组
        did[x["id"]] = x["sets"] + (not did)
    store.log_session(db, T, "d2", False, [SetLog(i, n + 1, 40, 10, False) for i, k in did.items() for n in range(k)])
    ai(answer("好。", today=session(p, mode=mode, cardio_min=mins, pairs=[])))
    assert say(c, text)["status"] == "changed"
    p = nxt(c)
    assert p["coach"]["mode"] == mode and p["coach"]["acute"] == (text == "头晕") and {x["id"]: x["sets"] for x in items(p)} == did


@pytest.mark.parametrize("text", ["手不发麻了", "手不再麻了", "手不再发麻了"])
def test_no_longer_numb_means_healed(web, ai, text):
    c, _, db = web
    before = nxt(c)
    ai(answer("好。", healed=["acute"]))
    say(c, "手指发麻")
    assert say(c, text)["text"] == "好。" and sore(db) == set() and nxt(c) == before


def test_prompt_says_when_in_doubt_stop():
    line = next(x for x in coach.SYSTEM.splitlines() if "标 acute" in x)
    assert "关节响了一声" in line and "拿不准就标 acute" in line and "照旧标部位" in line
    assert "pain 只看他现在这句" in coach.SYSTEM and "「还没好的疼」里没有急性伤，就是已经好了" in coach.SYSTEM


# ---- 点部位就先停：认字总有漏的说法，点的不会漏（主人定的） ----
PLACES = [r for r in rules.REGIONS if r != "other"]


def tap(c, region):
    return c.post("/api/gym/coach/pain", json={"region": region}).status_code


def clear_of(c, region):
    """主练、连带、备选都不碰这个部位，五节都看。"""
    muscles = set(rules.REGIONS[region][1])
    every = [y["id"] for n in range(1, 6) for x in items(nxt(c, f"d{n}")) for y in (x, *x["alts"])]
    return not [i for i in every if muscles & {EX[i].primary, *EX[i].secondary}]


@pytest.mark.parametrize("region", PLACES)
def test_tapping_a_place_stops_it(web, ai, monkeypatch, region):
    """没 key 也能用，不花钱；重复点不出错，点一次「恢复」就全放开。"""
    c, _, db = web
    f = ai()
    monkeypatch.setattr(coach, "_key", lambda: None)
    before, spent = nxt(c), c.get("/api/gym/coach").json()["spend"]
    assert not clear_of(c, region)
    assert tap(c, region) == tap(c, region) == 200
    assert clear_of(c, region) and nxt(c)["pains"] == [{"region": region, "zh": rules.REGIONS[region][0]}]
    assert f.bodies == [] and c.get("/api/gym/coach").json()["spend"] == spent
    assert db.execute("SELECT COUNT(*) FROM coach_pain").fetchone()[0] == 1
    c.post("/api/gym/coach/heal", json={"region": region})
    assert nxt(c) == before


@pytest.mark.parametrize("region", ["other", "acute", "unknown", "nope", ""])
def test_tapping_something_else_is_refused(web, region):
    c, _, db = web
    assert tap(c, region) == 400 and sore(db) == set()


def test_tapping_tells_open_pages(web, monkeypatch):
    c, _, _ = web
    sent = []
    monkeypatch.setattr(api.events, "publish", sent.append)
    tap(c, "knee")
    assert sent == ["gym"]


def test_places_come_from_the_backend(web):
    c, _, _ = web
    got = c.get("/api/gym/coach").json()["regions"]
    assert got == [{"region": r, "zh": rules.REGIONS[r][0]} for r in PLACES]
    assert [x["region"] for x in got[:8]] == ["shoulder", "neck", "elbow", "wrist", "lower_back", "hip", "knee", "ankle"]  # 关节在前


def test_place_tapped_while_acute_stays_stopped(web, ai):
    c, _, db = web
    ai()
    say(c, "头晕")
    tap(c, "knee")
    c.post("/api/gym/coach/heal", json={"region": "acute"})
    assert sore(db) == {"knee"} and clear_of(c, "knee") and any(nxt(c, f"d{n}")["pairs"] for n in range(1, 6))


def test_tapping_after_an_edit(web, ai):
    c, _, _ = web
    p = nxt(c)
    ai(answer(today=session(p, setto(ids(p)[0], sets=2))))
    say(c, "少一点")
    assert nxt(c)["coach"]["edited"] and touches(nxt(c), SHOULDER)
    tap(c, "shoulder")
    assert clear_of(c, "shoulder")


def test_tapping_after_some_sets(web):
    c, _, db = web
    a = touches(nxt(c), SHOULDER)[0]
    start(db, a, 2)
    tap(c, "shoulder")
    left = [x for x in items(nxt(c)) if x["id"] in touches(nxt(c), SHOULDER)]
    assert [(x["id"], x["sets"], x["stopped"]) for x in left] == [(a, 2, True)]  # 做过的留着，剩下的不做


@pytest.mark.parametrize("text,region,state,unclear", [("膝盖走路不疼，下蹲就疼", "knee", "no_key", True), ("手腕没感觉了，还疼", "wrist", "ok", True), ("膝盖", "knee", "no_key", False)])
def test_what_words_miss_a_tap_catches(web, ai, monkeypatch, text, region, state, unclear):
    """复审里漏停的三句：都有一个理由让按钮出现（没连上、急性伤、没说清哪里），点了就停。"""
    c, _, db = web
    ai()
    if state == "no_key":
        monkeypatch.setattr(coach, "_key", lambda: None)
    say(c, text)
    assert c.get("/api/gym/coach").json()["state"] == state and nxt(c)["pain_unclear"] is unclear
    assert ("acute" in sore(db)) == (region == "wrist") and region not in sore(db)
    tap(c, region)
    c.post("/api/gym/coach/heal", json={"region": "acute"})
    assert clear_of(c, region) and nxt(c)["pain_unclear"] is unclear  # 点了也留到当天结束，继续不加重


def test_unclear_pain_lasts_one_day(web, ai):
    c, cfg, _ = web
    assert nxt(c)["pain_unclear"] is False
    ai(answer("行。"))
    say(c, "腿疼")
    assert nxt(c)["pain_unclear"] is True
    assert plan.next_session(cfg, web[2], T + timedelta(days=1))["pain_unclear"] is False


def test_week_without_training_still_shows_pain(web, ai, monkeypatch):
    """这周没排训练：教练照样打得开，停了什么、说没说清哪里也要看得到。"""
    c, _, _ = web
    monkeypatch.setattr(plan, "gym_days", lambda *_: [])
    ai()
    monkeypatch.setattr(coach, "_key", lambda: None)
    say(c, "有点疼")
    tap(c, "knee")
    p = nxt(c)
    assert p["day"] is None and p["pain_unclear"] is True and p["pains"] == [{"region": "knee", "zh": "膝盖"}]


def sets(p):
    return {x["id"]: x["sets"] for x in items(p)}


def hits(eid, region):
    return bool(set(rules.REGIONS[region][1]) & {EX[eid].primary, *EX[eid].secondary})


@pytest.mark.parametrize("how", ["tap", "say", "offline"])
@pytest.mark.parametrize("kind,region,change", [
    ("d5", "neck", lambda it: None if EX[it["id"]].primary == "abs" else it),  # 教练拿掉了核心动作
    ("d3", "quads", lambda it: {**it, "sets": min(it["sets"], 2)})])  # 每项减到 2 组
def test_pain_after_an_edit_keeps_the_rest_of_it(web, ai, kind, region, change, how):
    """改过的计划里又有动作要停：只少那几个，别的照改过的来，拿掉的不排回来。"""
    c, _, db = web
    p = nxt(c, kind)
    ai(answer(today=session(p, change)), *{"say": [answer("行。", pain=[region])], "offline": [httpx2.ConnectError("t", request=REQ)]}.get(how, []))
    assert say(c, "改一下", kind=kind)["status"] == "changed"
    mid = sets(nxt(c, kind))
    want = {i: n for i, n in mid.items() if not hits(i, region)}
    assert sets(p) != mid and 0 < len(want) < len(mid)
    tap(c, region) if how == "tap" else say(c, rules.REGIONS[region][0] + "疼", kind=kind)
    assert region in sore(db) and sets(nxt(c, kind)) == want and nxt(c, kind)["coach"]["edited"]


def test_pain_after_an_edit_through_an_acute_stop(web, ai):
    c, _, _ = web
    p = nxt(c, "d5")
    ai(answer(today=session(p, lambda it: None if EX[it["id"]].primary == "abs" else it)))
    say(c, "少一点", kind="d5")
    want = {i: n for i, n in sets(nxt(c, "d5")).items() if not hits(i, "neck")}
    say(c, "头晕", kind="d5")
    tap(c, "neck")
    assert not items(nxt(c, "d5"))
    c.post("/api/gym/coach/heal", json={"region": "acute"})
    assert sets(nxt(c, "d5")) == want


def test_everything_left_hurts_means_rest(web, ai):
    """教练只留了一个动作，它也停了：休息，不退回原计划。"""
    c, _, _ = web
    p = nxt(c)
    keep = touches(p, SHOULDER)[0]
    ai(answer(today=session(p, lambda it: it if it["id"] == keep else None)))
    say(c, "只练一个")
    assert ids(nxt(c)) == [keep]
    tap(c, "shoulder")
    assert not items(nxt(c)) and nxt(c)["coach"]["mode"] == "rest"


def test_edit_kept_when_weekly_sets_are_over(web, ai):
    """那块肌肉本来就超量，教练从一个动作挪了一组到另一个：前一个停掉以后，后一个不算越界。"""
    c, _, db = web
    for i in range(5, 17):
        store.log_session(db, T - timedelta(days=i), "d5", False, [SetLog("cable_pushdown", n, 20, 12, False) for n in range(8)])
    p = nxt(c, "d5")
    tri = [x["id"] for x in items(p) if EX[x["id"]].primary == "triceps"]
    a, b = next(i for i in tri if hits(i, "neck")), next(i for i in tri if not hits(i, "neck"))
    ai(answer(today=session(p, lambda it: {**it, "sets": it["sets"] + {a: -1, b: 1}.get(it["id"], 0)})))
    assert say(c, "挪一组", kind="d5")["status"] == "changed"
    want = {i: n for i, n in sets(nxt(c, "d5")).items() if not hits(i, "neck")}
    assert want[b] == sets(p)[b] + 1
    tap(c, "neck")
    assert sets(nxt(c, "d5")) == want


def test_muscle_sore_twice_after_an_edit_keeps_the_rest(web, ai):
    """逐组勾疼、连着两次停掉的肌肉也一样：只少那几个。"""
    c, _, db = web
    p = nxt(c, "d5")
    ai(answer(today=session(p, lambda it: None if EX[it["id"]].primary == "abs" else it)))
    say(c, "少一点", kind="d5")
    mid = sets(nxt(c, "d5"))
    for i in (2, 1):
        store.log_session(db, T - timedelta(days=i), "d1", False, [SetLog("cable_pushdown", 1, 20, 12, True)])
    got = nxt(c, "d5")
    assert got["stopped_muscles"] == ["triceps"]
    assert sets(got) == {i: n for i, n in mid.items() if EX[i].primary != "triceps"}


def test_offline_naming_one_place_still_says_it_was_offline(web, ai):
    """真断网：接口照样报 ok，那条回话的 status 说得出刚才没连上。"""
    c, _, db = web
    ai(httpx2.ConnectError("t", request=REQ))
    say(c, "膝盖疼，虎口也怪怪的")
    v = c.get("/api/gym/coach").json()
    assert sore(db) == {"knee"} and v["state"] == "ok" and v["messages"][-1]["card"]["status"] == "offline"


def unheard(c):
    return c.get("/api/gym/coach").json()["unheard"]


CUT = httpx2.ConnectError("t", request=REQ)


@pytest.mark.parametrize("text, answers", [
    ("膝盖疼，虎口也怪怪的", [("refusal", "")]), ("膝盖疼，虎口也怪怪的", [("max_tokens", '{"reply": "半')]), ("膝盖疼，虎口也怪怪的", [("end_turn", "不是")] * 2),
    ("膝盖疼，虎口也怪怪的", [("end_turn", "不是"), CUT]), ("膝盖疼，虎口也怪怪的", [CUT]), ("头晕，虎口也怪怪的", []),
], ids=["拒答", "截断", "格式坏两次", "坏一次再断网", "断网", "程序认出急性伤"])
def test_unheard_stays_all_day(web, ai, text, answers):
    """教练没真正看过的话，程序认字可能漏一处：今天一直留着这个标记，后来点什么、聊什么都不收。"""
    c, _, db = web
    f = ai(answer("行。", today=session(nxt(c), no_cable)), *answers, answer("照常练。"))
    say(c, "不想碰绳索")
    assert unheard(c) is False
    say(c, text)
    assert unheard(c) is True
    c.post("/api/gym/coach/reset", json={})
    assert c.get("/api/gym/coach").json()["messages"][-1]["text"] == coach.RESET and unheard(c) is True
    c.post("/api/gym/feedback", json={"day": (T - timedelta(days=3)).isoformat(), "state": "tired"})
    assert unheard(c) is True
    say(c, "今天练什么")
    assert c.get("/api/gym/coach").json()["messages"][-1]["text"].startswith("照常练。") and unheard(c) is True
    assert "unheard" not in "".join(f.bodies)
    with time_machine.travel(T + timedelta(days=1), tick=False):
        assert unheard(c) is False


def test_heard_once_then_cut_is_heard(web, ai):
    """第一版教练已经看过，只是没通过、重出时断了：不算没看过。"""
    c, _, _ = web
    ai(answer(today={**session(nxt(c)), "pairs": []}), CUT)
    assert say(c, "换个练法")["status"] == "blocked" and unheard(c) is False


@pytest.mark.parametrize("bad", [CUT, ("refusal", ""), RuntimeError("坏了")], ids=["断网", "拒答", "程序出错"])
def test_unheard_background_note(web, ai, monkeypatch, bad):
    c, _, _ = web
    ai(bad)
    if isinstance(bad, RuntimeError):
        monkeypatch.setattr(coach, "say", lambda *a, **k: (_ for _ in ()).throw(bad))
    c.post("/api/gym/feedback", json={"day": (T - timedelta(days=3)).isoformat(), "note": "虎口怪怪的"})
    assert unheard(c) is True


def test_placed_after_unclear(web, ai):
    """说了疼没说哪里、后来点了部位：训练页不再叫他去点。同一句里认出一处、漏一处的不算点过。"""
    c, _, _ = web
    ai()
    say(c, "头晕，手腕疼，胳膊也疼")
    p = nxt(c)
    assert p["pain_unclear"] and p["pains"] and p["pain_placed"] is False
    tap(c, "knee")
    say(c, "胸闷")
    assert nxt(c)["pain_unclear"] and nxt(c)["pain_placed"] is True
    say(c, "头晕，别的地方也疼")  # 又说了一处没说清的
    assert nxt(c)["pain_placed"] is False


def test_both_answers_broken_reads_the_whole_sentence(web, ai):
    """两次都没给出能用的回答，等于没有 Claude 分辨：和没连上一样用整句找疼。"""
    c, _, db = web
    ai(("end_turn", "{坏的"), ("end_turn", "{坏的"))
    assert say(c, "左肩、右膝都疼")["status"] == "blocked"
    assert sore(db) == {"shoulder", "knee"}
