"""AI 记忆：知识库 07-个人档案/AI记忆/ 下的 SOUL / USER / MEMORY / 我的规则 四个 Markdown 文件。
所有写入都走 remember：一行一条「- 文字（日期，来源）」，替换时旧条目追加进同目录 _历史归档.md（不再写回文件末尾「## 改过的」，
老文件残留的那一节照旧当历史、不算进开场读的部分）；
原子写、写前比对字节（用户可能正在 Obsidian 里改同一个文件）、记进 _状态.json 的改动列表、能撤销一步。
SOUL 只有用户能改。"""
import argparse
import functools
import json
import os
import threading
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

from workbench.config import load_config
from workbench.schedule_edit import _norm, _write_atomic

FILES = {"SOUL": "SOUL.md", "USER": "USER.md", "MEMORY": "MEMORY.md", "规则": "我的规则.md"}
CAPS = {"SOUL.md": 2000, "USER.md": 4000, "MEMORY.md": 8000, "我的规则.md": 6000}
HISTORY = "## 改过的"
ARCHIVE = "_历史归档.md"  # 「## <文件名>（<日期> 归档）」分节，只往后追加
DEFAULT_SECTION = "记下的"
STATE = "_状态.json"
_TAIL = re.compile(r"（(\d{4}-\d{2}-\d{2})，([^）]*)）\s*$")
_WRITERS = {"对话", "整理", "初始整理", "Claude Code", "用户定", "工作台"}  # remember 和整理会写的来源
_HIST_RE = re.compile(r"(?m)^## 改过的[ \t]*\r?$")


def _dir(cfg) -> Path | None:
    d = getattr(cfg, "memory_dir", None)
    return Path(d) if d else None


def _live(text: str) -> str:
    """「## 改过的」以上的部分：开场读的、算字数上限的都是这一段。"""
    m = _HIST_RE.search(text)
    return text[:m.start()] if m else text


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig") if p.exists() else ""


def context(cfg) -> str:
    d = _dir(cfg)
    if not d:
        return ""
    parts = []
    for name in FILES.values():
        body = _live(_read_text(d / name)).strip()
        if body:
            parts.append(f"# {name}\n{body}")
    # 讲课口径 12-11 从 SOUL 挪进了 Claude 的 teaching 技能；对话框也要按它讲题，只带「讲法」一节
    vault = getattr(cfg, "vault_dir", None)
    teach = _section(_read_text(Path(vault) / ".claude/skills/teaching/SKILL.md"), "讲法") if vault else ""
    if teach:
        parts.append(f"# 讲课口径\n{teach}")
    return "\n\n".join(parts)


_DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")
_WEEK_FILE = re.compile(r"^(\d{4})-W(\d{2})\.md$")
RECENT_CAP = 3000  # 每一份最多带多少字


def _section(text: str, title: str) -> str:
    m = re.search(rf"(?m)^## {re.escape(title)}[ \t]*\r?\n(.*?)(?=^## |\Z)", text, re.S)
    return m.group(1).strip() if m else ""


def recent(cfg, today: date | None = None) -> str:
    """对话助手开场读的「最近几天」：今天之前最近一天每日文件的属性区和「昨天回顾」，加上两周内的每周回顾。
    长期规矩在四个文件里；这里只是最近的状态，给改计划做参考。"""
    d, today = _dir(cfg), today or date.today()
    if not d:
        return ""
    parts = []
    days = sorted(p for p in (d / "每日").glob("*.md") if _DAY_FILE.match(p.name) and p.stem < today.isoformat())
    if days:
        text = _read_text(days[-1])
        fm = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
        body = "\n".join(x for x in (fm.group(1).strip() if fm else "", _section(text, "昨天回顾")) if x)
        if body:
            parts.append(f"# 每日 {days[-1].stem}\n{body[:RECENT_CAP]}")
    weeks = []
    for p in (d / "每周").glob("*.md"):
        m = _WEEK_FILE.match(p.name)
        if m and 0 <= (today - date.fromisocalendar(int(m[1]), int(m[2]), 1)).days <= 14:  # 再旧的周回顾不算「最近」
            weeks.append(p)
    if weeks:
        w = max(weeks)
        parts.append(f"# 每周 {w.stem}\n{_live(_read_text(w)).strip()[:RECENT_CAP]}")
    return "\n\n".join(parts)


def size(cfg) -> dict:
    d, out = _dir(cfg), {}
    for name in FILES.values():
        if d and (d / name).exists():
            out[name] = len(_live(_read_text(d / name)))
    out["total"] = sum(out.values())
    return out


def _state(cfg) -> dict:
    p = _dir(cfg) / STATE
    data = json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}  # 手建的文件可能带 BOM
    return {"changes": data.get("changes", []), "rejected": data.get("rejected", []),
            "next_id": data.get("next_id", 1), **{k: v for k, v in data.items() if k not in ("changes", "rejected", "next_id")}}


def _save_state(cfg, data: dict) -> None:
    d = _dir(cfg)
    d.mkdir(parents=True, exist_ok=True)
    ch = data.get("changes", [])  # 只增不减会越来越大：没看过的全留，看过的留最近 200 条
    data["changes"] = sorted([c for c in ch if not c.get("seen")] + [c for c in ch if c.get("seen")][-200:],
                             key=lambda c: c["id"])
    _write_atomic(d / STATE, json.dumps(data, ensure_ascii=False, indent=1), False)


def _undo_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("memory_undo.json")


def _fresh(p: Path) -> bytes:
    return p.read_bytes() if p.exists() else b""


def _entry(line: str):
    """「- 文字（日期，来源）」→（文字，日期，来源）；不是条目返回 None。"""
    if not line.startswith("- "):
        return None
    body = line[2:]
    m = _TAIL.search(body)
    return (body[:m.start()].strip(), m.group(1), m.group(2)) if m else (body.strip(), "", "")


def _section_of(lines: list[str], i: int) -> str | None:
    for k in range(i, -1, -1):
        if lines[k].startswith("## "):
            return lines[k][3:].strip()
    return None


def _insert(lines: list[str], hist: int | None, section: str, line: str) -> None:
    """把 line 加到 section 这一节末尾；没有这一节就在「改过的」前面（或文件末尾）新建。"""
    stop = hist if hist is not None else len(lines)
    head = next((k for k in range(stop) if lines[k].strip() == f"## {section}"), None)
    if head is None:
        block = [f"## {section}", line, ""] if hist is not None else [f"## {section}", line]
        if stop > 0 and lines[stop - 1].strip():
            block.insert(0, "")
        lines[stop:stop] = block
        return
    end = next((k for k in range(head + 1, stop) if lines[k].startswith("## ")), stop)
    last = max([k for k in range(head, end) if lines[k].strip()], default=head)
    lines.insert(last + 1, line)


def _archive_add(d: Path, name: str, new: list[str], today: date) -> bytes | None:
    """把 new 追加进归档里「## name（today 归档）」这一节（最后一节不是它就新开一节）。返回追加前的字节，文件原来不存在返回 None。"""
    p = d / ARCHIVE
    raw = p.read_bytes() if p.exists() else None
    lines = raw.decode("utf-8-sig").splitlines() if raw else ["# AI 记忆历史归档"]
    while lines and not lines[-1].strip():
        lines.pop()
    head = f"## {name}（{today.isoformat()} 归档）"
    if next((ln for ln in reversed(lines) if ln.startswith("## ")), None) != head:
        lines += ["", head]
    nl = "\r\n" if raw and b"\r\n" in raw else "\n"
    _write_atomic(p, nl.join(lines + new) + nl, bool(raw) and raw.startswith(b"\xef\xbb\xbf"))
    return raw


def _restore(p: Path, raw: bytes | None) -> None:
    """把 p 放回 raw（None：原来没有这个文件）。原子写：写到一半断电也不会把原文件截成 0。"""
    if raw is None:
        p.unlink(missing_ok=True)
    else:
        _write_atomic(p, raw.decode("utf-8-sig"), raw.startswith(b"\xef\xbb\xbf"))


def _archive_drop(d: Path, name: str, hit) -> bool:
    """删掉归档里 name 那几节中最后一行 hit(行) 为真的行；找不到返回 False。"""
    p = d / ARCHIVE
    raw = p.read_bytes() if p.exists() else b""
    lines, sec, at = raw.decode("utf-8-sig").splitlines(), "", None
    for k, ln in enumerate(lines):
        if ln.startswith("## "):
            sec = ln[3:]
        elif sec.startswith(f"{name}（") and hit(ln):
            at = k
    if at is None:
        return False
    del lines[at]
    h = max(k for k in range(at) if lines[k].startswith("## "))
    end = next((k for k in range(h + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
    if not any(ln.strip() for ln in lines[h + 1:end]):  # 这一节删空了：标题也去掉
        del lines[h:end]
        if h > 0 and not lines[h - 1].strip() and (h == len(lines) or not lines[h].strip()):
            del lines[h - 1]
    nl = "\r\n" if b"\r\n" in raw else "\n"
    _write_atomic(p, nl.join(lines) + nl, raw.startswith(b"\xef\xbb\xbf"))
    return True


def _encode(text: str, bom: bool) -> bytes:
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")


_LOCK = threading.RLock()  # 对话框接口跑在线程池里，同一进程里的读改写排队
_HELD = threading.local()
LOCK_WAIT, LOCK_STALE = 2.0, 30.0  # 别的进程拿着锁最多等 2 秒；锁文件 30 秒没动算进程崩了留下的


def _lock_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("memory.lock")


def _locked(fn):
    """进程内用 RLock，跨进程（网页、MCP、memory-dream）用 O_EXCL 建锁文件：两边不会同时读到同一个 next_id。"""
    @functools.wraps(fn)
    def run(cfg, *a, **kw):
        with _LOCK:
            if getattr(_HELD, "on", False):  # 已经拿着锁（加锁函数里又调了一个）：不再抢，免得自己等自己
                return fn(cfg, *a, **kw)
            p = _lock_path(cfg)
            p.parent.mkdir(parents=True, exist_ok=True)
            end = time.monotonic() + LOCK_WAIT
            while True:
                try:
                    os.close(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                    break
                except FileExistsError:
                    try:
                        if time.time() - p.stat().st_mtime > LOCK_STALE:
                            p.unlink(missing_ok=True)
                            continue
                    except FileNotFoundError:
                        continue
                    if time.monotonic() > end:
                        return {"error": "记忆正被另一个地方写，等一下再说一次"}
                    time.sleep(0.05)
            _HELD.on = True
            try:
                return fn(cfg, *a, **kw)
            finally:
                _HELD.on = False
                p.unlink(missing_ok=True)
    return run


@_locked
def remember(cfg, file: str, text: str, section: str | None = None, replaces: str | None = None,
             source: str = "对话", today: date | None = None) -> dict:
    d = _dir(cfg)
    if not d:
        return {"error": "还没设置记忆文件夹"}
    if file == "SOUL":
        return {"error": "SOUL 只能你自己改"}
    if file not in FILES:
        return {"error": "file 只能是 USER、MEMORY、规则"}
    text = (text or "").strip()
    if "\n" in text or "\r" in text:  # 先于下面的剥后缀：不然「第一行\n（今天，x）」会被剥成合法的一行
        return {"error": "一条只能写一行"}
    text = text.removeprefix("- ").strip()
    # 整行原样传进来时去掉旧的「（日期，来源）」，不然会写出两个：来源是写入者，或日期就是今天（调用方自己编的来源）；用户原话里别的日期括号不动
    while (m := _TAIL.search(text)) and (m.group(2) in _WRITERS or m.group(1) == (today or date.today()).isoformat()):
        text = text[:m.start()].strip()
    if not text:
        return {"error": "text 不能是空的"}
    if section and ("\n" in section or "\r" in section):
        return {"error": "section 只能写一行"}  # 不然能借节名塞进别的标题和条目，卡片上还看不见
    if file == "规则" and not (section or "").strip():
        return {"error": "规则要写明放在哪一节（section）"}
    if (section or "").strip() == HISTORY[3:]:  # 建出第二个「## 改过的」，这一条和它后面的都会被当成历史读不到
        return {"error": "「改过的」这一节是留给历史的，换个节名"}
    st = _state(cfg)
    if source == "整理" and _norm(text) in {_norm(r) for r in st["rejected"]}:
        return {"error": "你否过这条"}
    today = today or date.today()
    name = FILES[file]
    p = d / name
    raw = p.read_bytes() if p.exists() else b""  # 写之前再用 _fresh 读一遍比对
    bom, nl = raw.startswith(b"\xef\xbb\xbf"), "\r\n" if b"\r\n" in raw else "\n"
    before = raw.decode("utf-8-sig") if raw else None
    lines = before.splitlines() if before is not None else [f"# {file}", ""]
    hist = next((k for k, ln in enumerate(lines) if ln.strip() == HISTORY), None)
    stop = hist if hist is not None else len(lines)
    line = f"- {text}（{today.isoformat()}，{source}）"
    old = old_line = old_section = None
    at = None
    if not replaces and any((e := _entry(lines[k])) and _norm(e[0]) == _norm(text) for k in range(stop)):
        return {"file": name, "new": text, "dup": True}  # 已经有这一条：不再写一行，不然以后 replaces 会报「有两条」
    if replaces:
        key = _entry("- " + replaces.strip().removeprefix("- "))[0]  # 照抄整行（带「- 」和日期来源）也认
        hits = [k for k in range(stop) if (e := _entry(lines[k])) and _norm(e[0]) == _norm(key)]
        if not hits:
            return {"error": "找不到要替换的那条"}
        if len(hits) > 1:
            return {"error": f"有两条都是「{key}」，先在 Obsidian 里删掉一条"}
        at = hits[0]
        old_line, old_section = lines[at], _section_of(lines, at)
        old, odate, osrc = _entry(old_line)
        del lines[at]
        if hist is not None:
            hist -= 1
    section = (section or "").strip() or (old_section if replaces and old_section else None) or DEFAULT_SECTION
    if replaces and section == old_section:
        lines.insert(at, line)  # 原地替换，顺序不乱
        if hist is not None:
            hist += 1
    else:
        _insert(lines, hist, section, line)
    archived = f"- ~~{old}~~ → {today.isoformat()} 改成「{text}」（原 {odate or '?'}，{osrc or '?'}）" if replaces else None
    after = nl.join(lines) + nl
    if _fresh(p) != raw:
        return {"error": "记忆文件刚被改过，请再说一次"}
    # 顺序：撤销文件 → 归档 → 记忆文件 → 状态；哪一步失败都把前面的改回去，不留「文件变了、卡片和撤销都没有」
    u = _undo_path(cfg)
    prev_undo = u.read_bytes() if u.exists() else None
    wrote = False
    arch_prev = arch_wrote = None
    try:
        d.mkdir(parents=True, exist_ok=True)
        u.parent.mkdir(parents=True, exist_ok=True)
        st = _state(cfg)  # 重读：MCP 是另一个进程，可能刚记了一条
        cid = st["next_id"]
        _write_atomic(u, json.dumps({"path": str(p), "before": before, "after": after, "bom": bom, "change_id": cid,
                                     "archived": archived}, ensure_ascii=False), False)
        if archived:
            arch_prev, arch_wrote = _archive_add(d, name, [archived], today), True
        _write_atomic(p, after, bom)
        wrote = True
        st["changes"].append({"id": cid, "at": datetime.now().isoformat(timespec="seconds"), "file": name,
                              "section": section, "new": text, "old": old, "old_line": old_line,
                              "old_section": old_section, "archived": archived, "source": source,
                              "seen": False, "rejected": False})
        st["next_id"] = cid + 1
        if source != "整理":  # 亲口说的，解除以前的否决
            st["rejected"] = [r for r in st["rejected"] if _norm(r) != _norm(text)]
        _save_state(cfg, st)
    except OSError as e:
        for todo, path, back in ((wrote, p, raw or None), (arch_wrote, d / ARCHIVE, arch_prev), (True, u, prev_undo)):
            try:  # 每一步各自兜住：一步回滚失败也接着回滚后面的
                if todo:
                    _restore(path, back)
            except OSError:
                pass
        return {"error": f"记忆没写成：{e}"}
    return {"file": name, "section": section, "new": text, "old": old, "id": cid,
            "over_cap": len(_live(after)) > CAPS[name]}


@_locked
def undo_remember(cfg) -> dict:
    if not _dir(cfg):
        return {"error": "还没设置记忆文件夹"}
    u = _undo_path(cfg)
    if not u.exists():
        return {"error": "没有可以撤销的记忆改动"}
    last = json.loads(u.read_text(encoding="utf-8"))
    p = Path(last["path"])
    if _fresh(p) != _encode(last["after"], last["bom"]):
        return {"error": "记忆文件又被改过，没法撤销了"}
    if last["before"] is None:
        p.unlink()
    else:
        _write_atomic(p, last["before"], last["bom"])
    if last.get("archived"):
        _archive_drop(p.parent, p.name, lambda ln: ln == last["archived"])
    st = _state(cfg)
    gone = next((c for c in st["changes"] if c["id"] == last["change_id"]), {})
    st["changes"] = [c for c in st["changes"] if c["id"] != last["change_id"]]
    _save_state(cfg, st)
    u.unlink()
    # 撤销只有一份、是全局的：说清撤的是哪条、谁记的，免得撤掉的是另一个会话刚记的
    return {"file": p.name, "undone": gone.get("new"), "source": gone.get("source")}


def save_turn(cfg, user: str, reply: str, actions: list[dict], now: datetime) -> None:
    """对话框每一轮原样存进 data/chat/YYYY-MM-DD.jsonl，给每天整理记忆用。写不进去就算了，不影响回复。"""
    try:
        d = Path(cfg.db_path).parent / "chat"
        d.mkdir(parents=True, exist_ok=True)
        row = {"at": now.isoformat(timespec="seconds"), "user": user, "reply": reply,
               "actions": [a["tool"] for a in actions]}
        with open(d / f"{now:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def unseen(cfg) -> list[dict]:
    """「我记住了」卡片：还没看过、也没被否掉的改动。"""
    if not _dir(cfg):
        return []
    return [{k: c[k] for k in ("id", "file", "section", "new", "old")}
            for c in _state(cfg)["changes"] if not c["seen"] and not c["rejected"]]


@_locked
def answer(cfg, cid: int, ok: bool) -> dict:
    """ok：标为看过。不 ok：删掉那条；它替换过旧条目就把旧条目放回原来那一节，并删掉历史里那一行
    （先找老文件「## 改过的」节里的，找到就不再动归档；没有才删 _历史归档.md 里这个文件那几节中的最后一条）；
    这句话记进 rejected，以后整理时不再升级。新条目已被手改、手删就不动文件（放回旧条目会和手改的打架），只标为否。
    找不到 id 抛 KeyError。"""
    if not _dir(cfg):
        return {"error": "还没设置记忆文件夹"}
    c = next((x for x in _state(cfg)["changes"] if x["id"] == cid), None)
    if c is None:
        raise KeyError(cid)
    if c["rejected"] or (ok and c["seen"]):
        return {"ok": True}
    if not ok:
        p = _dir(cfg) / c["file"]
        raw = p.read_bytes() if p.exists() else b""
        lines = raw.decode("utf-8-sig").splitlines() if raw else []
        hist = next((k for k, ln in enumerate(lines) if ln.strip() == HISTORY), None)
        stop = hist if hist is not None else len(lines)
        at = next((k for k in range(stop) if (e := _entry(lines[k])) and _norm(e[0]) == _norm(c["new"])), None)
        if c.get("archived"):
            was = lambda ln: ln == c["archived"]  # noqa: E731
        else:  # 迁移前的旧记录没存历史行：按 remember 生成的格式对开头和结尾（日期以外都对得上）
            _, od, osrc = _entry(c.get("old_line") or "- ")
            head, tail = f"- ~~{c['old']}~~ → ", f"改成「{c['new']}」（原 {od or '?'}，{osrc or '?'}）"
            was = lambda ln: ln.startswith(head) and ln.endswith(tail)  # noqa: E731
        dropped = False
        if at is not None:
            nl = "\r\n" if b"\r\n" in raw else "\n"
            del lines[at]
            if c.get("old_line"):
                k = next((k for k in range(len(lines) - 1, stop - 1, -1) if was(lines[k])), None) if hist is not None else None
                if k is not None:  # 迁移前写在文件「改过的」节里的：只删最后一条
                    del lines[k]
                    dropped = True
                if c["section"] == c.get("old_section"):
                    lines.insert(at, c["old_line"])  # 放回新条目原来的位置（当初就是原地替换的）
                else:
                    hist = next((k for k, ln in enumerate(lines) if ln.strip() == HISTORY), None)
                    _insert(lines, hist, c.get("old_section") or DEFAULT_SECTION, c["old_line"])
            if _fresh(p) != raw:
                return {"error": "记忆文件刚被改过，请再点一次"}
            _write_atomic(p, nl.join(lines) + nl, raw.startswith(b"\xef\xbb\xbf"))
            if c.get("old_line") and not dropped:
                _archive_drop(p.parent, c["file"], was)
    st = _state(cfg)  # 重读再改：别的进程可能刚记了一条
    c = next(x for x in st["changes"] if x["id"] == cid)
    if not ok:
        if _norm(c["new"]) not in {_norm(r) for r in st["rejected"]}:
            st["rejected"].append(c["new"])
        c["rejected"] = True
    c["seen"] = True
    _save_state(cfg, st)
    return {"ok": True}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m workbench.memory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("remember", help="写一条记忆（每天整理记忆的定时任务用）")
    r.add_argument("--file", required=True, choices=["USER", "MEMORY", "规则"])
    r.add_argument("--text", required=True)
    r.add_argument("--section")
    r.add_argument("--replaces")
    r.add_argument("--source", default="整理")
    a = ap.parse_args(argv)
    out = remember(load_config(), a.file, a.text, section=a.section, replaces=a.replaces, source=a.source)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    import os
    os.chdir(Path(__file__).resolve().parents[2])  # data/config.json 按仓库根目录找
    main()
