from types import SimpleNamespace as NS

from workbench import practice, tutor
from tests.test_code_course import NOTE, cfg, put

TASK = """# 实验：打印 x
课: py02
难度: 1

1. 让程序打印 4

## 答案
1. x = 4
"""


def lab(tmp_path, code="x = 3\n"):
    d = tmp_path / "场" / "py02-1-x"
    d.mkdir(parents=True)
    (d / "任务.md").write_text(TASK, encoding="utf-8")
    (d / "x.py").write_text(code, encoding="utf-8")
    (d / "test_check.py").write_text("import x\ndef test_x():\n    assert x.x == 4, '要打印 4'\n", encoding="utf-8")
    return tmp_path / "场"


class Fake:
    def __init__(self, text="你觉得 x 里现在装着几？", stop="end_turn"):
        self.sent, self.text, self.stop = None, text, stop
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.sent = kw
        return NS(content=[NS(type="text", text=self.text)], stop_reason=self.stop)


def test_prompt_has_lesson_task_code_output_round(tmp_path):
    put(tmp_path)
    f = Fake()
    out = tutor.ask(lab(tmp_path), "py02-1-x", 2, cfg(tmp_path), client=f)
    assert out == {"ok": True, "reply": "你觉得 x 里现在装着几？"}
    msg = f.sent["messages"][0]["content"]
    for s in ("变量像贴在盒子上的标签", "写成 3 = x", "让程序打印 4", "x = 4", "x = 3", "要打印 4", "第 2 次没过"):
        assert s in msg
    assert "不贴完整答案" in f.sent["system"] and f.sent["max_tokens"] <= 2000


def test_green_does_not_call(tmp_path):
    f = Fake()
    assert tutor.ask(lab(tmp_path, "x = 4\n"), "py02-1-x", 1, cfg(tmp_path), client=f) == {"ok": False}
    assert f.sent is None


def test_no_key_or_refusal(tmp_path, monkeypatch):
    root = lab(tmp_path)
    monkeypatch.setattr(tutor.chat, "_key", lambda: None)
    assert tutor.ask(root, "py02-1-x", 1, cfg(tmp_path)) == {"ok": False}
    assert tutor.ask(root, "py02-1-x", 1, cfg(tmp_path), client=Fake(stop="refusal")) == {"ok": False}


def test_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    root = lab(tmp_path)
    monkeypatch.setattr(practice, "PRACTICE_DEFAULT", root)
    monkeypatch.setattr(api, "load_config", lambda: cfg(tmp_path))
    monkeypatch.setattr(tutor.chat, "_key", lambda: None)
    t = TestClient(api.app)
    assert t.post("/api/practice/py02-1-x/tutor", json={"round": 1}).json() == {"ok": False}
    assert t.post("/api/practice/nope/tutor", json={"round": 1}).status_code == 404
