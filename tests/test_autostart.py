"""autostart.ps1：卡死才重启、只结束本仓库的工作台、1 小时最多 3 次。

在临时目录搭一个假仓库：autostart.ps1 + 自己的 .venv + 一个假的 workbench 包（只监听不应答，或回 degraded），
用随机空闲端口跑真脚本。永远碰不到 8790。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="autostart.ps1 只在 Windows 上跑")
ROOT = Path(__file__).resolve().parents[1]
BASE = Path(getattr(sys, "_base_executable", sys.executable))
FAKE = '''import json, os, socket, time
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(os.environ["WORKBENCH_PORT"])
if os.environ.get("FAKE_MODE") == "uvlike":  # 像 uv 的 venv 启动器：拉起基础解释器，命令行里是它自己的路径（还多一个空格）
    import subprocess, sys
    sys.exit(subprocess.call(f'"{os.environ['FAKE_BASE']}"  -m workbench', env={**os.environ, "FAKE_MODE": "hang"}))
elif os.environ.get("FAKE_MODE") == "hang":  # 只监听不应答，像事件循环被堵住
    s = socket.socket(); s.bind(("127.0.0.1", port)); s.listen(16); time.sleep(120)
else:
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            b = json.dumps({"status": "degraded"}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture(scope="module")
def venv(tmp_path_factory):
    d = tmp_path_factory.mktemp("venv") / ".venv"
    subprocess.run([str(BASE), "-m", "venv", "--without-pip", str(d)], check=True, timeout=120)
    return d


@pytest.fixture(scope="module")
def uv_venv(tmp_path_factory):
    """venv 的 python.exe 是一个真解释器（基础 python 的拷贝），由它按 uv 启动器的样子拉起子进程。"""
    d = tmp_path_factory.mktemp("uvvenv") / ".venv"
    (d / "Scripts").mkdir(parents=True)
    for f in [BASE, *BASE.parent.glob("*.dll")]:
        shutil.copy(f, d / "Scripts")
    (d / "pyvenv.cfg").write_text(f"home = {BASE.parent}\n", encoding="utf-8")
    return d


def _repo(dest: Path, venv: Path) -> Path:
    shutil.copy(ROOT / "autostart.ps1", dest)
    (dest / "data").mkdir()
    (dest / "workbench").mkdir()
    (dest / "workbench" / "__main__.py").write_text(FAKE, encoding="utf-8")
    shutil.copytree(venv, dest / ".venv")
    return dest


@pytest.fixture
def repo(tmp_path, venv):
    return _repo(tmp_path, venv)


@pytest.fixture
def uv_repo(tmp_path, uv_venv):
    return _repo(tmp_path, uv_venv)


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
    assert p != 8790
    return p


def _listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _serve(repo: Path, port: int, mode: str, python: Path | None = None) -> subprocess.Popen:
    env = {**os.environ, "WORKBENCH_PORT": str(port), "FAKE_MODE": mode, "FAKE_BASE": str(BASE)}
    p = subprocess.Popen([str(python or repo / ".venv" / "Scripts" / "python.exe"), "-m", "workbench"], cwd=repo, env=env,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(50):
        if _listening(port):
            return p
        time.sleep(0.1)
    raise AssertionError("假工作台没起来")


def _alive(pid: int) -> bool:
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT：还在跑
    finally:
        k.CloseHandle(h)


def _kill_tree(pid: int):
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)


def _autostart(repo: Path, port: int) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if k != "FAKE_MODE"}
    # 输出写文件不用管道：脚本拉起的新工作台会继承句柄，管道就永远等不到结束
    with open(repo / "ps.out", "wb") as out:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(repo / "autostart.ps1"),
                            "-Port", str(port), "-TimeoutSec", "1", "-RecheckSec", "0"],
                           stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=90, env=env)
    log = repo / "data" / "autostart.log"
    return r.returncode, log.read_text(encoding="utf-8-sig") if log.exists() else ""


def test_bad_path_is_not_ours_and_quiet(tmp_path):
    """Test-OurPython 遇到带非法字符的路径：当作不是本仓库的，不往 stderr 打报错。"""
    probe = tmp_path / "probe.ps1"
    probe.write_text(r"""param($src)
$ast = [Management.Automation.Language.Parser]::ParseFile($src, [ref]$null, [ref]$null)
$f = $ast.Find({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Test-OurPython' }, $true)
Invoke-Expression $f.Extent.Text
$venvPy = 'C:\x\python.exe'
Test-OurPython 'C:\a<b>|c\python.exe'
Test-OurPython 'C:\X\Python.exe'
""", encoding="utf-8-sig")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(probe), str(ROOT / "autostart.ps1")],
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.split() == ["False", "True"] and r.stderr == ""


def test_waits_for_killed_process_before_rotating_logs():
    src = (ROOT / "autostart.ps1").read_text(encoding="utf-8-sig")
    kill, wait, rotate = src.index("$proc.Kill()"), src.index("$proc.WaitForExit(5000)"), src.index("Move-Item")
    assert kill < wait < rotate


def test_degraded_is_left_alone(repo):
    port = _port()
    p = _serve(repo, port, "degraded")
    try:
        code, log = _autostart(repo, port)
        assert code == 0 and log == "" and p.poll() is None and _listening(port)
    finally:
        _kill_tree(p.pid)


def test_looks_like_workbench_but_other_python_is_not_killed(repo):
    port = _port()
    p = _serve(repo, port, "hang", python=BASE)  # 命令行也是 -m workbench，但不是这个仓库的 venv
    try:
        code, log = _autostart(repo, port)
        assert code == 1 and "不是本仓库的工作台" in log and "结束" not in log
        assert p.poll() is None and _listening(port)
    finally:
        _kill_tree(p.pid)


def test_restart_cap(repo):
    port = _port()
    now = datetime.now().astimezone()
    (repo / "data" / "autostart-restarts.txt").write_text(
        "\n".join((now - timedelta(minutes=m)).isoformat() for m in (5, 20, 50)), encoding="utf-8")
    p = _serve(repo, port, "hang")
    try:
        code, log = _autostart(repo, port)
        assert code == 1 and "1 小时内已经重启过 3 次" in log and "结束卡住" not in log
        assert p.poll() is None and _listening(port)
    finally:
        _kill_tree(p.pid)


def test_hung_workbench_is_restarted(repo):
    port = _port()
    (repo / "data" / "autostart-restarts.txt").write_text((datetime.now() - timedelta(hours=2)).isoformat(), encoding="utf-8")
    (repo / "data" / "workbench.err.log").write_text("上一次的堆栈", encoding="utf-8")
    p = _serve(repo, port, "hang")
    new = None
    try:
        code, log = _autostart(repo, port)
        assert code == 0, log
        assert "两次都没应答（超时、超时）" in log and "结束卡住的工作台进程" in log and "启动工作台" in log
        killed = int(log.split("结束卡住的工作台进程 ", 1)[1].split()[0])
        assert not _alive(killed)  # 脚本返回前已经等它真退出
        new = int(log.rsplit("进程 ", 1)[1].split("）")[0])
        for _ in range(50):  # 新起来的假工作台（默认回 degraded）
            if _listening(port):
                break
            time.sleep(0.1)
        assert _listening(port)
        assert p.wait(5) is not None  # 旧的 venv 启动器跟着子进程退了
        restarts = (repo / "data" / "autostart-restarts.txt").read_text(encoding="utf-8-sig").split()
        assert len(restarts) == 1  # 两小时前那次过期了，只剩这次
        assert (repo / "data" / "workbench.err.log.prev").read_text(encoding="utf-8") == "上一次的堆栈"
    finally:
        _kill_tree(p.pid)
        if new:
            _kill_tree(new)


def _listener_pid(port: int) -> int:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                        f"(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort {port} -State Listen).OwningProcess"],
                       capture_output=True, text=True, timeout=60)
    return int(r.stdout.split()[0])


def test_uv_launcher_child_is_ours_and_restarted(uv_repo):
    """真机布局：监听的是启动器拉起的基础解释器，命令行写的是它自己的路径；父进程才是本仓库 venv 的 python。"""
    port = _port()
    p = _serve(uv_repo, port, "uvlike")
    new = None
    try:
        child = _listener_pid(port)
        assert child != p.pid
        code, log = _autostart(uv_repo, port)
        assert code == 0, log
        assert f"结束卡住的工作台进程 {child}" in log and "启动工作台" in log
        assert not _alive(child) and p.wait(5) is not None  # 子进程被结束，启动器跟着退
        new = int(log.rsplit("进程 ", 1)[1].split("）")[0])
        for _ in range(50):
            if _listening(port):
                break
            time.sleep(0.1)
        assert _listening(port)
    finally:
        _kill_tree(p.pid)
        if new:
            _kill_tree(new)


def test_uv_style_child_of_other_python_is_not_killed(uv_repo):
    """同样的父子布局，但父进程是别处的 python -m workbench（不是本仓库 venv）：不动。"""
    port = _port()
    p = _serve(uv_repo, port, "uvlike", python=BASE)
    try:
        code, log = _autostart(uv_repo, port)
        assert code == 1 and "不是本仓库的工作台" in log and "结束" not in log
        assert p.poll() is None and _listening(port)
    finally:
        _kill_tree(p.pid)
