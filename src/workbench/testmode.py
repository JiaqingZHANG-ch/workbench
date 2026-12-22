"""测试模式：谁起测试用的工作台，都不碰真东西。

WORKBENCH_TEST_DIR=<目录> 打开（目录里要有 .workbench-test 这个空文件，免得误指到真目录），没设就是关，什么都不装。
打开后工作目录换到那里，整个进程只在一处拦（sys.addaudithook）：不连任何网络（含本机代理和 Ollama），
不改这个目录以外的文件，不启动别的程序。拦下来抛 Blocked；读文件照常。
shortcut: 只拦得住触发 Python 审计事件的操作；C 扩展自己写文件或联网拦不到，以后加这类依赖要重新核对。
SQLite 也是：打开哪个库拦得住，连上以后用 ATTACH、VACUUM INTO 写到别处拦不到（现在的代码没用这两样）。
"""
import asyncio
import os
import socket
import sys
import tempfile
from urllib.parse import unquote, urlsplit

VAR = "WORKBENCH_TEST_DIR"
MARK = ".workbench-test"
NO_NET = "测试模式下不连外网"
NO_WRITE = "测试模式下不改测试目录以外的文件"
NO_RUN = "测试模式下不启动别的程序"
_root: str | None = None


class Blocked(OSError):
    """继承 OSError：现有代码按「连不上 / 写不了」处理。不能用 PermissionError，tempfile 在 Windows 上遇到它会一直重试。"""


def on() -> bool:
    return _root is not None


def _real(path) -> str:
    return os.path.normcase(os.path.realpath(os.fsdecode(path)))


def _inside(path) -> bool:
    if isinstance(path, int):  # 已经打开的文件号：打开那一步查过了
        return True
    p = _real(path)
    return p == _root or p.startswith(_root + os.sep) or p == _real(os.devnull)


def _write(*paths) -> None:
    if not all(_inside(p) for p in paths):
        raise Blocked(NO_WRITE)


_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _open(path, _mode, flags) -> None:
    if (flags or 0) & _FLAGS:
        _write(path)


def _sqlite(db) -> None:
    db = os.fsdecode(db)
    if db.startswith("file:"):
        db = unquote(urlsplit(db).path)
        if os.name == "nt" and db[2:3] == ":":  # /C:/x → C:/x
            db = db[1:]
    if db not in ("", ":memory:"):  # 只读打开也算：WAL 库会在旁边建 -shm
        _write(db)


def _net(*_a) -> None:
    raise Blocked(NO_NET)


def _connect(*_a) -> None:
    # Windows 的 asyncio 用一对本机连接当管道，只放行标准库这一处（0 本函数 / 1 钩子 / 2 调用的人）
    if sys._getframe(2).f_code is not socket._fallback_socketpair.__code__:
        raise Blocked(NO_NET)


def _lookup(host, *_a) -> None:
    host = os.fsdecode(host) if host else ""
    if host not in ("", "localhost", "127.0.0.1", "::1"):
        raise Blocked(NO_NET)


def _run(*_a) -> None:
    raise Blocked(NO_RUN)


_RULES = {
    "open": _open,
    **dict.fromkeys(("os.remove", "os.mkdir", "os.rmdir", "os.truncate", "os.utime", "os.chmod"), lambda p, *_: _write(p)),
    **dict.fromkeys(("os.rename", "os.link", "os.symlink"), lambda a, b, *_: _write(a, b)),
    "_winapi.CopyFile2": lambda _src, dst, *_: _write(dst),  # shutil.copy2 在 Windows 上走它，不触发 open
    "sqlite3.connect": _sqlite,
    "socket.connect": _connect,
    **dict.fromkeys(("socket.sendto", "socket.sendmsg"), _net),
    **dict.fromkeys(("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"), _lookup),
    **dict.fromkeys(("subprocess.Popen", "os.system", "os.startfile", "os.exec", "os.spawn", "os.posix_spawn",
                     "_winapi.CreateProcess", "webbrowser.open"), _run),
}


def _hook(event: str, args: tuple) -> None:
    rule = _RULES.get(event)
    if rule:
        rule(*args)


def install() -> None:
    global _root
    raw = os.environ.get(VAR)
    if raw is None:
        return
    if not raw.strip() or not os.path.isfile(os.path.join(raw, MARK)):
        sys.exit(f"{VAR} 要指向一个放了 {MARK} 空文件的测试目录；没有就不启动，不退回正常模式")
    root = _real(raw)
    os.chdir(root)
    sys.dont_write_bytecode = True
    os.makedirs("tmp", exist_ok=True)
    tempfile.tempdir = os.path.join(root, "tmp")
    if sys.platform == "win32":  # asyncio 在 Windows 上自己连，不触发审计事件
        asyncio.IocpProactor.connect = asyncio.IocpProactor.sendto = _net
    _root = root
    sys.addaudithook(_hook)
