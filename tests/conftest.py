"""测试公共保险：测试期间任何写入真实知识库（U:/Obsidian/AI知识库）的操作都直接拦下并让测试失败。"""
import builtins
import io
import os
import sqlite3

import pytest

REAL_VAULT = os.path.normcase(os.path.abspath("U:/Obsidian/AI知识库"))
_WRITE_MODES = set("wax+")
_WRITE_FLAGS = (
    os.O_WRONLY
    | os.O_RDWR
    | os.O_CREAT
    | os.O_TRUNC
    | os.O_APPEND
)


def _in_real_vault(path) -> bool:
    if path is None or isinstance(path, int):
        return False
    try:
        raw = os.fsdecode(os.fspath(path))
    except TypeError:
        return False
    if not raw or raw == ":memory:":
        return False
    norm = os.path.normcase(os.path.abspath(raw))
    return norm == REAL_VAULT or norm.startswith(REAL_VAULT + os.sep)


@pytest.fixture(autouse=True)
def forbid_real_vault_writes(monkeypatch):
    """拦住所有落进真实知识库的写/改/删/建目录操作（只读照常）；即使业务代码 swallow 异常，结束时也会让测试失败。"""
    violations: list[str] = []

    def check(op: str, *paths):
        for p in paths:
            if _in_real_vault(p):
                msg = f"测试禁止写入真实知识库（{op}）：{p}"
                violations.append(msg)
                raise AssertionError(msg)

    orig_open = builtins.open

    def guarded_open(file, mode="r", *args, **kwargs):
        m = mode if isinstance(mode, str) else ""
        if _WRITE_MODES.intersection(m):
            check(f"open({m!r})", file)
        return orig_open(file, mode, *args, **kwargs)

    orig_os_open = os.open

    def guarded_os_open(path, flags, *args, **kwargs):
        if flags & _WRITE_FLAGS:
            check("os.open", path)
        return orig_os_open(path, flags, *args, **kwargs)

    def wrap_one(name, fn):
        def inner(path, *args, **kwargs):
            check(name, path)
            return fn(path, *args, **kwargs)
        return inner

    def wrap_two(name, fn):
        def inner(src, dst, *args, **kwargs):
            check(name, src, dst)
            return fn(src, dst, *args, **kwargs)
        return inner

    orig_connect = sqlite3.connect

    def guarded_connect(database, *args, **kwargs):
        if not (isinstance(database, str) and "mode=ro" in database):
            check("sqlite3.connect", database)
        return orig_connect(database, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_open)
    monkeypatch.setattr(os, "open", guarded_os_open)
    for name in ("unlink", "remove", "mkdir", "makedirs", "rmdir"):
        monkeypatch.setattr(os, name, wrap_one(f"os.{name}", getattr(os, name)))
    for name in ("replace", "rename"):
        monkeypatch.setattr(os, name, wrap_two(f"os.{name}", getattr(os, name)))
    monkeypatch.setattr(sqlite3, "connect", guarded_connect)

    yield
    assert not violations, "\n".join(violations)


@pytest.fixture(autouse=True)
def no_background_ai(monkeypatch):
    """法语页打开时会在后台叫 AI 出今天的新句；测试里不许真的去调（会花钱、还会在测试结束后写临时目录）。"""
    from workbench import french_life
    monkeypatch.setattr(french_life, "_kick", lambda cfg, today: False)


@pytest.fixture(autouse=True)
def isolate_user_split(monkeypatch, tmp_path):
    """测试默认不读本机 data/gym-split.json，免得主仓库跑 pytest 读到个人计划；测用户文件的用例显式覆盖 USER_SPLIT。"""
    from workbench.gym import rules
    monkeypatch.setattr(rules, "USER_SPLIT", tmp_path / "no-such-gym-split.json")
