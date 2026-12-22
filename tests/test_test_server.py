"""tools/test_server.py：起停测试服。临时目录里搭一个假的主仓库（代码是真的，data/ 是编的），跑真命令。"""
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import uvicorn

pytestmark = pytest.mark.skipif(os.name != "nt", reason="test_server.py 只在 Windows 上跑")
ROOT = Path(__file__).resolve().parents[1]
SECRET = "FAKE-SECRET-837"
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout.strip()


@pytest.fixture(scope="module")
def main(tmp_path_factory):
    m = tmp_path_factory.mktemp("repo") / "主仓库"
    shutil.copytree(ROOT / "src", m / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("tools", "web", "data", "vault/courses"):
        (m / d).mkdir(parents=True)
    shutil.copy(ROOT / "tools" / "test_server.py", m / "tools")
    (m / "web" / "index.html").write_text("<!doctype html>", encoding="utf-8")
    v = (m / "vault").as_posix()
    (m / "data" / "config.json").write_text(json.dumps({
        "schedule_json": f"{v}/日程.json", "courses_dir": f"{v}/courses", "db_path": "data/workbench.db",
        "vault_name": SECRET, "vault_dir": v}, ensure_ascii=False), encoding="utf-8")
    (m / "data" / "readonly.txt").write_text("x", encoding="utf-8")
    (m / "data" / "readonly.txt").chmod(0o444)  # 只读文件拷过去也只读，照样要删得掉
    (m / ".gitignore").write_text("data/\n.venv/\nvault/\n__pycache__/\n", encoding="utf-8")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(m / ".venv")], check=True, timeout=120)
    # 和真的一样：可编辑安装，不指定代码目录时导入的是主仓库的 src
    (m / ".venv/Lib/site-packages/dev.pth").write_text(
        f"{m / 'src'}\nimport site; site.addsitedir({str(Path(uvicorn.__file__).parents[1])!r})\n", encoding="utf-8")
    git(m, "init", "-q")
    git(m, "add", "-A")
    git(m, "commit", "-qm", "x")
    return m


@pytest.fixture
def temp(main, tmp_path):
    t = tmp_path / "temp"
    t.mkdir()
    yield t
    for d in t.glob("wb-review-*"):  # 测试半路失败也不留下在跑的服务
        run(main, t, "down", d)


@pytest.fixture
def worktree(main, tmp_path):
    git(main, "worktree", "add", "-q", "--detach", str(tmp_path / "工作区"))
    return tmp_path / "工作区"


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def run(main, temp, *args):
    env = os.environ | {"TEMP": str(temp), "TMP": str(temp)}
    r = subprocess.run([sys.executable, str(main / "tools" / "test_server.py"), *map(str, args)], env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=150)
    assert SECRET not in r.stdout + r.stderr
    return r


def parse(out):
    d = dict(line.split("：", 1) for line in out.splitlines() if "：" in line)
    assert set(d) == {"端口", "测试目录", "代码目录", "提交号", "没提交的改动"}, out
    return int(d["端口"]), Path(d["测试目录"]), d["提交号"]


def load(main, temp, monkeypatch):
    spec = importlib.util.spec_from_file_location("wb_test_server", main / "tools" / "test_server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return mod


def fake_dir(d, **record):
    """手工造一个和 up 建的一模一样的目录。"""
    (d / "data").mkdir(parents=True)
    (d / ".workbench-test").touch()
    (d / ".test-server.json").write_text(json.dumps({"dir": str(d.resolve()), "pid": None, "started": 0} | record), encoding="utf-8")
    return d


def version(port):
    with _direct.open(f"http://127.0.0.1:{port}/api/version", timeout=30) as r:
        return json.load(r)


def listening(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def other():
    """别人的进程：占着一个端口。"""
    p = subprocess.Popen([sys.executable, "-c", "import socket,time;s=socket.create_server(('127.0.0.1',0));"
                          "print(s.getsockname()[1],flush=True);time.sleep(300)"], stdout=subprocess.PIPE, text=True)
    p.port = int(p.stdout.readline())
    yield p
    p.kill()
    p.wait()


def test_up_then_down(main, temp):
    r = run(main, temp, "up")
    assert r.returncode == 0, r.stderr
    port, d, sha = parse(r.stdout)
    try:
        v = version(port)
        assert port != 8790 and v["test_mode"] is True and v["running"] == sha == git(main, "rev-parse", "--short=7", "HEAD")
        assert d.parent == temp and (d / ".workbench-test").is_file() and (d / "data" / "config.json").is_file()
        assert "没提交的改动：无" in r.stdout
    finally:
        r = run(main, temp, "down", d)
    assert r.returncode == 0, r.stderr
    assert not d.exists() and not listening(port) and (main / "data" / "config.json").is_file()


def test_worktree_with_uncommitted_change_at_same_commit(main, temp, worktree):
    """提交号和主仓库一样，只有代码不一样：跑的必须是工作区的。"""
    edit(worktree / "src/workbench/version.py", '"stale": bool(', '"from_worktree": True, "stale": bool(')
    r = run(main, temp, "up", "--code", worktree)
    assert r.returncode == 0, r.stderr
    port, d, sha = parse(r.stdout)
    try:
        assert version(port)["from_worktree"] is True
        assert sha == git(main, "rev-parse", "--short=7", "HEAD") and "src/workbench/version.py" in r.stdout
        assert f"代码目录：{worktree.as_posix()}" in r.stdout
    finally:
        assert run(main, temp, "down", d).returncode == 0


# 服务的日志开在测试目录里，进程没停目录就删不掉：temp 空了说明两样都收干净了
def test_up_refuses_code_from_elsewhere(main, temp, worktree):
    shutil.rmtree(worktree / "src" / "workbench")  # 于是导入的是主仓库那份
    r = run(main, temp, "up", "--code", worktree)
    assert r.returncode != 0 and "代码" in r.stderr and not r.stdout
    assert not list(temp.iterdir())


def test_up_cleans_up_when_server_dies(main, temp, worktree):
    edit(worktree / "src/workbench/__main__.py", "import logging", "raise RuntimeError(open('data/config.json').read())")
    r = run(main, temp, "up", "--code", worktree)
    assert r.returncode != 0 and "RuntimeError" in r.stderr and not r.stdout
    assert not list(temp.iterdir())


def test_up_refuses_when_not_test_mode(main, temp, worktree):
    edit(worktree / "src/workbench/api.py", '"test_mode": testmode.on()', '"test_mode": False')
    r = run(main, temp, "up", "--code", worktree)
    assert r.returncode != 0 and "test_mode" in r.stderr and not r.stdout
    assert not list(temp.iterdir())


def test_check_refuses_port_served_by_someone_else(main, temp, other, monkeypatch):
    """自己起的还活着，但应答的是别人，而且答得一模一样。"""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"test_mode": true, "running": "abc1234"}')

        def log_message(self, *_a):
            pass

    (temp / "server.log").write_text(f"CODE={main / 'src/workbench/__init__.py'}\n", encoding="utf-8")
    with HTTPServer(("127.0.0.1", 0), H) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with pytest.raises(SystemExit, match="监听"):
            load(main, temp, monkeypatch).check(other, srv.server_address[1], main, temp)
        srv.shutdown()


def test_up_says_one_line_when_code_dir_is_missing(main, temp):
    r = run(main, temp, "up", "--code", temp / "没有")
    assert r.returncode != 0 and "Traceback" not in r.stderr and len(r.stderr.splitlines()) == 1
    assert not list(temp.iterdir())


def test_down_after_up_was_killed(main, temp):
    """起到一半掐掉 up：目录在 stderr 里，照它 down，进程和目录都没了。"""
    p = subprocess.Popen([sys._base_executable, str(main / "tools" / "test_server.py"), "up"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", env=os.environ | {"TEMP": str(temp), "TMP": str(temp)})
    try:
        line = p.stderr.readline()
        d = next(temp.iterdir())
        assert d.as_posix() in line
        for _ in range(300):
            try:
                pid = json.loads((d / ".test-server.json").read_text(encoding="utf-8"))["pid"]
            except ValueError:  # 正写到一半
                pid = None
            if pid:
                break
            time.sleep(0.05)
    finally:
        p.kill()
        out, _ = p.communicate()
    assert pid and not out

    def alive():
        return str(pid) in subprocess.run(["tasklist", "/NH", "/FI", f"PID eq {pid}"], capture_output=True, text=True, errors="replace").stdout
    assert alive()  # 只掐了 up，服务还在跑
    r = run(main, temp, "down", d)
    assert r.returncode == 0, r.stderr
    assert not d.exists() and not alive()


def test_down_before_server_was_started(main, temp):
    d = fake_dir(temp / "wb-review-x")
    assert run(main, temp, "down", d).returncode == 0 and not d.exists()


def test_up_moves_to_another_port_when_taken(main, temp, other, monkeypatch, capsys):
    mod = load(main, temp, monkeypatch)
    real, ports = mod.free_port, [other.port]
    monkeypatch.setattr(mod, "free_port", lambda: ports.pop() if ports else real())
    mod.up(main)
    port, d, _ = parse(capsys.readouterr().out)
    try:
        assert not ports and port != other.port and version(port)["test_mode"] is True
        assert other.poll() is None and listening(other.port)
        r = json.loads((d / ".test-server.json").read_text(encoding="utf-8"))
        mod.stop(r["pid"], r["started"])  # 服务自己先没了，down 照样要把副本删掉
        assert not listening(port)
    finally:
        mod.down(d)
    assert other.poll() is None and not d.exists()


def test_down_touches_nothing_that_does_not_match(main, temp, other):
    plain, marked, copied = temp / "wb-review-plain", temp / "wb-review-marked", temp / "wb-review-copied"
    for d in (plain, marked):
        d.mkdir()
        (d / "keep.txt").write_text("别人的", encoding="utf-8")
    (marked / ".workbench-test").touch()  # 照 README 手工建的：有标记，但不是 up 建的
    port, d, _ = parse(run(main, temp, "up").stdout)
    record = d / ".test-server.json"
    good = record.read_text(encoding="utf-8")
    try:
        copied.mkdir()
        (copied / ".workbench-test").touch()
        shutil.copy(record, copied)
        outside, unnamed = fake_dir(temp.parent / "wb-review-out"), fake_dir(temp / "别的")  # 记录和标记都对，地方或名字不对
        for bad in (temp / "wb-review-nothing", plain, marked, copied, outside, unnamed):
            r = run(main, temp, "down", bad)
            assert r.returncode != 0 and bad.as_posix() in r.stderr, bad
        assert (outside / "data").is_dir() and (unnamed / "data").is_dir()
        (d / ".workbench-test").rename(d / "x")
        assert run(main, temp, "down", d).returncode != 0  # 标记没了
        (d / "x").rename(d / ".workbench-test")
        record.write_text(json.dumps(json.loads(good) | {"pid": other.pid}), encoding="utf-8")
        r = run(main, temp, "down", d)
        assert r.returncode != 0 and "顶用" in r.stderr and d.as_posix() in r.stderr and "密钥和个人数据" in r.stderr and "手动删" in r.stderr
        # 服务在跑、进程号还没来得及记：删不掉要照实报，而且一样都没删，记录还在
        record.write_text(json.dumps(json.loads(good) | {"pid": None}), encoding="utf-8")
        r = run(main, temp, "down", d)
        assert r.returncode != 0 and "可能还有进程在用" in r.stderr and d.as_posix() in r.stderr
        assert record.is_file() and (d / ".workbench-test").is_file() and (d / "data" / "config.json").is_file()
        assert other.poll() is None and version(port)["test_mode"] is True
        assert (plain / "keep.txt").is_file() and (marked / "keep.txt").is_file() and copied.is_dir() and (d / "data").is_dir()
    finally:
        record.write_text(good, encoding="utf-8")
        assert run(main, temp, "down", d).returncode == 0
    assert not listening(port) and not d.exists()
