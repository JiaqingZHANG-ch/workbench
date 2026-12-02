import json
import os
import re
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path

DICTS = ("done", "picks", "open", "watch", "tasked")
LISTS = ("wrong", "dates")  # 真实数据里这两个是字符串数组
PER_DAY = ("picks", "open")
FLAGS = ("done", "watch", "tasked")
_lock = threading.Lock()  # shortcut: 只管单进程内的并发，多进程同时写时再换文件锁


def _ts(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.astimezone()
    except ValueError:
        return None


def valid_saved_at(s) -> bool:
    return isinstance(s, str) and _ts(s) is not None


def _newer(a, b) -> bool:
    """a 的 savedAt 是否比 b 新；解析不了就退回字符串比较。"""
    ta, tb = _ts(a), _ts(b)
    return ta > tb if ta and tb else str(a) > str(b)


def merge(old, new):
    if not old:
        return new
    a, b = old["progress"], new["progress"]
    new_wins = not _newer(old.get("savedAt", ""), new.get("savedAt", ""))
    top, other = (b, a) if new_wins else (a, b)
    out = {"start": min((s for s in (a.get("start"), b.get("start")) if s), default=None)}
    for k in DICTS:
        if k in PER_DAY:
            out[k] = {}
            for d in {**other.get(k, {}), **top.get(k, {})}:
                win, lose = top, other
                if bool(a.get("done", {}).get(d)) != bool(b.get("done", {}).get(d)):  # 只有一边过了这关：那边的答案为准，不管谁存得晚
                    win, lose = (a, b) if a.get("done", {}).get(d) else (b, a)
                out[k][d] = win.get(k, {})[d] if d in win.get(k, {}) else lose[k][d]
        elif k in FLAGS:  # 过了的关不会因为合并变回没过
            ka, kb = a.get(k, {}), b.get(k, {})
            out[k] = {d: bool(ka.get(d)) or bool(kb.get(d)) for d in {**ka, **kb}}
    for k in LISTS:
        out[k] = list(dict.fromkeys(a.get(k, []) + b.get(k, [])))
    win = new if new_wins else old
    return {"savedAt": win["savedAt"], "progress": out, "summary": win.get("summary")}


EPOCH = "1970-01-01T00:00:00+00:00"


def _normalise(d):
    """把旧形状、裸 progress、缺字段的文件整理成标准形状，尽量不丢内容。"""
    if "progress" not in d:
        d = {"progress": d}
    pr = d["progress"] if isinstance(d["progress"], dict) else {}
    out = {k: (pr[k] if isinstance(pr.get(k), dict) else {}) for k in DICTS}
    for k in LISTS:
        v = pr.get(k)
        out[k] = [x for x in (list(v) if isinstance(v, dict) else v if isinstance(v, list) else []) if isinstance(x, str)]
    if isinstance(pr.get("start"), str):
        out["start"] = pr["start"]
    sa = d.get("savedAt")
    return {"savedAt": sa if valid_saved_at(sa) else EPOCH, "progress": out, "summary": d.get("summary")}


def _load(p):
    """(内容或 None, 文件是否存在但读不出来)；只有 JSON 解析不了或顶层不是对象才算坏。"""
    if not p.is_file():
        return None, False
    # 读不到（OSError，比如被同步软件暂时占着）直接抛出去，不当坏文件覆盖
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError:
        return None, True
    return (_normalise(d), False) if isinstance(d, dict) else (None, True)


def read(path):
    return _load(Path(path))[0]


def write(path, incoming):
    p = Path(path)
    with _lock:
        old, bad = _load(p)
        if bad:  # 坏文件单独留一份，不让下一次正常备份盖掉
            shutil.copyfile(p, p.with_name(f"{p.name}.corrupt-{datetime.now():%Y%m%d%H%M%S%f}.bak"))
        out = merge(old, _normalise(incoming))
        p.parent.mkdir(parents=True, exist_ok=True)
        if old:
            shutil.copyfile(p, p.with_name(p.name + ".bak"))
        fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    return out
