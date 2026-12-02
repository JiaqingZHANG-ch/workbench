"""每周建议：从改动记录里找出重复的做法，问「以后默认这样？」，用户点头才写进日程规则.md。"""
import json
from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient

from workbench import api, judgment, log
from workbench.config import Config

SUN = date(2026, 11, 29)  # 周日
DAYS = ["2026-11-17", "2026-11-19", "2026-11-24", "2026-11-26"]


def cfg_for(tmp_path):
    (tmp_path / "日程").mkdir()
    return Config(tmp_path / "日程" / "日程.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c",
                  tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def seed(cfg, n=4):
    db = log.connect(log.path_for(cfg))
    for d in DAYS[:n]:
        log.add(db, "change", "今天按变化重排：从「出门 → 坐 07:21 的 6B」起推后 12 分钟。", date.fromisoformat(d),
                start="07:06", note="7:33 也来得及", source="chat")
    db.close()


class Fake:
    def __init__(self, items):
        self.calls, self.items = 0, items
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, output_format, **kw):
        self.calls += 1
        self.prompt = kw["messages"][0]["content"]
        return SimpleNamespace(parsed_output=output_format(items=[judgment.Suggestion(**i) for i in self.items]))


GOOD = {"text": "有课的早上你 4 次都坐 7:33，以后默认坐 7:33？", "evidence": DAYS}
THIN = {"text": "周三晚上你不做项目，以后默认空着？", "evidence": DAYS[:2]}
MADE_UP = {"text": "你总在 23 点后学习，以后默认这样？", "evidence": ["2026-11-01", "2026-11-02", "2026-11-03"]}


def test_generate_keeps_only_well_backed_suggestions(tmp_path):
    cfg = cfg_for(tmp_path)
    seed(cfg)
    f = Fake([GOOD, THIN, MADE_UP])
    data = judgment.generate(cfg, client=f, today=SUN)
    assert [i["text"] for i in data["items"]] == [GOOD["text"]] and data["items"][0]["status"] == "new"
    assert "7:33 也来得及" in f.prompt  # 用户说的原因交给 Claude


def test_too_few_changes_skips_claude(tmp_path):
    cfg = cfg_for(tmp_path)
    seed(cfg, n=2)
    f = Fake([GOOD])
    assert judgment.generate(cfg, client=f, today=SUN)["items"] == [] and f.calls == 0


def test_answers_write_rules_and_remember_rejections(tmp_path):
    cfg = cfg_for(tmp_path)
    seed(cfg)
    other = {"text": "晚上 21 点后的项目块你常挪走，以后不排？", "evidence": DAYS[:3]}
    data = judgment.generate(cfg, client=Fake([GOOD, other]), today=SUN)
    a, b = (i["id"] for i in data["items"])
    judgment.answer(cfg, a, True, today=SUN)
    rules = (tmp_path / "日程" / "日程规则.md").read_text(encoding="utf-8")
    assert rules.startswith("# 日程规则（用户批准过的）") and rules.rstrip().endswith("- 2026-11-29：" + GOOD["text"])
    judgment.answer(cfg, b, False, today=SUN)
    assert judgment.auto(cfg, today=SUN)["items"] == []  # 都答过了
    again = judgment.generate(cfg, client=Fake([GOOD, other]), today=date(2026, 12, 6))
    assert again["items"] == []  # 批准过的和拒绝过的都不再提
    assert other["text"] in json.loads((tmp_path / "suggestions.json").read_text(encoding="utf-8"))["rejected"]


def test_auto_only_starts_on_sunday(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    started = []
    monkeypatch.setattr(judgment, "start", lambda c, today=None: started.append(today) or True)
    assert judgment.auto(cfg, today=date(2026, 11, 26))["state"] == "none" and started == []
    judgment.auto(cfg, today=SUN)
    judgment.auto(cfg, today=SUN)
    assert started == [SUN]  # 同一周同一个进程只试一次


def test_api(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.get("/api/suggestions").status_code == 200
    assert c.post("/api/suggestions/nope", json={"ok": True}).status_code == 404


def test_approved_rule_is_a_statement_and_answering_twice_is_harmless(tmp_path):
    cfg = cfg_for(tmp_path)
    seed(cfg)
    data = judgment.generate(cfg, client=Fake([{**GOOD, "rule": "有课的早上默认坐 7:33 的 6B，迟到几分钟也行。"}]), today=SUN)
    sid = data["items"][0]["id"]
    judgment.answer(cfg, sid, True, today=SUN)
    judgment.answer(cfg, sid, True, today=SUN)
    rules = (tmp_path / "日程" / "日程规则.md").read_text(encoding="utf-8")
    assert rules.count("7:33") == 1 and "- 2026-11-29：有课的早上默认坐 7:33 的 6B，迟到几分钟也行。" in rules


def test_answer_ok_writes_rule_book_when_memory_dir_set(tmp_path):
    cfg = cfg_for(tmp_path)
    cfg.memory_dir = tmp_path / "AI记忆"
    seed(cfg)
    data = judgment.generate(cfg, client=Fake([{**GOOD, "rule": "有课的早上默认坐 7:33。", "section": "通勤"}]), today=SUN)
    judgment.answer(cfg, data["items"][0]["id"], True, today=SUN)
    text = (tmp_path / "AI记忆" / "我的规则.md").read_text(encoding="utf-8")
    assert "## 通勤" in text and "- 有课的早上默认坐 7:33。（2026-11-29，工作台）" in text
    assert not (tmp_path / "日程" / "日程规则.md").exists()
    again = judgment.generate(cfg, client=Fake([{**GOOD, "rule": "有课的早上默认坐 7:33。", "section": "通勤"}]),
                              today=date(2026, 12, 6))
    assert again["items"] == []  # 已经在规则书里的不再提



def test_api_answer_failure_is_not_200(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    monkeypatch.setattr(judgment, "answer", lambda c, sid, ok: {"ok": False, "error": "写不进去"})
    r = TestClient(api.app).post("/api/suggestions/x", json={"ok": True})
    assert r.status_code == 409  # 网页只看状态码，没存上就不能让卡片消失


def test_rule_with_line_break_is_joined_before_remember(tmp_path):
    # 模型给的规则句子带换行时，点「好」不能一直报「一条只能写一行」
    cfg = cfg_for(tmp_path)
    cfg.memory_dir = tmp_path / "AI记忆"
    seed(cfg)
    data = judgment.generate(cfg, client=Fake([{**GOOD, "rule": "有课的早上坐 7:33，\n迟到几分钟也行。", "section": "通勤"}]), today=SUN)
    assert judgment.answer(cfg, data["items"][0]["id"], True, today=SUN).get("ok") is not False
    assert "- 有课的早上坐 7:33， 迟到几分钟也行。（2026-11-29，工作台）" in (tmp_path / "AI记忆" / "我的规则.md").read_text(encoding="utf-8")
