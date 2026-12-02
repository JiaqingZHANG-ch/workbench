"""在工作台里看知识库笔记（用户 11-30：复习不跳 Obsidian）。只读：按笔记名找 .md、按嵌图路径找图片。

先找课程文件夹，再找整个知识库；个人档案和归档不给看（工作台手机上也开，别把私人笔记露出去）。
"""
import glob
from pathlib import Path

HIDDEN = {"07-个人档案", "_归档", ".obsidian", ".trash"}
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}


def _roots(cfg) -> list[Path]:
    return [Path(r).resolve() for r in (cfg.courses_dir, cfg.vault_dir) if r]


def _ok(p: Path, roots: list[Path]) -> bool:
    p = p.resolve()
    return any(p.is_relative_to(r) for r in roots) and not HIDDEN & set(p.parts) and p.is_file()


def _find(roots: list[Path], rel: str) -> Path | None:
    rel = rel.strip().replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return None
    for r in roots:  # 写了路径（02-课程/…/p014.webp）：先按路径找
        if _ok(r / rel, roots):
            return (r / rel).resolve()
    name = rel.rsplit("/", 1)[-1]
    for r in roots:  # 只写了名字：在库里按名字找，和 Obsidian 一样取第一个
        for p in sorted(r.glob("**/" + glob.escape(name))):
            if _ok(p, roots):
                return p.resolve()
    return None


def find_note(cfg, name: str) -> Path | None:
    name = name.strip().removesuffix(".md").rstrip("/\\")
    if not name:
        return None
    roots = _roots(cfg)
    found = _find(roots, name + ".md")
    if found or ".." in name.replace("\\", "/").split("/"):
        return found
    for r in roots:  # 日程里写的是文件夹：里面只有一篇笔记就打开它，几篇就不猜（12-02）
        d = r / name
        if d.is_dir():
            mds = [p for p in sorted(d.glob("*.md")) if _ok(p, roots)]
            return mds[0].resolve() if len(mds) == 1 else None
    return None


def find_file(cfg, rel: str) -> Path | None:
    if Path(rel.strip()).suffix.lower() not in IMAGES:
        return None
    return _find(_roots(cfg), rel)


def read_note(cfg, name: str) -> dict | None:
    p = find_note(cfg, name)
    if not p:
        return None
    courses = Path(cfg.courses_dir).resolve()
    course = p.relative_to(courses).parts[0] if p.is_relative_to(courses) and len(p.relative_to(courses).parts) > 1 else None
    return {"name": p.stem, "course": course, "text": p.read_text(encoding="utf-8-sig")}
