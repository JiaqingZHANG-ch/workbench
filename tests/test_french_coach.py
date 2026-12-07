"""今日一说的 AI 教练：第 1 遍只指哪句错、第 2 遍完整纠错并记下。Claude 用假的，内容都是编的。"""
import json
import shutil
from datetime import date
from types import SimpleNamespace as NS

import pytest

from workbench import french_coach as fc, log
from test_french_daily import cfg

T = date(2026, 11, 30)
SCENE = {"fr": "Tu racontes ta journée.", "zh": "讲你的一天"}
FOCUS = [{"regle": "genre-des-noms", "fr": "Genre des noms", "zh": "名词阴阳性"}]


class Fake:
    def __init__(self, out, stop="end_turn"):
        self.sent, self.text, self.stop = None, json.dumps(out, ensure_ascii=False), stop
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.sent = kw
        return NS(content=[NS(type="text", text=self.text)], stop_reason=self.stop)


def words(c):
    return (c.db_path.with_name("french-words.jsonl")).read_text(encoding="utf-8")


def test_round1_only_points_and_counts_words(tmp_path):
    c = cfg(tmp_path)
    f = Fake({"sentences": [{"text": "J'ai pris le voiture.", "wrong": True, "kind": "阴阳性"}], "note": "留意阴阳性"})
    out = fc.coach(c, T, "j'ai pris  le voiture", 1, SCENE, FOCUS, client=f)
    assert out["ok"] and out["round"] == 1 and out["words"] == 4 and out["sentences"][0]["wrong"]
    assert "不给改法" in f.sent["system"] and f.sent["output_config"]["format"]["schema"] is fc.S1
    assert "Tu racontes ta journée." in f.sent["messages"][0]["content"] and "genre-des-noms" in f.sent["messages"][0]["content"]
    assert json.loads(words(c)) == {"date": "2026-11-30", "words": 4}
    from test_french_daily import NOTE
    assert (tmp_path / "07-个人档案" / "法语" / "法语纠错本.md").read_text(encoding="utf-8") == NOTE  # 第 1 遍不记错


@pytest.mark.skipif(not shutil.which("node") or not fc.FR_LOG.exists(), reason="要 node 和 fr-log.cjs")
def test_round2_logs_fautes_and_marks_done(tmp_path):
    c = cfg(tmp_path)
    first = {"text": "j'ai pris le voiture", "sentences": [{"text": "J'ai pris le voiture.", "wrong": True, "kind": "阴阳性"}]}
    f = Fake({"naturel": "J'ai pris la voiture.", "bravo": "改对了",
              "fautes": [{"faux": "le travail est finie", "correct": "le travail est fini", "pourquoi": "travail 是阳性", "regle": "genre-des-noms"}]})
    out = fc.coach(c, T, "j'ai pris la voiture le travail est finie", 2, SCENE, FOCUS, first, client=f)
    assert out["ok"] and out["logged"]
    assert "第 1 遍你指出的问题" in f.sent["messages"][0]["content"] and "（阴阳性）" in f.sent["messages"][0]["content"]
    note = (tmp_path / "07-个人档案" / "法语" / "法语纠错本.md").read_text(encoding="utf-8")
    assert "**le travail est finie** → **le travail est fini**" in note and "#règle/genre-des-noms" in note
    assert "french-messages.jsonl" in {p.name for p in tmp_path.iterdir()}
    db = log.connect(log.path_for(c))
    assert [r[0] for r in db.execute("SELECT title FROM log")] == [fc.TITLE]
    db.close()


def test_direct_round2_without_first_gives_full_correction(tmp_path):
    c = cfg(tmp_path)
    f = Fake({"naturel": "Je suis allé à la salle de sport.", "bravo": "结构很清楚",
              "fautes": [{"faux": "au salle", "correct": "à la salle", "pourquoi": "salle 是阴性名词", "regle": "genre-des-noms"}]})
    out = fc.coach(c, T, "je suis allé au salle", 2, SCENE, FOCUS, first=None, client=f)
    assert out["ok"] and out["round"] == 2 and out["naturel"].startswith("Je suis") and len(out["fautes"]) == 1
    assert "不要藏着答案" in f.sent["system"] and f.sent["output_config"]["format"]["schema"] is fc.S2


def test_failures_do_not_record(tmp_path):
    c = cfg(tmp_path)
    assert fc.coach(c, T, "bonjour", 1, SCENE, FOCUS, client=Fake({}, stop="refusal"))["ok"] is False
    assert not c.db_path.with_name("french-words.jsonl").exists()
    with pytest.raises(ValueError):
        fc.coach(c, T, "   ", 1, SCENE, FOCUS, client=Fake({}))
