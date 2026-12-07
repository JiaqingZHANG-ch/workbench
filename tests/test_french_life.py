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
