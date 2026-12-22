"""正在跑的提交和硬盘上的提交：合并了没重启要看得出来。"""
import asyncio
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient

from workbench import api, events, health, version


def git(root, *a):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q")
    git(r, "commit", "-q", "--allow-empty", "-m", "一")
    return r


def test_disk_matches_git(repo, tmp_path):
    assert version.disk(repo) == git(repo, "rev-parse", "HEAD")
    git(repo, "worktree", "add", "-q", "-b", "side/one", str(tmp_path / "wt"))
    git(tmp_path / "wt", "commit", "-q", "--allow-empty", "-m", "二")
    assert version.disk(tmp_path / "wt") == git(tmp_path / "wt", "rev-parse", "HEAD") != version.disk(repo)
    git(repo, "pack-refs", "--all")
    assert version.disk(tmp_path / "wt") == git(tmp_path / "wt", "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "--detach")
    assert version.disk(repo) == git(repo, "rev-parse", "HEAD")


def test_no_git_is_unknown_not_stale(tmp_path, monkeypatch):
    assert version.disk(tmp_path) is None
    monkeypatch.setattr(version, "ROOT", tmp_path)
    assert version.info()["stale"] is False


def put(repo, files, msg):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


@pytest.fixture
def running(repo, monkeypatch):
    """假装服务是从这个仓库现在的样子启动的。"""
    put(repo, {"src/workbench/a.py": b"A = 1\n", "src/workbench/gym/x.json": b"{}\n", "uv.lock": b"1\n",
               "pyproject.toml": b"1\n", "web/app.js": b"1\n", "README.md": b"1\n"}, "底")
    monkeypatch.setattr(version, "ROOT", repo)
    monkeypatch.setattr(version, "RUNNING", version.disk(repo))
    monkeypatch.setattr(version, "RUNNING_CODE", version.code(repo))
    return repo


@pytest.mark.parametrize("name, stale", [
    ("src/workbench/a.py", True), ("src/workbench/gym/x.json", True), ("src/workbench/new.py", True),
    ("uv.lock", True), ("pyproject.toml", True),
    ("web/app.js", False), ("README.md", False), ("tests/test_a.py", False), ("tools/t.py", False),
    ("src/workbench/__pycache__/a.cpython-314.pyc", False)])
def test_only_what_the_process_uses_needs_a_restart(running, name, stale):
    old = version.info()
    assert old["stale"] is False
    put(running, {name: b"changed\n"}, "合并")
    new = version.info()
    assert new["stale"] is stale
    assert new["running"] == old["running"] and new["disk"] != old["disk"]  # 两个提交号照旧都给


def test_uncommitted_edit_needs_restart_and_undo_clears_it(running):
    f = running / "src/workbench/a.py"
    f.write_bytes(b"A = 2\n")
    v = version.info()
    assert v["stale"] is True and v["running"] == v["disk"]
    f.write_bytes(b"A = 1\r\n")  # 退回原样：修改时间变了、git 换了换行符，内容没变
    assert version.info()["stale"] is False
    f.unlink()
    assert version.info()["stale"] is True


@pytest.mark.parametrize("name", ["HEAD", "packed-refs"])
def test_garbage_in_git_is_unknown(repo, name):
    if name == "packed-refs":
        (repo / ".git/HEAD").write_text("ref: refs/heads/none\n", encoding="utf-8")
    (repo / ".git" / name).write_bytes(b"\xff\xfe\x00\x81")
    assert version.disk(repo) is None
    (repo / ".git/HEAD").write_text("not a commit\n", encoding="utf-8")
    assert version.disk(repo) is None


@pytest.mark.parametrize("config", [False, True])
def test_stuck_git_does_not_stop_the_service(running, monkeypatch, tmp_path, config):
    """U 盘卡住时读 .git 一直不返回：健康检查照样按时回，事件循环不停，版本算未知。"""
    cfg = tmp_path / "config.json"
    if config:
        cfg.write_text('{"schedule_json": "s", "courses_dir": "c", "db_path": "d.db", "vault_name": "V"}', encoding="utf-8")
    monkeypatch.setattr(health, "CONFIG", cfg)
    monkeypatch.setattr(health, "CHECK_TIMEOUT", 0.5)
    release = threading.Event()
    monkeypatch.setattr(version, "disk", lambda root=None: release.wait(5) and None)

    async def go():
        gaps, last = [], time.perf_counter()
        t0 = last
        job = asyncio.ensure_future(health.report())
        while not job.done():
            await asyncio.sleep(0.02)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now
        release.set()
        return job.result(), time.perf_counter() - t0, max(gaps)
    r, took, gap = asyncio.run(go())
    assert gap < 0.4, f"事件循环停了 {gap:.1f} 秒"
    assert took < 2, f"健康检查用了 {took:.1f} 秒"
    assert r["version"] == {"running": version.RUNNING[:7], "disk": None, "stale": False}


def test_merged_but_not_restarted_is_reported(running, monkeypatch, tmp_path):
    repo = running
    monkeypatch.setattr(health, "CONFIG", tmp_path / "none.json")
    c = TestClient(api.app)
    old = git(repo, "rev-parse", "HEAD")
    for url in ("/api/version", "/api/health"):
        d = c.get(url).json()
        assert (d.get("version") or d)["stale"] is False, url
    put(repo, {"src/workbench/a.py": b"A = 2\n"}, "合并了新版")
    new = git(repo, "rev-parse", "HEAD")
    for url in ("/api/version", "/api/health"):
        d = c.get(url).json()
        v = d.get("version") or d
        assert v["stale"] is True and old.startswith(v["running"]) and new.startswith(v["disk"]), url


def test_merge_reaches_open_pages(repo, monkeypatch, tmp_path):
    """只改了后端代码也要推给开着的页面，不然提醒要等下次重连才出来。"""
    from types import SimpleNamespace as NS
    monkeypatch.setattr(version, "ROOT", repo)
    cfg = NS(schedule_json=tmp_path / "s", courses_dir=tmp_path, db_path=tmp_path / "d", map_progress_json=tmp_path / "m",
             vault_dir=None)
    old = events.snapshot(cfg)
    git(repo, "commit", "-q", "--allow-empty", "-m", "二")
    assert events.changed(old, events.snapshot(cfg)) == {"web"}
    old = events.snapshot(cfg)
    put(repo, {"src/a.py": b"1"}, "三")
    old = events.snapshot(cfg)
    (repo / "src/a.py").write_bytes(b"22")  # 没提交也推
    assert events.changed(old, events.snapshot(cfg)) == {"web"}
