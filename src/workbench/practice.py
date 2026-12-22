"""动手练习场（用户 11-26：训练地图里的实操太难，要一个单独的、给一个文件告诉我改哪里的练习）。
练习场是一个文件夹，每个练习一个子文件夹：任务.md（第一行标题，「课:」「难度:」两行，再是编号步骤）、
要改的 .py、test_check.py（检查改对没有），.原样/ 里放没改过的文件，用来恢复。"""
import json
import os
import re
import shutil
import subprocess  # nosec B404 -- 只用来跑练习自己的 pytest，参数是列表
import sys
import time
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from workbench import testmode

ORIG = ".原样"
PRACTICE_DEFAULT = Path(__file__).resolve().parents[3] / "练习场"


def root(cfg) -> Path:
    """练习场文件夹：config 里没写就是工作台仓库旁边的 练习场/（每次现读，测试换得了）。"""
    return cfg.practice_dir or PRACTICE_DEFAULT


def record(cfg, name: str = "practice.json") -> dict:
    """practice.json {练习: 做对日期}、practice-peek.json {练习: 看答案日期}。还没有文件当空的；
    读不了、读坏了就抛：api 拿它加一条再整份写回，当空的会把所有做对记录盖掉（12-01 审计）。"""
    try:
        d = json.loads(Path(cfg.db_path).with_name(name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(d, dict):
        raise ValueError(f"{name} 不是一个对象")
    return d


def exps(cfg) -> list:
    """练习场全部实验（带做对/看答案记录），api 和 MCP 共用。"""
    try:
        done, peek = record(cfg), record(cfg, "practice-peek.json")
    except (OSError, ValueError):  # 只读展示：读坏了先当没做过，写的时候 record 会拦住
        done, peek = {}, {}
    return list_all(root(cfg), done, peek)


def _dir(root: Path, pid: str) -> Path:
    d = Path(root) / pid
    if pid.startswith(".") or "/" in pid or "\\" in pid or not (d / "任务.md").is_file():
        raise KeyError(pid)
    return d


def _task(d: Path) -> dict:
    lines = (d / "任务.md").read_text(encoding="utf-8", errors="replace").splitlines()
    meta = dict(m.groups() for m in (re.match(r"^(课|难度)[:：]\s*(\S+)", l) for l in lines) if m)
    # 按「## 」小标题切段：讲给我听（旧练习）；提示 / 半截代码 / 答案（编码课，卡住了一层层点开）
    sec, cur = {"": []}, ""
    for l in lines[1:]:
        if l.startswith("## "):
            cur = l[3:].strip()
            sec.setdefault(cur, [])
        else:
            sec[cur].append(l)
    # 编号后只吃一个空格：半截代码和答案要保住 Python 的缩进
    code = lambda k: [m.group(1).rstrip() for m in (re.match(r"^\d+\. (.*)", l) for l in sec.get(k, [])) if m]
    num = lambda k: [s.strip() for s in code(k) if s.strip()]
    return {"title": lines[0].lstrip("# ").strip() if lines else d.name,
            "lesson": meta.get("课"), "level": int(meta["难度"]) if meta.get("难度", "").isdigit() else 1,
            "steps": num(""), "explain": num("讲给我听"),
            "hints": num("提示"), "half": code("半截代码"), "answer": code("答案")}


REDO_DAYS = 3  # 看过答案满 3 天要重写（用户 11-27）


def redo_due(peeked, today: date) -> bool:
    try:
        return peeked is not None and today >= date.fromisoformat(peeked) + timedelta(days=REDO_DAYS)
    except (TypeError, ValueError):
        return False


def _editable(d: Path) -> list[str]:
    """要改的文件：.py、.md、.txt（.txt 用记事本开，最省事），除了检查用的 test_*.py 和任务说明。"""
    return sorted(p.name for p in d.iterdir() if p.is_file() and p.suffix in (".py", ".md", ".txt")
                  and not p.name.startswith("test_") and p.name != "任务.md")


@lru_cache(maxsize=8)
def _scan_dir(root_str: str, dir_mtime_ns: int, bucket: int) -> tuple[dict, ...]:
    """缓存练习场静态目录扫描（500+ 文件夹在 U 盘上每次全扫要 130ms）；目录变动或每 15 秒自动刷新。"""
    root = Path(root_str)
    num = lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name)]
    out = []
    for d in sorted((p for p in root.iterdir() if p.is_dir() and (p / "任务.md").is_file()), key=num):
        out.append({"id": d.name, **_task(d), "files": _editable(d)})
    return tuple(out)


def list_all(root: Path, done: dict, peek: dict | None = None, today: date | None = None) -> list[dict]:
    """peek：{练习: 看答案的日期}；redo = 看过答案满 3 天，该重写了。"""
    root, peek, today = Path(root), peek or {}, today or date.today()
    if not root.is_dir():
        return []
    try:
        mtime = root.stat().st_mtime_ns
    except OSError:
        mtime = 0
    items = _scan_dir(str(root), mtime, int(time.monotonic() // 15))
    return [{**it, "done": done.get(it["id"]), "peeked": (p := peek.get(it["id"])), "redo": redo_due(p, today)} for it in items]


def check(root: Path, pid: str) -> dict:
    """跑这个练习自己的 test_check.py；ok = 全绿，out = 输出最后几行（报错时最后一行就是原因）。"""
    d = _dir(root, pid)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", "--color=no", "test_check.py"],  # nosec B603
                           cwd=d, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    except subprocess.TimeoutExpired:
        return {"ok": False, "why": "跑了 30 秒还没结束：可能写出了死循环", "out": ""}
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    why = [l[1:].strip() for l in lines if l.startswith("E ")]  # pytest 把真正的报错写在 E 开头的行里
    return {"ok": r.returncode == 0, "why": why[0] if why else "", "out": "\n".join(lines[-15:])}


def reset(root: Path, pid: str) -> None:
    d = _dir(root, pid)
    for f in (d / ORIG).iterdir():
        shutil.copy2(f, d / f.name)


def path_of(root: Path, pid: str, name: str) -> Path:
    """练习里要改的那个文件；只认 list_all 列出来的名字。"""
    d = _dir(root, pid)
    if name not in _editable(d):
        raise KeyError(name)
    return d / name


def _find_vscode() -> str | None:
    """优先找本机 VS Code 可执行文件：直接调 Code.exe 不弹黑框，且不受失效的 Windows .py 文件关联影响。"""
    if os.name == "nt":
        candidates = [
            Path.home() / "AppData" / "Local" / "Programs" / "Microsoft VS Code" / "Code.exe",
        ]
        for env_key in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env_key)
            if base:
                candidates.append(Path(base) / "Programs" / "Microsoft VS Code" / "Code.exe")
                candidates.append(Path(base) / "Microsoft VS Code" / "Code.exe")
        for p in candidates:
            if p.is_file():
                return str(p)
    return shutil.which("code")


def _desktop_name() -> str | None:
    """Windows 下查询当前线程所在桌面名；普通用户桌面是 'Default'，后台隔离桌面不是。"""
    if os.name != "nt":
        return None
    try:
        import ctypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        h = u32.GetThreadDesktop(k32.GetCurrentThreadId())
        buf = ctypes.create_unicode_buffer(128)
        need = ctypes.c_ulong()
        if u32.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(need)):
            return buf.value
    except Exception:
        return None
    return None


def vscode_url(path: Path) -> str:
    """构造标准 vscode://file/ 协议链接，供前端浏览器在用户真实桌面拉起 VS Code。"""
    from urllib.parse import quote
    return "vscode://file/" + quote(path.resolve().as_posix(), safe="/:")


def open_file(path: Path) -> dict:
    """打开练习文件：.py 在普通桌面直接拉起 VS Code，在隔离/非交互桌面交由浏览器走 vscode:// 协议避免后台幽灵进程锁死窗口。"""
    if testmode.on():  # 拦在这里：vscode:// 链接是网页点开的，进程这头的拦截管不到
        raise testmode.Blocked(testmode.NO_RUN)
    if path.suffix.lower() == ".py":
        url = vscode_url(path)
        vscode = _find_vscode()
        desk = _desktop_name()
        if vscode and (desk is None or desk.lower() == "default"):
            subprocess.Popen([vscode, "-r", str(path)])  # nosec B603 -- path 已由 path_of 校验在练习目录内
            return {"via": "vscode", "vscode_url": url}
        if vscode:
            return {"via": "url", "vscode_url": url}
    if not hasattr(os, "startfile"):
        raise NotImplementedError("只有在 Windows 电脑上能直接打开")
    os.startfile(path)  # nosec B606 -- path 只能是练习里列出的文件
    return {"via": "default"}
