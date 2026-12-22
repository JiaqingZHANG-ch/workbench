"""正在跑的提交和硬盘上的提交；合并只换了硬盘上的文件，进程要重启才用上新代码。

「还没重启」不比提交号，比内容：进程启动时读进去的只有 src/ 和依赖清单，这些变了重启才有用；
只改了网页、文档、测试、工具不算。每 2 秒看一次，所以直接读 .git 里的文件，不起 git（测试模式也不许起别的程序）。
"""
import hashlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def disk(root: Path | None = None) -> str | None:
    """硬盘上现在的提交号；不是 git 目录、读不出来、内容不像提交号都是 None。"""
    git = (root or ROOT) / ".git"
    sha = ""
    try:
        if git.is_file():  # worktree：.git 是一行「gitdir: 路径」
            git = git.parent / git.read_text(encoding="utf-8").strip().removeprefix("gitdir: ")
        sha = (git / "HEAD").read_text(encoding="utf-8").strip()
        if sha.startswith("ref: "):
            ref, common = sha[5:], git
            if (git / "commondir").is_file():
                common = git / (git / "commondir").read_text(encoding="utf-8").strip()
            if (common / ref).is_file():
                sha = (common / ref).read_text(encoding="utf-8").strip()
            else:
                lines = (common / "packed-refs").read_text(encoding="utf-8").splitlines()
                sha = next((line.split()[0] for line in lines if line.endswith(" " + ref)), "")
    except (OSError, ValueError):  # ValueError：U 盘出过错，里面不是 UTF-8
        return None
    return sha if re.fullmatch(r"[0-9a-f]{40,64}", sha) else None


_seen: dict[str, tuple] = {}  # 路径 → (修改时间, 大小, 内容哈希)：没动过的文件不重读


def _walk(d):
    for e in os.scandir(d):
        if e.is_dir():
            if e.name != "__pycache__":
                yield from _walk(e.path)
        elif not e.name.endswith(".pyc"):
            yield e.path, e.stat()  # Windows 上列目录时就带回来了，不用每个文件再问一次


def code(root: Path | None = None) -> str | None:
    """src/ 和依赖清单的内容指纹；读不出来是 None。看内容不看修改时间：退回原样就不用重启了。"""
    root = root or ROOT
    out = []
    try:
        files = [*_walk(root / "src"), *((str(p), p.stat()) for p in (root / "uv.lock", root / "pyproject.toml") if p.exists())]
        for path, st in sorted(files, key=lambda f: f[0]):
            old = _seen.get(path)
            if not old or old[:2] != (st.st_mtime_ns, st.st_size):
                text = Path(path).read_bytes().replace(b"\r\n", b"\n")  # git 会自己换换行符，不算改动
                old = _seen[path] = (st.st_mtime_ns, st.st_size, hashlib.sha256(text).digest())
            out.append((path, old[2]))
    except OSError:
        return None
    return hashlib.sha256(repr(out).encode()).hexdigest()


RUNNING, RUNNING_CODE = disk(), code()  # 启动时记一次


def info(known: bool = True) -> dict:
    """known=False：硬盘卡住了没问出来，只说正在跑的，不算没重启。"""
    now, files = (disk(), code()) if known else (None, None)
    return {"running": (RUNNING or "")[:7] or None, "disk": (now or "")[:7] or None,
            "stale": bool(RUNNING_CODE and files and RUNNING_CODE != files)}
