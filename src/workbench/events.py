"""数据一变就告诉打开着的页面：每 2 秒看一次相关文件的修改时间和大小，变了就按 kind 推给订阅者。"""
import asyncio
import hashlib
import logging
import signal
from pathlib import Path

from workbench import route, version

log = logging.getLogger("uvicorn.error")

_subs: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}


def _sig(paths) -> tuple:
    out = []
    for p in sorted(paths):
        try:
            st = Path(p).stat()
        except OSError:  # 不存在也算一种状态：之后出现了就是变化
            continue
        out.append((str(p), st.st_mtime_ns, st.st_size))
    return tuple(out)


WEB = Path(__file__).resolve().parents[2] / "web"


def web_version(web: Path = WEB) -> str:
    """网页代码的指纹：哪个文件一改就变。手机上加到主屏的工作台一直开着不会自己刷新，靠它知道该重载了。"""
    files = [p for p in Path(web).rglob("*") if p.is_file() and "_mock" not in p.relative_to(web).parts]
    return hashlib.sha1(repr(_sig(files)).encode(), usedforsecurity=False).hexdigest()[:12]  # nosemgrep -- 只是改动指纹，不防人


def snapshot(cfg) -> dict[str, tuple]:
    return {
        "schedule": _sig([cfg.schedule_json]),
        "review": _sig(Path(cfg.courses_dir).glob("*/复习进度.md")),
        "gym": _sig([cfg.db_path]),
        "map": _sig([cfg.map_progress_json, route.path(cfg)]),  # 学习路线.md 改了也要刷新
        "log": _sig([Path(cfg.db_path).with_name("log.db")]),  # MCP 从另一个进程写进来时也能推到页面
        "web": (web_version(), version.disk(), version.code()),  # 网页代码改了：开着的页面找空当重载；提交或后端代码变了：版本提醒跟着变
    }


def changed(old: dict, new: dict) -> set[str]:
    return {k for k in new if old.get(k) != new[k]}


def subscribe() -> asyncio.Queue:
    q = asyncio.Queue()
    _subs[q] = asyncio.get_running_loop()
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subs.pop(q, None)


def publish(kind: str | None) -> None:
    # 写接口跑在线程池里，Queue 不是线程安全的，交回它自己的事件循环去放；None = 服务要停了
    for q, loop in list(_subs.items()):
        try:
            loop.call_soon_threadsafe(q.put_nowait, kind)
        except RuntimeError:  # 循环已经关了
            unsubscribe(q)


async def watch(get_cfg, every: float = 2.0, timeout: float = 10.0) -> None:
    old, job, warned = None, None, False
    while True:
        # 移动硬盘一时卡住时 stat 会一直不返回：最多等 timeout 秒，卡着的那次留着下一轮接着等，不另开线程
        if job is None:
            job = asyncio.ensure_future(asyncio.to_thread(lambda: snapshot(get_cfg())))
        try:
            new = await asyncio.wait_for(asyncio.shield(job), timeout)
        except TimeoutError:
            if not warned:
                log.warning("看文件变化卡住了（超过 %s 秒），先等它", timeout)
                warned = True
            await asyncio.sleep(every)
            continue
        except Exception:  # 配置或目录一时读不了：下一轮再看，别让后台任务死掉
            new = old
        job, warned = None, False
        if old is not None and new is not None:
            for k in changed(old, new):
                publish(k)
        old = new
        await asyncio.sleep(every)


def release_on_exit() -> None:
    """Ctrl+C 时 uvicorn 会等所有响应结束才退出，事件流不会自己结束：先让它们收尾，再交给 uvicorn 原来的处理。"""
    for s in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGBREAK", None)):
        if s is None:
            continue
        prev = signal.getsignal(s)
        if not callable(prev):
            continue

        def handler(sig, frame, prev=prev):
            publish(None)
            prev(sig, frame)
        try:
            signal.signal(s, handler)
        except ValueError:  # 不在主线程（测试里）：不用管
            return
