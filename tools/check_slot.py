"""检查排队：全机同时只跑 1 份整套、2 份快速，多的等；领到名额就降成低优先级，免得抢正在用的窗口。只在 Windows 上排，别的系统直接跑。
别的仓库也可能用它排队：改路径、参数或退出码 75 之前，先告诉用它的人。

tools/check.py 和 tools/check_quick.py 的命令行自己会领。别的命令包着跑：
  python tools/check_slot.py full|quick [--wait 秒] -- <命令>
退出码：那条命令的原样传回；75 等到上限也没轮到，没查，不算过也不算没过；64 参数不对；127 命令起不来。

名额是系统文件锁，由领到的进程自己拿着，子进程继承不到：进程没了（包括被强杀）系统马上放掉，它起的浏览器还活着也不占。
shortcut: 不按先来后到，空出来时谁先看到归谁；真有人一直抢不到，再加排号。
"""
import argparse
import os
import subprocess
import sys
import time

SLOTS = {"full": 1, "quick": 2}
WAIT = {"full": 3600, "quick": 600}  # 秒
# 开跑前至少要有的 (空闲物理内存, 还能提交多少)，单位 G，两种共用。2026-12-22 实测一份的峰值（每 2 秒采一次整棵进程树）：
# 整套 1.3 / 2.2，快速 1.5 / 2.7；至少再留 2.5 / 2.3 给正在用的窗口。提交只剩 4.4G 的那天下午电脑已经卡了。
# 空闲物理内存的 4G 是 2026-12-22 主控定的（原来 3G），为了给主人正在用的窗口多留一点
MEMORY = (4, 5)
EXIT_NO_TURN = 75
EXIT_USAGE = 64  # argparse 默认的 2 和 check.py 的「必查项被跳过」撞了
MARK = "WORKBENCH_CHECK_SLOT"  # 领到的进程给子进程带上：测试里又起一份检查时不再领，不然自己等自己
DIR = "WORKBENCH_CHECK_DIR"  # 测试用：换一个名额目录
POLL = 1
SAY_EVERY = 60
INFO_LEN = 512
LOCK_AT = 1 << 20  # 锁远处的一个字节：Windows 的锁连读也拦，「谁在跑」写在开头才读得到


class Parser(argparse.ArgumentParser):
    def __init__(self, **kw):
        super().__init__(allow_abbrev=False, **kw)

    def error(self, message):
        self.exit(EXIT_USAGE, f"{self.format_usage()}参数不对：{message}\n")


def seconds(text: str) -> int:
    n = int(text)
    if n < 0:
        raise ValueError(text)
    return n


def memory_gb() -> tuple[float, float]:
    """(空闲物理内存, 还能提交多少)，单位 G。提交用满时，程序申请不到内存会直接崩。"""
    import ctypes
    from ctypes import wintypes

    class Status(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
            (n, ctypes.c_ulonglong) for n in ("phys", "free_phys", "commit", "free_commit", "virt", "free_virt", "ext")]

    s = Status(length=ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
        raise ctypes.WinError()
    return s.free_phys / 2**30, s.free_commit / 2**30


def _grab(kind: str, workspace: str) -> tuple[int | None, str]:
    """领到就返回锁着的文件描述符（一直开着，进程退出才放）；没领到返回前面是谁。"""
    import msvcrt

    home = os.environ.get(DIR) or os.path.join(os.environ["LOCALAPPDATA"], "workbench-check")
    os.makedirs(home, exist_ok=True)
    ahead = []
    for i in range(SLOTS[kind]):
        fd = os.open(os.path.join(home, f"{kind}-{i}.lock"), os.O_RDWR | os.O_CREAT | os.O_BINARY)  # os.open 开的默认不给子进程继承
        os.lseek(fd, LOCK_AT, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except PermissionError:  # 被别的进程锁着
            os.lseek(fd, 0, os.SEEK_SET)
            ahead.append(os.read(fd, INFO_LEN).decode("utf-8", "replace").strip() or "刚开始的一份")
            os.close(fd)
            continue
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f"{workspace}（PID {os.getpid()}，{time.strftime('%H:%M:%S')} 开始）".encode().ljust(INFO_LEN))
        return fd, ""
    return None, "、".join(ahead)


def claim(kind: str, workspace: str, wait: float) -> int:
    """内存够、又有名额才返回；等满 wait 秒还不行就以 75 退出。
    shortcut: 内存只在开跑前看一次，几份同一刻开跑会都以为够：一份整套加两份快速，提交峰值合计约 7.6G，
    超过阈值，余量兜不住；真碰上再改成给刚开跑的预留。"""
    need_phys, need_commit = MEMORY
    start, said = time.monotonic(), None
    while True:
        phys, commit = memory_gb()
        if phys < need_phys or commit < need_commit:
            why = f"内存不够，空闲 {phys:.1f}G（要 {need_phys}G）、还能提交 {commit:.1f}G（要 {need_commit}G）"
        else:
            fd, ahead = _grab(kind, workspace)
            if fd is not None:
                return fd
            why = f"前面是 {ahead}"
        waited = time.monotonic() - start
        if said is None or waited - said >= SAY_EVERY or waited >= wait:
            print(f"排队：{why}，已等 {int(waited)} 秒", flush=True)
            said = waited
        if waited >= wait:
            # 收工钩子认这句原文，不要改字
            print(f"没轮到，这次没查（退出码 {EXIT_NO_TURN}）：等了 {int(waited)} 秒。不算通过，也不算没过", flush=True)
            sys.exit(EXIT_NO_TURN)
        time.sleep(min(POLL, wait - waited))


def lower_priority() -> None:
    """之后起的子进程跟着低（Windows 只有「低于正常」和「空闲」两档会传给子进程）。已经是空闲档的不往上抬。"""
    import ctypes

    k, me = ctypes.windll.kernel32, ctypes.c_void_p(-1)  # -1 就是当前进程
    if k.GetPriorityClass(me) != subprocess.IDLE_PRIORITY_CLASS and not k.SetPriorityClass(me, subprocess.BELOW_NORMAL_PRIORITY_CLASS):
        print(f"没能降低优先级：{ctypes.WinError()}", flush=True)


def enter(kind: str, root: str, wait: int) -> None:
    """只放在命令行入口、开跑之前：领名额、降优先级、给子进程带标记。没轮到就退出，不会返回。
    排队自己出错（目录没权限、读不到内存）不拦检查：说一声，这次不排队，照跑。被别人锁着不算出错。"""
    if os.name != "nt" or os.environ.get(MARK):
        return
    try:
        claim(kind, os.path.basename(os.path.abspath(root)), wait)
    except Exception as e:
        print(f"排队出错，这次不排队，直接跑：{type(e).__name__}: {e}", flush=True)
    os.environ[MARK] = "1"
    lower_priority()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    mine, cmd = sys.argv[1:], []
    if "--" in mine:
        i = mine.index("--")
        mine, cmd = mine[:i], mine[i + 1:]
    p = Parser(usage="check_slot.py full|quick [--wait 秒] -- <命令>")
    p.add_argument("kind", choices=SLOTS)
    p.add_argument("--wait", type=seconds)
    args = p.parse_args(mine)
    if not cmd:
        p.error("-- 后面要有命令")
    enter(args.kind, os.getcwd(), WAIT[args.kind] if args.wait is None else args.wait)
    try:
        rc = subprocess.run(cmd).returncode
    except OSError as e:
        print(f"起不来 {cmd[0]}：{e}", flush=True)
        return 127
    return rc - (1 << 32) if rc >= 1 << 31 else rc  # 崩溃的退出码超过 2^31，sys.exit 只认有符号的，直接给会变成 -1


if __name__ == "__main__":
    sys.exit(main())
