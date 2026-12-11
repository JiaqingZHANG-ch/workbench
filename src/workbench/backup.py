"""每天把 data/ 里的数据库和数据文件复制一份到 C 盘：U 盘没有回收站，坏了或拔盘时正在写就全丢。

工作台开着时每小时看一次，今天还没备过就备一份，只留最近 14 天。.env（密钥）和日志不备。
手动跑：python -m workbench.backup
"""
import asyncio
import logging
import re
import shutil
import sqlite3
from datetime import date
from pathlib import Path

from workbench.config import load_config

log = logging.getLogger(__name__)
DEST = Path.home() / "备份" / "workbench"
KEEP = 14


def run(data_dir: Path, dest: Path = DEST, today: date | None = None) -> Path | None:
    """备好返回新文件夹；今天已经备过返回 None。"""
    target = dest / (today or date.today()).isoformat()
    if target.exists():
        return None
    tmp = dest / (target.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for p in sorted(data_dir.iterdir()):
        if p.suffix == ".db":
            # 用 SQLite 自己的备份接口：工作台正在写也能拿到一致的一份，直接复制文件可能拷到写了一半的
            src, out = sqlite3.connect(p), sqlite3.connect(tmp / p.name)
            try:
                src.backup(out)
            finally:
                src.close()
                out.close()
        elif p.suffix in (".json", ".jsonl", ".txt", ".ics"):
            shutil.copy2(p, tmp / p.name)
        elif p.is_dir() and p.name == "chat":
            shutil.copytree(p, tmp / p.name)
    tmp.rename(target)
    old = sorted(d for d in dest.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name))
    for d in old[:-KEEP]:
        shutil.rmtree(d)
    return target


async def loop(load_config) -> None:
    while True:
        try:
            if made := await asyncio.to_thread(run, load_config().db_path.parent):
                log.info("备份好了：%s", made)
        except Exception:  # 备份出错不能拖垮工作台，留一行日志
            log.exception("每日备份出错")
        await asyncio.sleep(3600)


if __name__ == "__main__":
    print(run(load_config().db_path.parent) or "今天已经备过")
