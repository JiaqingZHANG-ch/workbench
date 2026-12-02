import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

FILENAME = "复习进度.md"
ITEM_RE = re.compile(r"^(\s*[-*]\s+\[)([ xX])(\]\s*)(.*?)\s*$")
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")


class Conflict(Exception):
    pass


@dataclass
class Item:
    line_no: int
    done: bool
    text: str
    link: str | None


@dataclass
class Course:
    name: str
    path: Path
    exam: date | None
    exam_note: str
    items: list[Item]
    # 项目用：属性区「状态」「下一步」「学习线」；正文里清单以外的 [[链接]] 是相关笔记
    status: str = ""
    next_step: str = ""
    line: str = ""
    notes: list[str] = field(default_factory=list)


def _split(raw: bytes) -> tuple[bool, list[str]]:
    # split on "\n" only, so each line keeps its own "\r" and a join restores the file exactly
    bom = raw.startswith(b"\xef\xbb\xbf")
    return bom, raw.decode("utf-8-sig").split("\n")


def _front_matter(lines: list[str]) -> dict[str, str]:
    meta: dict[str, str] = {}
    if not lines or lines[0].strip() != "---":
        return meta
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        key, sep, val = ln.partition(":")
        if sep:
            meta[key.strip()] = val.split("#", 1)[0].strip()
    return meta


def _parse(path: Path) -> Course:
    _, lines = _split(path.read_bytes())
    meta = _front_matter(lines)
    try:
        exam = date.fromisoformat(meta.get("考试", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta.get("考试", "")) else None
    except ValueError:
        exam = None
    items, notes = [], []
    head = lines[0].strip() == "---" if lines else False
    body = next((n for n, ln in enumerate(lines[1:], 2) if ln.strip() == "---"), 0) if head else 0  # 属性区最后一行
    for n, ln in enumerate(lines, 1):
        m = ITEM_RE.match(ln)
        if not m and n > body:
            notes += [x.strip() for x in LINK_RE.findall(ln)]
        if m:
            links = [x.strip() for x in LINK_RE.findall(m.group(4))]
            link = next((x for x in links if "从零复习" in x), links[0] if links else None)  # 一行挂了旧笔记和从零复习时，打开从零复习（11-30）
            items.append(Item(n, m.group(2) != " ", m.group(4), link))
    return Course(path.parent.name, path, exam, meta.get("考试说明", ""), items,
                  meta.get("状态", ""), meta.get("下一步", ""), meta.get("学习线", ""), notes)


def load_courses(courses_dir: Path) -> list[Course]:
    cs = []
    for p in Path(courses_dir).glob(f"*/{FILENAME}"):
        try:
            cs.append(_parse(p))
        except (OSError, UnicodeDecodeError):  # 一份被占着或存成了别的编码：跳过这一门，别让整页 500
            continue
    return sorted(cs, key=lambda c: (c.exam is None, c.exam or date.max, c.name))


WEIGHTS = "课程权重.md"


def load_weights(courses_dir: Path) -> list[dict]:
    """课程权重.md 里的表：| 课程 | 代码 | 权重 | 资料在哪 |。用户会手改，认不出的行跳过，不报错；文件没有就返回 []。"""
    try:
        text = (Path(courses_dir) / WEIGHTS).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"\d+(\.\d+)?", cells[2]):
            continue
        out.append({"name": cells[0], "code": cells[1], "weight": float(cells[2]),
                    "where": cells[3] if len(cells) > 3 else "", "project": "项目" in cells[0]})
    return out


def toggle(courses_dir: Path, path: Path, line_no: int, expected_text: str, done: bool) -> None:
    path = Path(path).resolve()
    if path.name != FILENAME or not path.is_relative_to(Path(courses_dir).resolve()):
        raise ValueError("path outside courses dir")
    bom, lines = _split(path.read_bytes())
    m = ITEM_RE.match(lines[line_no - 1]) if 1 <= line_no <= len(lines) else None
    if not m or m.group(4) != expected_text:
        raise Conflict("文件刚被改过，请刷新")
    ln = lines[line_no - 1]
    i = len(m.group(1))
    lines[line_no - 1] = ln[:i] + ("x" if done else " ") + ln[i + 1:]
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")  # 每次一个新名字：网页和 MCP 同时打勾不会撞同一个 .tmp
    try:
        with os.fdopen(fd, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + "\n".join(lines).encode("utf-8"))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read(p: Path) -> bytes | None:
    return p.read_bytes() if p.exists() else None


def add_items(courses_dir: Path, course: str, items: list[str], exam: date | None = None) -> tuple[int, int, bool]:
    """只追加没有的章节、只在没有考试日期时补上；已有的行一个字也不删不改。返回 (新增数, 跳过数, 是否写了考试日期)。"""
    names = {e.name for e in os.scandir(courses_dir) if e.is_dir()}
    if course not in names:
        raise ValueError(f"没有这门课：{course}。已有的课：{'、'.join(sorted(names))}")
    p = Path(courses_dir) / course / FILENAME
    raw = _read(p)
    bom, lines = _split(raw or b"")
    cr = "\r" if b"\r\n" in (raw or b"") else ""  # 跟着文件原来的换行走

    def norm(s):
        return " ".join(s.split())

    have = {norm(m.group(4)) for ln in lines if (m := ITEM_RE.match(ln))}
    new = []
    for t in map(norm, items):
        if t and t not in have:
            have.add(t)
            new.append(t)
    if new:
        last = max((i for i, ln in enumerate(lines) if ITEM_RE.match(ln)), default=None)
        pos = last + 1 if last is not None else len(lines) - (lines[-1] == "")
        if pos == len(lines):  # 插入点那一行末尾没换行：先补上
            lines[-1] += cr
            lines.append("")
        lines[pos:pos] = [f"- [ ] {t}{cr}" for t in new]
    fill = False
    if exam:
        end = next((i for i, ln in enumerate(lines[1:], 1) if ln.strip() == "---"), len(lines)) if lines[0].strip() == "---" else 0
        ks = [i for i in range(1, end) if lines[i].partition(":")[0].strip() == "考试"]
        fill = not ks or (len(ks) == 1 and not _front_matter(lines).get("考试"))  # 有重复的键就整段不碰
        if fill and ks:  # 有空的「考试:」：只在冒号后面插日期，注释原样留着
            j = lines[ks[0]].index(":") + 1
            lines[ks[0]] = lines[ks[0]][:j] + f" {exam.isoformat()}" + lines[ks[0]][j:]
        elif fill and end:
            lines.insert(1, f"考试: {exam.isoformat()}{cr}")
        elif fill:
            lines[0:0] = [f"---{cr}", f"考试: {exam.isoformat()}{cr}", f"---{cr}"]
    if not new and not fill:
        return 0, len(items), False
    if _read(p) != raw:  # 读完以后文件又被改了：不硬写
        raise Conflict("文件刚被改过，请再试一次")
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + "\n".join(lines).encode("utf-8"))
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return len(new), len(items) - len(new), fill
