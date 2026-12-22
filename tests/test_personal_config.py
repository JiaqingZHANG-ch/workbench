"""config.json 里关于使用者的可选键：不填用通用说法，填了才带上。内容都是编的。"""
from datetime import date
from types import SimpleNamespace

from workbench import chat, french_daily, memory_digest
from workbench.config import from_raw

BASE = {"schedule_json": "s.json", "courses_dir": "c", "vault_name": "V"}


def cfg(tmp_path, **kw):
    return from_raw({**BASE, "db_path": str(tmp_path / "w.db"), **kw})


def test_about_me_only_when_set(tmp_path):
    assert chat.about(cfg(tmp_path)) == ""
    assert chat.about(cfg(tmp_path, about_me="母语中文，法语 B1")).endswith("学生背景：母语中文，法语 B1")


def test_french_scenes_replace_defaults(tmp_path):
    d = date(2026, 12, 22)
    assert french_daily.scene(cfg(tmp_path), d)["fr"] in [f for f, _ in french_daily.SCENES]
    assert french_daily.scene(cfg(tmp_path, french_scenes=[["Un café ?", "来杯咖啡？"]]), d) == {"fr": "Un café ?", "zh": "来杯咖啡？"}


def test_bad_french_scenes_fall_back_to_defaults(tmp_path):
    d = date(2026, 12, 22)
    for bad in (["Un café ?"], [["Un café ?"]], [["Un café ?", None]], "ab", {"fr": "zh"}, [["a", "b"], ["c", "d", "e"]]):
        assert french_daily.scene(cfg(tmp_path, french_scenes=bad), d) == french_daily.scene(cfg(tmp_path), d), bad


def test_commute_hint_reaches_the_prompt(tmp_path, monkeypatch):
    seen = {}

    def runner(**kw):
        seen.update(kw)
        raise RuntimeError("到这里就够了")
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(tool_runner=runner)))
    for hint in ("", "在 Gare 上车"):
        monkeypatch.setattr(chat, "load_config", lambda: cfg(tmp_path, commute_hint=hint))
        try:
            chat.reply([{"role": "user", "content": "下一班车"}], client=client)
        except RuntimeError:
            pass
        assert ("在 Gare 上车" in seen["system"][0]["text"]) == bool(hint)
        assert seen["system"][0]["text"].startswith(chat.SYSTEM)


def test_digest_reads_sessions_of_the_vault_folder_only(tmp_path):
    projects = tmp_path / "projects"
    for name in ("D--Notes----", "D--Other"):
        m = projects / name / "memory"
        m.mkdir(parents=True)
        (m / "a.md").write_text(f"来自 {name}", encoding="utf-8")
    day = date.today()
    out = memory_digest.digest(cfg(tmp_path, vault_dir="D:/Notes/知识库"), day, projects)
    assert "来自 D--Notes----" in out and "D--Other" not in out
    assert "来自" not in memory_digest.digest(cfg(tmp_path), day, projects)  # 没配知识库：一个项目都不读
