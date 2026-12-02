"""内容翻译记忆（用户 11-26：整个工作台默认法语，按钮切中文 / English）。
界面文字的译文写死在 web/i18n.js；日程、新闻、课名、健身动作这些内容是每天变的中文，译文放这里：
页面上碰到没译过的中文就记进待译清单（i18n-todo.json），Claude 翻好用 MCP 写回（i18n-content.json），页面下次就显示法语。"""
import json
import os
import re
import tempfile
from pathlib import Path

CJK = re.compile(r"[一-鿿]")
MAX_LEN = 300   # 一段内容最多这么长；更长的多半是整段说明，不收
CAP = 2000      # 待译清单最多这么多条，满了丢最旧的


def _path(cfg, name: str) -> Path:
    return Path(cfg.db_path).with_name(name)


def _read(p: Path, empty, strict: bool = False):
    """文件不在 = empty。读不出来：strict 就抛（要写回的时候，免得只剩新几条把整份盖掉），否则当 empty。"""
    if not p.exists():
        return empty
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        if strict:
            raise
        return empty


def _write(p: Path, obj) -> None:
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=0)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load(cfg) -> dict[str, list[str]]:
    """{中文: [法语, 英语]}。"""
    d = _read(_path(cfg, "i18n-content.json"), {})
    return d if isinstance(d, dict) else {}


def note_missing(cfg, texts: list) -> int:
    """页面报上来的没译过的中文；去重、去掉已有译文的。返回新进清单的条数。"""
    have, p = load(cfg), _path(cfg, "i18n-todo.json")
    todo = _read(p, [], strict=True)  # 要写回：读坏了就抛，不拿空的盖掉（12-01 审计）
    todo = todo if isinstance(todo, list) else []
    seen, n = set(todo), 0
    for t in texts:
        if not isinstance(t, str):
            continue
        t = t.strip()
        if not t or len(t) > MAX_LEN or not CJK.search(t) or t in have or t in seen:
            continue
        todo.append(t)
        seen.add(t)
        n += 1
    if n:
        _write(p, todo[-CAP:])
    return n


def todo(cfg, limit: int = 200) -> list[str]:
    have = load(cfg)
    items = _read(_path(cfg, "i18n-todo.json"), [])
    return [t for t in (items if isinstance(items, list) else []) if t not in have][:limit]


def add(cfg, items: list) -> int:
    """items = [{zh, fr, en}]；没有法语的不收。写进记忆，顺手从待译清单里拿掉。返回收了几条。"""
    mem, n = _read(_path(cfg, "i18n-content.json"), {}, strict=True), 0
    if not isinstance(mem, dict):
        raise ValueError("i18n-content.json 不是 {中文: [法语, 英语]} 的样子")
    for x in items:
        if not isinstance(x, dict):
            continue
        zh, fr, en = (str(x.get(k) or "").strip() for k in ("zh", "fr", "en"))
        if zh and fr:
            mem[zh] = [fr, en or fr]
            n += 1
    if n:
        _write(_path(cfg, "i18n-content.json"), mem)
        left = [t for t in _read(_path(cfg, "i18n-todo.json"), [], strict=True) if t not in mem]
        _write(_path(cfg, "i18n-todo.json"), left)
    return n
