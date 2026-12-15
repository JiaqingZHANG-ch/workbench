"""每天把整个知识库备份一份到本机 C 盘（和 U 盘是两块物理盘）。由 Windows 计划任务触发，不依赖工作台活着。

两层，都是一个 zip：
  文字/<日期>.zip  只含 .md .json .canvas .base .html，每天一份，留最近 14 份 + 最近 8 个周日的
  全量/<日期>.zip  文字层再加 PDF、图片等所有没被排除的文件，隔 7 天一份，留最近 4 份
手动跑：python -m workbench.vault_backup [配置文件]    不给就读当前目录的 data/config.json 里的 vault_dir。

日志只写数量和大小，不写文件名。知识库路径不存在（U 盘没插）就记一条日志、正常退出。
"""
import fnmatch
import logging
import os
import re
import sys
import time
import zipfile
from datetime import date
from pathlib import Path

from workbench.config import load_config

log = logging.getLogger(__name__)
DEST = Path.home() / "备份" / "知识库"
TEXT_EXT = {".md", ".json", ".canvas", ".base", ".html"}
MEDIA_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv", ".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg"}
SKIP_DIRS = {".trash", ".claude", "node_modules", "__pycache__", ".venv"}
MAX_BYTES = 100 * 1024 * 1024
KEEP_DAILY, KEEP_SUNDAYS, KEEP_FULL, FULL_EVERY_DAYS = 14, 8, 4, 7
_NAME = re.compile(r"\d{4}-\d\d-\d\d")


def _skip_dir(rel: Path) -> bool:
    return rel.name in SKIP_DIRS or rel.parts == (".obsidian", "cache")


def scan(vault: Path) -> tuple[list[tuple[Path, str]], int, int, int]:
    """返回 (要备的文件 [(路径, 库内相对路径)], 超大跳过个数, 超大合计字节, 读不了的个数)。"""
    files, big_n, big_bytes, bad = [], 0, 0, 0
    for root, dirs, names in os.walk(vault):
        rel_root = Path(root).relative_to(vault)
        dirs[:] = sorted(d for d in dirs if not _skip_dir(rel_root / d))
        for n in sorted(names):
            rel = rel_root / n
            if Path(n).suffix.lower() in MEDIA_EXT:
                continue
            if rel_root == Path(".obsidian") and fnmatch.fnmatch(n, "workspace*.json"):
                continue
            try:
                size = (Path(root) / n).stat().st_size
            except OSError:
                bad += 1
                continue
            if size > MAX_BYTES:
                big_n, big_bytes = big_n + 1, big_bytes + size
                continue
            files.append((Path(root) / n, rel.as_posix()))
    return files, big_n, big_bytes, bad


def _write_zip(target: Path, items: list[tuple[Path, str]]) -> int:
    """先写 .tmp 再改名，半路出错不留半个备份；返回读不了的个数。"""
    tmp = target.with_name(target.name + ".tmp")
    tmp.unlink(missing_ok=True)
    bad = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, rel in items:
            try:
                zf.write(path, rel)
            except OSError:  # 被 Obsidian 占着等：这一个跳过，别拖垮整份
                bad += 1
    tmp.replace(target)
    return bad


def _backups(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.zip") if _NAME.fullmatch(p.stem))


def prune(folder: Path, recent: int, sundays: int = 0) -> None:
    """留最近 recent 份（按份数不按日历：电脑关机几天回来不会把旧备份清空）和最近 sundays 个周日的。"""
    zips = _backups(folder)
    keep = set(zips[-recent:])
    if sundays:
        keep |= set([p for p in zips if date.fromisoformat(p.stem).weekday() == 6][-sundays:])
    for p in zips:
        if p not in keep:
            p.unlink()


def _mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def run(vault: Path | None, dest: Path = DEST, today: date | None = None) -> list[Path]:
    """备好的 zip 列表；知识库不在（U 盘没插）或今天都备过了返回 []。"""
    today = today or date.today()
    if not vault or not Path(vault).is_dir():
        log.info("跳过：知识库路径不可用（U 盘没插？）")
        return []
    text_zip, full_zip = dest / "文字" / f"{today}.zip", dest / "全量" / f"{today}.zip"
    fulls = _backups(dest / "全量") if (dest / "全量").is_dir() else []
    need_full = not fulls or (today - date.fromisoformat(fulls[-1].stem)).days >= FULL_EVERY_DAYS
    jobs = [(text_zip, True)] if not text_zip.exists() else []
    if need_full and not full_zip.exists():
        jobs.append((full_zip, False))
    if not jobs:
        log.info("跳过：今天的备份已经有了")
        return []

    t0 = time.perf_counter()
    files, big_n, big_bytes, bad = scan(Path(vault))
    made = []
    for target, text_only in jobs:
        items = [f for f in files if not text_only or Path(f[1]).suffix.lower() in TEXT_EXT]
        target.parent.mkdir(parents=True, exist_ok=True)
        bad += _write_zip(target, items)
        made.append(target)
        log.info("%s层：%d 个文件，原始 %s，压缩后 %s",
                 "文字" if text_only else "全量", len(items), _mb(sum(p.stat().st_size for p, _ in items if p.exists())),
                 _mb(target.stat().st_size))
    prune(dest / "文字", KEEP_DAILY, KEEP_SUNDAYS)
    if (dest / "全量").is_dir():
        prune(dest / "全量", KEEP_FULL)
    if big_n:
        log.info("超过 100 MB 没备：%d 个，合计 %s", big_n, _mb(big_bytes))
    if bad:
        log.warning("有 %d 个文件读不了（可能被占用），没进备份", bad)
    log.info("备份完成，用时 %.1f 秒", time.perf_counter() - t0)
    return made


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    DEST.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(), logging.FileHandler(DEST / "备份日志.log", encoding="utf-8")]
    fmt = logging.Formatter("%(asctime)s %(message)s")
    for h in handlers:
        h.setFormatter(fmt)
        log.addHandler(h)
    log.setLevel(logging.INFO)
    try:
        run(load_config(Path(args[0])).vault_dir if args else load_config().vault_dir)
        return 0
    except Exception:  # 留一条日志再以非 0 退出，计划任务的「上次结果」才看得出来
        log.exception("备份出错")
        return 1
    finally:
        for h in handlers:
            log.removeHandler(h)
            h.close()


if __name__ == "__main__":
    sys.exit(main())
