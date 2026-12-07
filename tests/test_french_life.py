"""真实生活法语口语（5 秒听觉接话 + 真场景乒乓对聊 + 个人生活语岛）测试。内容都是编的。"""
import json
from datetime import date
from types import SimpleNamespace as NS

import pytest

from workbench import french_life as fl, log
from test_french_daily import cfg

T = date(2026, 12, 4)


class Fake:
    def __init__(self, out, stop="end_turn"):
        self.sent, self.text, self.stop = None, json.dumps(out, ensure_ascii=False), stop
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.sent = kw
        return NS(content=[NS(type="text", text=self.text)], stop_reason=self.stop)


def test_overview_and_reaction_progress(tmp_path):
    c = cfg(tmp_path)
    ov = fl.overview(c, T)
    assert [p["id"] for p in ov["packs"]] == ["gym", "campus", "daily"]
    assert len(ov["reactions"]) >= 12 and len(ov["scenarios"]) >= 6 and len(ov["islands"]) == 5
    assert ov["today"]["reactions_done"] == 0

    res = fl.record_reaction(c, T, "gym-r1", "Il m'en reste deux, on peut tourner")
    assert res["ok"] and res["words"] == 7
    ov2 = fl.overview(c, T)
    assert ov2["today"]["reactions_done"] == 1
    assert any(d["date"] == "2026-12-04" and d["done"] for d in ov2["week"])
    assert any(r["id"] == "gym-r1" and r["done"] for r in ov2["reactions"])

    with pytest.raises(KeyError):
        fl.record_reaction(c, T, "unknown-id", "salut")


def test_chat_turn_and_recap_flow(tmp_path):
    c = cfg(tmp_path)
    f_turn = Fake({
        "reply_fr": "Carrément, merci ! Tu fais le dos aujourd'hui ?",
        "reply_zh": "太好了谢谢！你今天练背吗？",
        "hint_reply_fr": "Ouais, dos et biceps, et toi ?",
        "hint_reply_zh": "嗯，练背和二头，你呢？",
        "fix_fr": "Ouais, il m'en reste deux, on peut tourner !",
        "fix_why": "「我剩两组」用无人称 il m'en reste deux，不用 je",
        "pron_tip": "il m'en reste /il mɑ̃ ʁɛst/ 尾音 /st/ 清晰送出",
    })
    out = fl.chat_turn(c, T, "gym-tourner", [{"role": "ai", "text": "On peut tourner ?"}], "Oui pas de souci", client=f_turn)
    assert out["ok"] and out["words"] == 4 and out["reply_zh"].startswith("太好了")
    assert out["fix_fr"].startswith("Ouais") and out["pron_tip"]
    assert "绝对不要在回复里纠错" in f_turn.sent["system"]
    assert fl.overview(c, T)["today"]["chat_turns"] == 1

    f_recap = Fake({
        "bravo": "接话非常自然，还会主动反问！",
        "fautes": [
            {"faux": "le salle", "correct": "la salle", "pourquoi": "salle 是阴性", "regle": "genre-des-noms"},
            {"faux": "a", "correct": "b", "pourquoi": "c", "regle": "vocabulaire"},
            {"faux": "d", "correct": "e", "pourquoi": "f", "regle": "vocabulaire"},
            {"faux": "g", "correct": "h", "pourquoi": "i", "regle": "vocabulaire"},
        ],
        "chunks": [{"fr": "On peut tourner ?", "zh": "可以轮着练吗？", "when": "健身房共用器械时"}],
    })
    rec = fl.chat_recap(c, T, "gym-tourner", [
        {"role": "ai", "text": "On peut tourner ?"},
        {"role": "user", "text": "Oui je vais au le salle"},
    ], client=f_recap)
    assert rec["ok"] and len(rec["fautes"]) == 3 and len(rec["chunks"]) == 1
    db = log.connect(log.path_for(c))
    assert [r[0] for r in db.execute("SELECT title FROM log")] == [fl.CHAT_TITLE]
    db.close()


def test_island_story_and_errors(tmp_path):
    c = cfg(tmp_path)
    f = Fake({
        "react_fr": "Ah mince, la galère avec le vélo !",
        "react_zh": "哎呀真倒霉，自行车出岔子了！",
        "story_fr": "Aujourd'hui j'ai dû faire réparer mon vélo en centre-ville, c'était toute une aventure.",
        "story_zh": "今天我得把自行车拿到市中心去修，简直一波三折。",
        "fautes": [{"faux": "répartir mon vélo", "correct": "réparer mon vélo", "pourquoi": "修理是 réparer", "regle": "mots-confondus"}],
        "chunks": [{"fr": "faire réparer mon vélo", "zh": "找人修我的自行车"}],
    })
    out = fl.island_story(c, T, "daily", "Aujourd'hui je veux répartir mon vélo", client=f)
    assert out["ok"] and out["words"] == 6 and out["story_fr"].startswith("Aujourd'hui")
    assert fl.overview(c, T)["today"]["islands_done"] == 1

    assert fl.island_story(c, T, "daily", "salut", client=Fake({}, stop="refusal"))["ok"] is False
    with pytest.raises(ValueError):
        fl.island_story(c, T, "daily", "   ", client=f)
    with pytest.raises(KeyError):
        fl.chat_turn(c, T, "bad-sc", [], "salut", client=f)


def test_reaction_coach_returns_pronunciation_and_two_examples(tmp_path):
    c = cfg(tmp_path)
    f = Fake({
        "verdict": "能马上接上饮食话题很棒，重点注意 régulier 的表达和 je m'entraîne 的发音。",
        "pronunciation": [
            {"word": "je m'entraîne", "ipa": "/ʒə mɑ̃.tʁɛn/", "issue": "听写成了 on m'entraîne，je 发音太弱", "tip": "先清晰送出浊辅音 /ʒ/，再连读 m'en-traîne"},
            {"word": "diète", "ipa": "/djɛt/", "issue": "词尾 t 容易漏发", "tip": "短促清晰落下尾音 /t/"},
        ],
        "fautes": [
            {"faux": "avoir persistance", "correct": "être régulier", "pourquoi": "表达坚持训练法国人说 être régulier", "regle": "vocabulaire"},
        ],
        "native_examples": [
            {"style": "随口日常", "zh": "其实我没太严控饮食，主要就是多练、保持规律。你呢？", "fr": "Franchement je contrôle pas trop ma diète, j'essaie surtout d'être régulier à la salle. Et toi ?"},
            {"style": "自然进阶", "zh": "饮食我挺随性的，靠的是坚持每周多练几次。", "fr": "Je fais pas trop gaffe à ma diète, je mise surtout sur la régularité à l'entraînement."},
            {"style": "多余第三句", "zh": "应被截断", "fr": "Troisième"},
        ],
    })
    out = fl.reaction_coach(c, T, "gym-r5", "Normalement j'ai pas contrôlé ma diète on m'entraîne beaucoup", client=f)
    assert out["ok"] and len(out["pronunciation"]) == 2 and len(out["native_examples"]) == 2
    assert out["pronunciation"][0]["ipa"] == "/ʒə mɑ̃.tʁɛn/"
    with pytest.raises(ValueError):
        fl.reaction_coach(c, T, "gym-r5", "   ", client=f)
    with pytest.raises(KeyError):
        fl.reaction_coach(c, T, "bad-id", "salut", client=f)


NEW_SC = {
    "title_zh": "洗衣房 · 等烘干时和邻居闲聊",
    "title_fr": "Discuter à la laverie",
    "partner": "Inès（同楼的法国学生，22 岁，话多爱吐槽）",
    "opener_fr": "Salut ! Toi aussi t'attends ton séchage ? Ça prend une éternité, non ?",
    "opener_zh": "嗨！你也在等烘干？要等好久对吧？",
    "goal_zh": "接住吐槽，聊聊住宿和周末，记得反问。",
    "chunks": ["Grave, c'est trop long", "  ", "T'habites à quel étage ?", "On se capte plus tard", "Cinquième en trop", "Sixième coupé"],
}


def test_new_scenario_random_dedups_and_persists(tmp_path):
    c = cfg(tmp_path)
    f = Fake(NEW_SC)
    out = fl.new_scenario(c, T, "daily", client=f)
    sc = out["scenario"]
    assert out["ok"] and sc["id"].startswith("dyn-") and len(sc["id"]) == 12 and sc["custom"] and sc["pack"] == "daily"
    assert sc["chunks"] == ["Grave, c'est trop long", "T'habites à quel étage ?", "On se capte plus tard", "Cinquième en trop"]
    sent = f.sent["messages"][0]["content"]
    assert "避重列表" in sent and fl.SCENARIOS[0]["title_zh"] in sent and f.sent["max_tokens"] == 1500
    # 第二次生成，避重列表里要带上第一次生成的
    f2 = Fake(NEW_SC)
    fl.new_scenario(c, T, "daily", client=f2)
    assert NEW_SC["title_zh"] in f2.sent["messages"][0]["content"]
    ov = fl.overview(c, T)
    assert ov["scenarios"][1]["id"] == sc["id"] and len(ov["scenarios"]) == len(fl.SCENARIOS) + 2
    keys = {"id", "pack", "title_zh", "title_fr", "partner", "opener_fr", "opener_zh", "goal_zh", "chunks"}
    assert all(keys <= set(s) for s in ov["scenarios"])


def test_new_scenario_custom_topic(tmp_path):
    c = cfg(tmp_path)
    f = Fake(NEW_SC)
    assert fl.new_scenario(c, T, "custom", "  去面包店买可颂 ", client=f)["ok"]
    sent = f.sent["messages"][0]["content"]
    assert "去面包店买可颂" in sent and "避重列表" not in sent


def test_dynamic_scenario_full_chat_and_recap(tmp_path):
    c = cfg(tmp_path)
    sid = fl.new_scenario(c, T, "gym", client=Fake(NEW_SC))["scenario"]["id"]
    turn = Fake({k: "x" for k in fl.CHAT_SCHEMA["required"]})
    assert fl.chat_turn(c, T, sid, [], "Ouais grave", client=turn)["ok"]
    assert NEW_SC["partner"] in turn.sent["messages"][0]["content"]
    fl.chat_turn(c, T, "gym-tourner", [], "Salut", client=turn)
    assert fl.overview(c, T)["recent_chat_ids"] == ["gym-tourner", sid]
    fl.chat_turn(c, T, sid, [], "Encore", client=turn)
    assert fl.overview(c, T)["recent_chat_ids"] == [sid, "gym-tourner"]
    rec = fl.chat_recap(c, T, sid, [{"role": "user", "text": "Ouais grave"}],
                        client=Fake({"bravo": "棒", "fautes": [], "chunks": []}))
    assert rec["ok"]


def test_new_scenario_failure_and_bad_pack(tmp_path):
    c = cfg(tmp_path)
    out = fl.new_scenario(c, T, "gym", client=Fake({}, stop="refusal"))
    assert out == {"ok": False, "why": "AI 伙伴没答上来"}
    assert len(fl.overview(c, T)["scenarios"]) == len(fl.SCENARIOS)
    with pytest.raises(ValueError):
        fl.new_scenario(c, T, "space", client=Fake(NEW_SC))


def test_new_scenario_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api, chat
    c = cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    monkeypatch.setattr(chat, "structured", lambda *a, **k: (dict(NEW_SC), None))
    tc = TestClient(api.app)
    r = tc.post("/api/french/chat/new-scenario", json={"pack": "campus", "topic": "实习面试"})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["scenario"]["pack"] == "campus"
    assert tc.get("/api/french/packs").json()["scenarios"][0]["id"] == r.json()["scenario"]["id"]
    assert tc.post("/api/french/chat/new-scenario", json={"pack": "bad"}).status_code == 422
    assert tc.post("/api/french/chat/new-scenario", json={"topic": "x" * 201}).status_code == 422


def qa(prompt, **kw):
    return {"ctx": "健身房里旁边的人问你", "prompt_fr": prompt, "prompt_zh": "问句",
            "replies": [{"fr": "Ouais, vas-y !", "zh": "行啊"}, {"fr": "  ", "zh": "空的不要"}], "chunks": [{"fr": "Vas-y", "zh": "来吧"}], **kw}


def test_daily_ai_reactions_fresh_and_mine(tmp_path):
    from test_french_daily import ex
    from workbench import french_daily as fd
    c = cfg(tmp_path, [ex(i, "2026-12-03", zh=f"我们周末去爬山好不好呀{'啊' * i}") for i in range(3)])
    f = Fake({"fresh": [qa("Tu fais quoi ce soir ?", pack="gym"), qa("Et toi ?", pack="gym"), qa("Trop ?", pack="gym"),
                        qa("T'as cours demain ?", pack="campus"), qa("", pack="daily")],
              "mine": [qa("On fait quoi ce week-end ?", card=0), qa("Doublon ?", card=0), qa("Hors liste ?", card=99), qa("Tu viens ?", card=1)]})
    items = fl.generate_daily(c, T, client=f)
    sent = f.sent["messages"][0]["content"]
    assert "我们周末去爬山好不好呀" in sent and fl.REACTIONS[0]["prompt_fr"] in sent  # 自己的句子 + 避重列表
    assert [(i["pack"], i["prompt_fr"]) for i in items] == [("gym", "Tu fais quoi ce soir ?"), ("gym", "Et toi ?"), ("campus", "T'as cours demain ?"),
                                                            ("mine", "On fait quoi ce week-end ?"), ("mine", "Tu viens ?")]
    assert items[0]["id"] == "ai-2026-12-04-1" and items[0]["fresh"] and len(items[0]["replies"]) == 1
    assert items[3]["card"].startswith("x:")
    f2 = Fake({"fresh": [], "mine": []})
    assert fl.generate_daily(c, T, client=f2) == items and f2.sent is None  # 一天只出一次

    ov = fl.overview(c, T)
    assert ov["packs"][0]["id"] == "mine" and ov["start_pack"] == "mine" and not ov["generating"]
    assert [r["id"] for r in ov["reactions"][:5]] == [i["id"] for i in items]
    # 接「我的句子」= 那张卡今天复习过；没用上那句只算「差一点」，明天再来
    r = fl.record_reaction(c, T, items[3]["id"], "On pourrait aller randonner")
    assert (r["grade"], r["days"], r["target"]) == ("hard", 1, "On va faire les courses ?")
    assert fd.today(c, T)["done"] == 1
    assert fl.overview(c, T)["start_pack"] == "mine"  # 还有一句没接
    said = "Bah " + fd._sources(c)[items[4]["card"]]["back"]  # 第二句是错句卡（表达、错句交替出）：说出改对的那句就算会
    assert fl.record_reaction(c, T, items[4]["id"], said)["grade"] == "good"
    assert fl.overview(c, T)["start_pack"] != "mine"
    # 第二天：昨天的题还能记，但不再显示；也不再有「我的句子」包（今天还没出）
    nxt = date(2026, 12, 5)
    assert fl.record_reaction(c, nxt, items[0]["id"])["ok"]
    ov2 = fl.overview(c, nxt)
    assert ov2["packs"][0]["id"] == "gym" and not any(r["id"].startswith("ai-") for r in ov2["reactions"])


def test_daily_ai_failure_keeps_builtin(tmp_path):
    c = cfg(tmp_path)
    assert fl.generate_daily(c, T, client=Fake({"fresh": [], "mine": []}, stop="max_tokens")) == []
    ov = fl.overview(c, T)
    assert [p["id"] for p in ov["packs"]] == ["gym", "campus", "daily"] and len(ov["reactions"]) == len(fl.REACTIONS)


def test_overview_rotates_builtin_reactions(tmp_path):
    c = cfg(tmp_path)
    fl.record_reaction(c, date(2026, 12, 3), "gym-r1")
    ov = fl.overview(c, T)
    gym = [r["id"] for r in ov["reactions"] if r["pack"] == "gym"]
    assert gym[-1] == "gym-r1" and ov["start_pack"] == "campus"  # 昨天练过的排最后；最久没练的包先开


def test_chat_steers_to_practice_and_recap_counts_use(tmp_path):
    from test_french_daily import ex
    from workbench import french_daily as fd
    c = cfg(tmp_path, [ex(1, "2026-12-03")])
    f = Fake({"reply_fr": "Ah ouais ? Tu fais quoi ce soir ?", "reply_zh": "是吗？你今晚干嘛？", "hint_reply_fr": "", "hint_reply_zh": "",
              "fix_fr": "", "fix_why": "", "pron_tip": ""})
    fl.chat_turn(c, T, "gym-tourner", [], "Salut", client=f)
    sent = f.sent["messages"][0]["content"]
    assert "【他这几天在练的表达】" in sent and "On va faire les courses ?" in sent and "绝不提示" in f.sent["system"]
    rec = fl.chat_recap(c, T, "gym-tourner", [{"role": "user", "text": "Je sais pas, on va faire les courses je crois"}],
                        client=Fake({"bravo": "好", "fautes": [], "chunks": []}))
    assert rec["used"] == [{"fr": "On va faire les courses ?", "zh": "今天我们去超市买菜吧"}] and fd.today(c, T)["done"] == 1
    rec2 = fl.chat_recap(c, T, "gym-tourner", [{"role": "user", "text": "Bonjour"}], client=Fake({"bravo": "好", "fautes": [], "chunks": []}))
    assert rec2["used"] == []


def test_keep_chunk_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    c = cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    tc = TestClient(api.app)
    r = tc.post("/api/french/chunk", json={"fr": "Carrément !", "zh": "必须的", "ctx": "5 秒接话"})
    assert r.status_code == 200 and r.json()["id"].startswith("c:")
    assert tc.post("/api/french/chunk", json={"fr": "  ", "zh": "空"}).status_code == 400
    assert tc.post("/api/french/chunk", json={"fr": "x" * 301, "zh": "长"}).status_code == 422
