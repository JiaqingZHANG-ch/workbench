"""起停测试服（只在 Windows 上用）：拷一份主仓库的 data/，用测试模式起，核对跑的就是要查的代码。

  python tools/test_server.py up [--code <工作区>]   不写 --code 就查主仓库
  python tools/test_server.py down <测试目录>        停掉、删副本

退出码非 0 就是没起来或没收干净，原因在 stderr。副本里有密钥和个人数据，用完一定要 down。
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

PREFIX, MARK, RECORD, LOG = "wb-review-", ".workbench-test", ".test-server.json", "server.log"
# 和 -m workbench 一样，只多写一行：这个进程导入的是哪份代码
BOOT = "import runpy, workbench; print('CODE=' + workbench.__file__, flush=True); runpy.run_module('workbench', run_name='__main__')"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), "-c", "core.quotepath=false", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"{cwd} 不是能用的 git 目录")
    return r.stdout.rstrip()


def free_port() -> int:
    while True:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port != 8790:
            return port


def listeners(port: int) -> set[int]:
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace").stdout
    rows = [line.split() for line in out.splitlines()]
    return {int(r[-1]) for r in rows if len(r) == 5 and r[1].endswith(f":{port}") and r[2] == "0.0.0.0:0"}


@contextmanager
def process(pid: int):
    """(句柄, 启动时间)；没有这个进程时句柄是 None。拿着句柄，进程号就不会被别的程序顶用。"""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x101001, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION | TERMINATE
    if not h:
        if ctypes.get_last_error() != 87:  # 87 = 没有这个进程
            raise SystemExit(f"进程 {pid} 打不开，核对不了是不是 up 起的，没停也没删")
        yield None, 0
        return
    h = wintypes.HANDLE(h)
    try:
        t = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(h, *map(ctypes.byref, t)):
            raise SystemExit(f"进程 {pid} 的启动时间读不到，没停也没删")
        yield h, t[0].dwHighDateTime << 32 | t[0].dwLowDateTime
    finally:
        k.CloseHandle(h)


def stop(pid: int, started: int) -> None:
    k = ctypes.WinDLL("kernel32")
    with process(pid) as (h, now):
        if h is None:
            return
        if now != started:
            raise SystemExit(f"进程号 {pid} 已经被别的程序顶用，没停也没删")
        if k.WaitForSingleObject(h, 0):  # 0 = 已经退出
            k.TerminateProcess(h, 1)
            if k.WaitForSingleObject(h, 10000):
                raise SystemExit(f"进程 {pid} 停不掉，目录没删")


def _writable(fn, path, _exc) -> None:
    os.chmod(path, stat.S_IWRITE)  # 拷来的只读文件，Windows 上要先去掉只读才删得掉
    fn(path)


def remove(t: Path) -> None:
    for _ in range(10):
        try:
            (t / LOG).unlink(missing_ok=True)  # 服务一直开着日志：它还活着这一步就删不动，别的都还没碰
            for d in [*filter(Path.is_dir, t.iterdir()), t]:  # 标记和记录留到最后，删一半卡住了还能再 down
                shutil.rmtree(d, onexc=_writable)
            return
        except OSError:
            if not t.exists():
                return
            time.sleep(0.5)  # 进程刚停，文件可能还被占着
    raise SystemExit("没删干净，可能还有进程在用")


def record(t: Path, pid: int | None = None, started: int = 0) -> None:
    (t / RECORD).write_text(json.dumps({"dir": str(t), "pid": pid, "started": started}), encoding="utf-8")


def left(t: Path) -> str:
    return f"{t.as_posix()} 还在，里面可能有密钥和个人数据，要人看过再手动删"


def start(repo: Path, code: Path, t: Path, port: int) -> subprocess.Popen:
    """直接用 .venv 背后的解释器：.venv 的 python.exe 会再拉起一个子进程，进程号就对不上了（multiprocessing 也这么做）。"""
    venv = repo / ".venv"
    home = re.search(r"^home\s*=\s*(.+?)\s*$", (venv / "pyvenv.cfg").read_text(encoding="utf-8"), re.M)[1]
    env = os.environ | {"__PYVENV_LAUNCHER__": str(venv / "Scripts" / "python.exe"), "PYTHONPATH": str(code / "src"),
                        "PYTHONUTF8": "1", "WORKBENCH_TEST_DIR": str(t), "WORKBENCH_PORT": str(port)}
    with open(t / LOG, "w", encoding="utf-8") as log:
        return subprocess.Popen([os.path.join(home, "python.exe"), "-B", "-c", BOOT], cwd=t, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)


def wait(p: subprocess.Popen, port: int) -> set[int]:
    """等到有人监听这个端口、或进程退出、或超时；返回监听的进程号。"""
    end = time.monotonic() + 80
    while not (found := listeners(port)) and p.poll() is None and time.monotonic() < end:
        time.sleep(0.3)
    return found


def why(t: Path) -> str:
    """日志里只挑出错位置和错误类型：错误原文可能带着配置内容。"""
    log = (t / LOG).read_text(encoding="utf-8", errors="replace")
    return "；".join(re.findall(r'^(?: +File ".+", line \d+|[\w.]+(?:Error|Exception|Blocked)(?=:|$))', log, re.M)[-2:]).strip()


def check(p: subprocess.Popen, port: int, code: Path, t: Path) -> dict:
    if p.poll() is not None:
        raise SystemExit(f"测试服起来就退出了（退出码 {p.returncode}）{why(t)}")
    if listeners(port) != {p.pid}:
        raise SystemExit(f"等了 80 秒，端口 {port} 还不是测试服在监听 {why(t)}")
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(f"http://127.0.0.1:{port}/api/version", timeout=20) as r:
            v = json.load(r)
    except (OSError, ValueError) as e:
        raise SystemExit(f"测试服不应答：{type(e).__name__}") from e
    if v.get("test_mode") is not True:
        raise SystemExit("test_mode 不是 true，连的可能是真库")
    used = Path(re.search(r"^CODE=(.+)$", (t / LOG).read_text(encoding="utf-8"), re.M)[1]).parents[2]
    if not used.samefile(code):
        raise SystemExit(f"代码不是从 {code} 来的，实际是 {used}")
    return v


def up(code: Path | None) -> None:
    # 脚本放在哪个工作区里跑都一样：数据和 .venv 只用主仓库的
    repo = Path(git(Path(__file__).resolve().parent, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    code = Path(git(code or repo, "rev-parse", "--show-toplevel"))
    t, p = Path(tempfile.mkdtemp(prefix=PREFIX)).resolve(), None
    try:
        (t / MARK).touch()
        record(t)
        print(f"测试目录：{t.as_posix()}（中途被掐也要 down 它）", file=sys.stderr, flush=True)
        try:
            shutil.copytree(repo / "data", t / "data")
        except OSError as e:
            raise SystemExit(f"拷 data/ 没成功：{type(e).__name__}") from e
        for _ in range(3):
            port = free_port()
            p = start(repo, code, t, port)
            with process(p.pid) as (_, started):
                record(t, p.pid, started)
            if not wait(p, port) - {p.pid}:
                break
            p.kill()  # 挑好到起来之间端口被别人占了：换一个，别人的不动
            p.wait()
        else:
            raise SystemExit("换了 3 次端口，都被别人占着")
        v = check(p, port, code, t)
        dirty = git(code, "status", "--short")
    except BaseException as e:
        if p:
            p.kill()
            p.wait()
        try:
            remove(t)
        except SystemExit as e2:
            raise SystemExit(f"{e}\n{e2}：{left(t)}") from e
        raise
    print(f"端口：{port}\n测试目录：{t.as_posix()}\n代码目录：{code.as_posix()}\n提交号：{v['running']}\n没提交的改动：{chr(10) + dirty if dirty else '无'}")


def down(d: Path) -> None:
    t = d.resolve()
    if not t.is_dir():
        raise SystemExit(f"没有这个目录：{t.as_posix()}")
    try:
        r = json.loads((t / RECORD).read_text(encoding="utf-8"))
        pid, started = r["pid"], r["started"]
        ours = (t / MARK).is_file() and Path(r["dir"]) == t
    except (OSError, ValueError, KeyError):
        ours = False
    if not ours or t.parent != Path(tempfile.gettempdir()).resolve() or not t.name.startswith(PREFIX):
        raise SystemExit(f"不是 up 建的测试目录，没动：{left(t)}")
    try:
        if pid is not None:  # 空的：up 在起服之前就被掐了
            stop(pid, started)
        remove(t)
    except SystemExit as e:
        raise SystemExit(f"{e}：{left(t)}") from e
    print(f"已停，已删：{t.as_posix()}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("up").add_argument("--code", type=Path)
    sub.add_parser("down").add_argument("dir", type=Path)
    a = ap.parse_args()
    up(a.code) if a.cmd == "up" else down(a.dir)
