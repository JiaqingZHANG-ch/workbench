"""内容翻译记忆（11-26）：页面上出现的中文内容（日程、新闻、课名、健身动作）收进待译清单，Claude 翻好写回，页面按法语 / 中文 / English 显示。"""
import json

from workbench import i18n_content as ic
from workbench.config import Config


def cfg(tmp_path):
    return Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def test_missing_then_add_then_load(tmp_path):
    c = cfg(tmp_path)
    assert ic.note_missing(c, ["看书 30 分钟", "看书 30 分钟", "no chinese", "  午饭  "]) == 2
    assert ic.todo(c) == ["看书 30 分钟", "午饭"]
    n = ic.add(c, [{"zh": "看书 30 分钟", "fr": "Lecture 30 min", "en": "Reading 30 min"}])
    assert n == 1 and ic.todo(c) == ["午饭"]
    assert ic.load(c) == {"看书 30 分钟": ["Lecture 30 min", "Reading 30 min"]}
    assert ic.note_missing(c, ["看书 30 分钟"]) == 0          # 已经有译文的不再进清单


def test_bad_input_is_ignored(tmp_path):
    c = cfg(tmp_path)
    assert ic.note_missing(c, ["x" * 10 + "中" * 400, 5, None, "好"]) == 1   # 太长、不是字符串的都不要
    assert ic.add(c, [{"zh": "好", "fr": ""}, {"zh": "好"}, "bad"]) == 0       # 没有法语的不收
    (tmp_path / "i18n-content.json").write_text("{坏", encoding="utf-8")
    assert ic.load(c) == {}                                               # 文件坏了当没有，不报错


def test_todo_is_capped(tmp_path):
    c = cfg(tmp_path)
    ic.note_missing(c, [f"第{i}件" for i in range(ic.CAP + 50)])
    assert len(json.loads((tmp_path / "i18n-todo.json").read_text(encoding="utf-8"))) == ic.CAP
    assert len(ic.todo(c, limit=10)) == 10


def test_api_and_mcp(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api, mcp_server
    c = cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    monkeypatch.setattr(mcp_server, "load_config", lambda: c)
    t = TestClient(api.app)
    assert t.post("/api/i18n/missing", json={"texts": ["晚饭", "Dîner"]}).json() == {"added": 1}
    assert mcp_server.translations_todo()["texts"] == ["晚饭"]
    assert mcp_server.add_translations([{"zh": "晚饭", "fr": "Dîner", "en": "Dinner"}]) == {"saved": 1}
    assert t.get("/api/i18n/content").json() == {"晚饭": ["Dîner", "Dinner"]}
    assert mcp_server.translations_todo()["texts"] == []


def test_unreadable_memory_is_not_wiped_by_add(tmp_path):
    import pytest
    c = cfg(tmp_path)
    p = tmp_path / "i18n-content.json"
    p.write_text('{"看书": ["Lecture", "Reading"], "午饭"', encoding="utf-8")  # 写到一半的文件
    before = p.read_bytes()
    with pytest.raises(ValueError):
        ic.add(c, [{"zh": "晚饭", "fr": "Dîner", "en": "Dinner"}])
    assert p.read_bytes() == before  # 读不出来就停下，不能只剩新的一条把整份盖掉
    assert ic.load(c) == {}          # 页面那边照样能打开，只是显示中文
