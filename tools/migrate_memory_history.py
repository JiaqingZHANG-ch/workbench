"""一次性迁移：把 USER / MEMORY / 我的规则 末尾「## 改过的」那一节原样追加进同目录 _历史归档.md，再从原文件删掉。
用法（在工作台目录）：
  uv run python tools/migrate_memory_history.py            # 只看：打印每个文件迁移前后的字节数，不写
  uv run python tools/migrate_memory_history.py --apply    # 真迁移（拿和工作台同一把记忆锁）
  uv run python tools/migrate_memory_history.py --dir <记忆文件夹>   # 不读 data/config.json，只看
SOUL.md 只有主人能改，不碰。可重复运行：已经没有「## 改过的」的文件跳过；归档里这个文件的某一节已经连续包含同样几行
（上次写到一半）就不再追加。原文件在这期间被改过就跳过它、撤回这次追加。只打印字节数，不打印内容。"""
import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from workbench import memory  # noqa: E402
from workbench.schedule_edit import _write_atomic  # noqa: E402

NAMES = [memory.FILES[k] for k in ("USER", "MEMORY", "规则")]


def _archived(d: Path, name: str, body: list[str]) -> bool:
    """归档里「## name（…」开头的某一节，是否已经整行连续包含 body。"""
    secs, cur = [], None
    for ln in memory._read_text(d / memory.ARCHIVE).splitlines():
        if ln.startswith("## "):
            cur = [] if ln[3:].startswith(f"{name}（") else None
            if cur is not None:
                secs.append(cur)
        elif cur is not None:
            cur.append(ln)
    n = len(body)
    return any(s[i:i + n] == body for s in secs for i in range(len(s) - n + 1))


def migrate(d: Path, apply: bool = False, today: date | None = None) -> list[tuple[str, int, int | None]]:
    """返回 [(文件名, 迁移前字节, 迁移后字节)]，迁移后为 None 表示文件刚被改过、跳过了；apply 为假时什么都不写。"""
    today, out = today or date.today(), []
    for name in NAMES:
        p = d / name
        if not p.exists():
            continue
        raw = p.read_bytes()
        text, bom = raw.decode("utf-8-sig"), raw.startswith(b"\xef\xbb\xbf")
        m = memory._HIST_RE.search(text)
        if not m:
            out.append((name, len(raw), len(raw)))
            continue
        nl = "\r\n" if b"\r\n" in raw else "\n"
        live = text[:m.start()].rstrip() + nl
        body = text[m.end():].splitlines()
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        after = len(memory._encode(live, bom))
        if not apply:
            out.append((name, len(raw), after))
            continue
        added, prev = False, None
        if body and not _archived(d, name, body):  # 上次归档写成、原文件没写成：不再追加一遍
            prev, added = memory._archive_add(d, name, body, today), True
        done = False
        try:
            if memory._fresh(p) == raw:  # 不等：主人正在 Obsidian 里改，这次不动它
                _write_atomic(p, live, bom)
                done = True
        finally:
            if added and not done:  # 跳过或写失败：撤回这次归档追加（原子写）
                memory._restore(d / memory.ARCHIVE, prev)
        out.append((name, len(raw), after if done else None))
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python tools/migrate_memory_history.py")
    ap.add_argument("--apply", action="store_true", help="真的写（默认只打印字节数）")
    ap.add_argument("--dir", type=Path, help="记忆文件夹；不给就读 data/config.json 的 memory_dir")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.apply and a.dir:
        sys.exit("--apply 要用 data/config.json：得和工作台拿同一把锁")
    if a.dir:
        rows = migrate(a.dir)
    else:
        from workbench.config import load_config
        cfg = load_config(ROOT / "data" / "config.json")
        if not cfg.memory_dir:
            sys.exit("data/config.json 没配 memory_dir（记忆文件夹）")
        arch = Path(cfg.memory_dir) / memory.ARCHIVE
        was = arch.stat().st_size if arch.exists() else 0
        rows = memory._locked(lambda c: migrate(Path(c.memory_dir), a.apply))(cfg)
        if isinstance(rows, dict):
            sys.exit(rows["error"])
        if a.apply:
            print(f"{memory.ARCHIVE}: {was} → {arch.stat().st_size if arch.exists() else 0} 字节")
    for name, before, after in rows:
        print(f"{name}: 跳过，刚被改过，再跑一次" if after is None else f"{name}: {before} → {after} 字节")
    print("已迁移" if a.apply else "只看，没写（加 --apply 才真迁移）")


if __name__ == "__main__":
    main()
