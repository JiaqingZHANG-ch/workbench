"""把健身记录、没懂的问题实时抄进 Obsidian 知识库（用户 11-24 定：数据库是正本，这里只是给人和 AI 看的副本）。
写笔记失败不影响数据库那一笔：每个函数都不抛，出错返回原因（成功返回 None）。"""
import re
from datetime import date
from pathlib import Path

from workbench.gym.rules import load_exercises, load_split
from workbench.schedule_edit import _write_atomic


def root(cfg) -> Path:
    """只认 config 里明写的 vault_dir：不往上找 .obsidian，测试的临时文件夹就在知识库里面，往上找会写进真库。"""
    d = getattr(cfg, "vault_dir", None)
    if not d or not (Path(d) / ".obsidian").is_dir():
        raise ValueError("没配 vault_dir，或那里不是 Obsidian 知识库")
    return Path(d)


def _append(p: Path, head: str, block: str) -> None:
    """文件不存在先写属性区和开头，再在末尾追加一段。用追加模式写：用户同时在 Obsidian 里改也不会被覆盖。"""
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(head, encoding="utf-8")
    with open(p, "a", encoding="utf-8") as f:
        f.write(block)


_SET = r"\d[\d.e+]*kg×\d+(?:（疼）)?"  # 和 gym() 里写的一样


def _day_name(kind: str) -> str:
    try:
        return load_split()["days"][int(kind.removeprefix("d")) - 1]["name"]
    except (ValueError, IndexError, KeyError):
        return kind


def _own_lines(title: str, lines: list[str]) -> int:
    """标题下面有几行是 gym()、weight() 写的；遇到第一行不像的就停，后面算手写的。从 11-24 起格式没变过，改格式时旧的也要留在这里。"""
    if title.endswith("称体重"):
        return int(bool(lines and re.fullmatch(r"- \d+\.\d kg", lines[0])))
    zh = "|".join(re.escape(e.zh) for e in load_exercises().values())  # 不认得的动作写的是 id，都带下划线
    row = re.compile(rf"- (?:({zh}|[a-z0-9]+(?:_[a-z0-9]+)+)：{_SET}(?:, {_SET})*|计划：(?:{zh}) → 实际：(?:{zh})|跳过：(?:{zh}))")
    seen = set()
    for n, ln in enumerate(lines):
        m = row.fullmatch(ln)
        if not m or m[1] in seen:  # 一节里一个动作只写一行，再来一行就是手写的
            return n
        if m[1]:
            seen.add(m[1])
    return len(lines)


def _replace_section(p: Path, title: str, block: str) -> bool:
    """把这一天这一计划已有的节（标题行 + 紧跟着的程序写的行）换成 block，只留一节；block 空 = 删掉这一节。手写的行不动，
    删的时候下面还有手写的就留着标题，不然那几行会挂到前一天那节下面。
    没有这一节返回 False（由调用方追加）。读完到写之前文件被改过就抛 OSError，不盖掉用户的改动。"""
    if not p.exists():
        return False
    text = p.read_text(encoding="utf-8")
    lines = text.split("\n")
    heads = [k for k, ln in enumerate(lines) if ln.strip() in (title, title + "（减量）")]
    if not heads:
        return False
    drop = set()
    for k in heads:
        j = k + 1 + _own_lines(title, lines[k + 1:])
        end = next((i for i in range(j, len(lines)) if lines[i].startswith("#")), len(lines))
        if not block and any(ln.strip() for ln in lines[j:end]):
            drop.update(range(k + 1, j))
            continue
        drop.update(range(k if block or not k or lines[k - 1].strip() else k - 1, j))  # 删掉时连前面空行一起，不越积越多
    first = heads[0]
    out = [ln for k, ln in enumerate(lines[:first]) if k not in drop] + (block.strip("\n").split("\n") if block else []) + \
          [ln for k, ln in enumerate(lines[first:], first) if k not in drop]
    if p.read_text(encoding="utf-8") != text:
        raise OSError("健身记录笔记刚被改过，这次没抄进去")
    _write_atomic(p, "\n".join(out), False)
    return True


def _gym_note(cfg, day: date) -> tuple[Path, str]:
    """当月健身记录笔记的路径和新建时的开头。没配 vault_dir 抛 ValueError。"""
    month = f"{day:%Y-%m}"
    p = root(cfg) / "01-每日" / "健身记录" / f"{month}｜健身记录.md"
    head = (f"---\ntags:\n  - 健身记录\nmonth: {month}\n---\n# {month}｜健身记录\n\n"
            "工作台每记一次训练自动抄到这里，只用来看；数据库是正本，要改在工作台里改。计划见 [[健身计划]]。\n")
    return p, head


def gym(cfg, day: date, kind: str, sets: list[tuple[str, float, int, bool]], deload: bool = False,
        whole: bool = False, notes: list[str] | None = None) -> str | None:
    """sets 是这一次新记的组 [(动作 id, 公斤, 次数, 疼不疼)]，同一动作按顺序排。默认每次记一节、前面的节不动（对话框一组组加）；
    whole=True 时 sets 是整节课（网页保存）：同一天同一计划已有的节换成这一节，改了重量再存不会多出一节。"""
    try:
        p, head = _gym_note(cfg, day)
        ex, lines = load_exercises(), {}
        for eid, w, reps, pain in sets:
            lines.setdefault(eid, []).append(f"{w:g}kg×{reps}{'（疼）' if pain else ''}")
        body = "\n".join([f"- {ex[e].zh if e in ex else e}：{', '.join(s)}" for e, s in lines.items()] + [f"- {n}" for n in notes or []])
        title = f"## {day.isoformat()} · {_day_name(kind)}"
        if whole and not sets:  # 整节撤空了
            _replace_section(p, title, "")
            return None
        block = f"\n{title}{'（减量）' if deload else ''}\n{body}\n"
        if not (whole and _replace_section(p, title, block)):
            _append(p, head, block)
    except (OSError, ValueError) as e:
        return str(e)
    return None


def weight(cfg, day: date, kg: float) -> str | None:
    """手动称的体重抄进当月健身记录；同一天重称换掉那一节。"""
    try:
        p, head = _gym_note(cfg, day)
        title = f"## {day.isoformat()} · 称体重"
        block = f"\n{title}\n- {kg:.1f} kg\n"
        if not _replace_section(p, title, block):
            _append(p, head, block)
    except (OSError, ValueError) as e:
        return str(e)
    return None


def _questions(cfg, course: str) -> Path:
    root(cfg)  # 没配 vault_dir 就不写，和健身记录一样
    d = Path(cfg.courses_dir) / course
    if not course or "/" in course or "\\" in course or ".." in course or not d.is_dir():
        raise ValueError(f"没有这门课的文件夹：{course}")
    return d / f"{course}｜没懂的问题.md"


def question(cfg, qid: int, course: str, title: str, note: str | None, day: date) -> str | None:
    """一个问题一行勾选项，末尾 %%q:id%% 在阅读视图里看不见，弄懂了按它打勾。"""
    try:
        p = _questions(cfg, course)
        head = (f"---\ntags:\n  - 没懂的问题\ncourse: {course}\n---\n# {course}｜没懂的问题\n\n"
                "工作台记下的还没弄懂的问题，弄懂了自动打勾。数据库是正本，要改在工作台里改。\n\n")
        line = f"- [ ] {' '.join(title.split())}（{day.isoformat()}）" + (f"｜卡在：{' '.join(note.split())}" if note else "")
        _append(p, head, f"{line} %%q:{qid}%%\n")
    except (OSError, ValueError) as e:
        return str(e)
    return None


def resolve(cfg, qid: int, course: str) -> str | None:
    try:
        p = _questions(cfg, course)
        text = p.read_text(encoding="utf-8")
        tag = f" %%q:{qid}%%"
        out = "".join(l.replace("- [ ] ", "- [x] ", 1) if l.rstrip("\r\n").endswith(tag) else l
                      for l in text.splitlines(keepends=True))
        if out != text:
            if p.read_text(encoding="utf-8") != text:  # 读完到现在用户在 Obsidian 里改过：不盖掉他的改动
                return "笔记刚被改过，这次没打勾"
            _write_atomic(p, out, False)
    except (OSError, ValueError) as e:
        return str(e)
    return None
