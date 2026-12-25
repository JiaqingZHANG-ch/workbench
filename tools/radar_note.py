"""把某一天上过页的前沿雷达条目写成一份知识库笔记。

  python tools/radar_note.py [--day YYYY-MM-DD]    默认今天

写到 <vault_dir>/04-AI学习/每日雷达/YYYY-MM-DD｜雷达｜前沿雷达.md。重跑只换两行标记之间的内容，
标记外面的字原样留着；标记少了、多了、顺序反了，或标记中间有手改的字，就不写，退出码 1。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
import sys
import unicodedata
import urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from workbench import radar, vault_log  # noqa: E402
from workbench.config import load_config  # noqa: E402
from workbench.schedule_edit import _write_atomic  # noqa: E402

START = "<!-- radar:start（两行标记之间由程序重写，自己的话写在外面） -->"
# 结尾标记带中间内容的校验值；旧笔记的没有
_END_LINE = re.compile(r"^<!-- radar:end(?: ([0-9a-f]{16}))? -->(?=\r?$)", re.M)
# 知识库里有插件会执行特定语言的代码块，所以只放行这些
_LANGS = frozenset("text python py javascript js typescript ts tsx jsx bash sh shell powershell json yaml yml toml "
                   "html css sql rust go java c cpp csharp swift kotlin ruby php markdown md diff ini dockerfile".split())
# 行首的列表、引用记号
_PREFIX = r"(?:[ \t]*(?:>|(?:[-*+]|\d{1,9}[.)])(?=[ \t])))*[ \t]*"
_FENCE = re.compile(rf"({_PREFIX})(`{{3,}}|~{{3,}})(.*)")
_QUOTE = re.compile(r"(?:(?:[ \t]*>)+[ \t]?)?")
_LIST = re.compile(r"(?:[-*+]|(\d{1,9}[.)]))[ \t]")
_MARKS = r"\\*_\[\]#%<>~=$!&"  # 落单就要转义的记号；单行字段里再加 ` 和 |
_PUNCT = r"[!-/:-@\[-`{-~]"
_ESCAPED = re.compile(rf"\\({_PUNCT})")
_INLINE = re.compile(rf"([`|{_MARKS}])")
# 正文只放行认得的几种写法，落单的记号一律转义。表格的 | 不在记号里，原样留着
_TOKEN = re.compile(
    # 裸写的网址，带不带尖括号都行；遇到空白、引号、中文标点、加粗记号就停
    r"(?P<angle><)?(?<![A-Za-z0-9])(?P<url>https?://(?=[A-Za-z0-9])(?:(?!\*\*)(?:\\" + _PUNCT +
    r"|[^\s<>\"`|\\\u2010-\u2027\u3000-\u303f\uff00-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65]))+)(?(angle)>)"
    r"|(?P<pair>\\" + _PUNCT + r")"  # 原文已经转义过的标点
    r"|(?P<tick>`+)(?:(?P<code>[^`]+)(?P=tick)(?!`))?"
    r"|\[(?P<label>[^\[\]]*)\]\((?P<dest>(?:[^()]|\([^()]*\))*)\)"
    r"|\*\*(?P<bold>(?=\S)(?>`[^`]+`|.)+?(?<=\S))\*\*"  # 里面的行内代码整段跳过，`**kwargs` 不算收尾
    r"|(?P<mark>[" + _MARKS + r"])")
_CODE_PUNCT = " _.,/-:@+#()\"'?;*~"  # 行内代码里除了字母、数字、汉字，只认这些


def _clean(text: str) -> str:
    """去掉控制符和零宽字符（含 U+FEFF）：看不见，却能让记号躲过检查。"""
    return "".join(c for c in text if c == "\t" or unicodedata.category(c) not in ("Cc", "Cf"))


def _escape(text: str) -> str:
    return _INLINE.sub(r"\\\1", text)


def _apart(text: str) -> str:
    """连着的冒号之间塞零宽空格：Dataview 会把「(键:: 值)」整段换成值，再当 Markdown 渲染一遍。"""
    return re.sub(r":(?=\\?:)", ":\u200b", text)


def _inline(text) -> str:
    """外面来的一行字（标题、理由、词语）：换行并成空格，Markdown 记号全转义。"""
    return _apart(_escape(_clean(" ".join(str(text or "").split()))))


def _url(url: str) -> str:
    url = _clean(re.sub(r"[\s<>\\|`$\[\]]", lambda m: urllib.parse.quote(m[0]), url))  # 换行要先编码，不然被清掉
    url = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", url).replace("&amp;", "&")
    url = re.sub(r"(&#?\w+);", r"\1%3B", url)  # &#58; 会被还原成冒号
    return re.sub(r"::+", lambda m: "%3A" * len(m[0]), url)


def _bare_end(url: str) -> int:
    """裸写的网址到哪儿为止：碰到没配对的右括号就停，末尾的标点也还给正文。"""
    n, still_open = 0, {")": 0, "]": 0}
    for c in url:
        if c in "([":
            still_open[")" if c == "(" else "]"] += 1
        elif c in still_open:
            if not still_open[c]:
                break
            still_open[c] -= 1
        n += 1
    n = len(url[:n].rstrip(".,:;!?'*_~"))
    return n - (url[n - 1] == "\\")


def _text(text: str, linked: bool = False) -> str:
    """一段字里认得的写法放行，其余转义。linked：已经在链接文字里，网址不再套一层链接。"""
    out, pos = [], 0
    while m := _TOKEN.search(text, pos):
        out.append(text[pos:m.start()])
        pos = m.end()
        if m["url"]:
            if not m["angle"]:
                pos = m.start() + _bare_end(m["url"])
            addr = _ESCAPED.sub(r"\1", text[m.start("url"):min(pos, m.end("url"))])
            out.append(_escape(addr) if linked else f"<{_url(addr)}>")
        else:
            out.append(_token(m, linked))
    return "".join(out) + text[pos:]


def _token(m: re.Match, linked: bool) -> str:
    if m["pair"]:
        return m[0]
    if m["mark"]:
        return _escape(m[0])
    if m["tick"]:
        code = m["code"] or ""
        head = code.strip(" ")[:1]
        safe = head and (head.isalnum() or head in "./-@_*~") and all(c.isalnum() or c in _CODE_PUNCT for c in code)
        return m[0] if safe else _escape(m[0])
    if m["bold"] is not None:
        return f"**{_text(m['bold'], linked)}**"
    dest = re.sub(r'[ \t]+"[^"]*"$', "", m["dest"].strip()).removeprefix("<").removesuffix(">")
    if not dest.startswith(("http://", "https://")):
        return _text(m["label"], linked)
    return f"[{_text(m['label'], True)}](<{_url(_ESCAPED.sub(r'\1', dest))}>)"


def _line(line: str) -> str:
    """代码块以外的一行。"""
    quote = re.match(r"(?:[ \t]*>)*", line)[0]
    rest = line[len(quote):]
    if "|" in rest and re.fullmatch(r"[ \t|:-]+", rest):  # 表格分隔行
        return _apart(line)
    if re.fullmatch(r"[ \t]*[-=*_][-=*_ \t]*", rest):  # 单独的横线会把上一行变成标题
        return quote + re.sub(r"[-=*_]", r"\\\g<0>", rest)
    head = re.match(_PREFIX, line)[0]
    return head + _apart(_text(line[len(head):]))


def _width(space: str) -> int:
    """缩进只数空格和 Tab，Tab 跳到下一个 4 的倍数。"""
    n = 0
    for c in space:
        n += 4 - n % 4 if c == "\t" else 1
    return n


def _pull(line: str, frames: list[list], out: list[str]) -> str:
    """代码块顶格写了，后面的行跟着往左挪，不然缩进 4 格会变成代码。
    frames：引用外、引用里各记一份 [往左挪几格, 挪完是不是在新起的列表里]。"""
    head = ""
    for frame in frames:
        text = line.lstrip(" \t")
        if text:
            width = _width(line[:len(line) - len(text)])
            frame[0] = min(frame[0], width) if frame[1] else width
            line = " " * (width - frame[0]) + text
            item = _LIST.match(text)
            frame[1] = bool(item) or (frame[1] and width > frame[0])
        if head or not text.startswith(">"):
            break
        head = _QUOTE.match(line)[0]
        line = line[len(head):]
    if not head:
        frames[1][:] = 0, False  # 出了引用，里面的列表也结束
    if text and item and item[1]:
        quote = _QUOTE.match(out[-1])[0]
        last = out[-1][len(quote):]
        prose = last.lstrip(" \t")
        outer = not _LIST.match(prose) and len(last) - len(prose) <= width - frame[0]
        if prose and (outer or (quote and not head)):  # 编号紧跟在外层的一段话或引用后面不算列表，得空一行
            out.append(head.rstrip())
    return head + line


def _block(md) -> str:
    """讲解正文。代码块整段收齐再写：反引号围栏、顶格、比里面最长的一串反引号还长，内容关不掉它。
    代码块以外只放行 _TOKEN 认得的写法。"""
    lines = [_clean(x).replace("<!--", "<! --") for x in str(md or "").splitlines()]
    out: list[str] = []
    frames = None  # 碰到过代码块以后才有，见 _pull
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        i += 1
        if not m or (m[2][0] == "`" and "`" in m[3]):
            line = lines[i - 1]
            out.append(_line(_pull(line, frames, out) if frames else line))
            continue
        prefix, mark = m[1], m[2]
        depth = re.match(r"(?:[ \t]*>)*", prefix)[0].count(">")
        quoted = re.compile(rf"(?:[ \t]*>){{{depth}}}[ \t]?" if depth else "")
        inner = prefix[quoted.match(prefix).end():]
        indent, in_list = _width(inner), bool(re.search(r"[-*+.)]", inner))
        code: list[str] = []
        while i < len(lines) and (head := quoted.match(lines[i])):  # 引用结束，代码块也结束
            rest = lines[i][head.end():]
            text = rest.lstrip(" \t")
            lead = _width(rest[:len(rest) - len(text)])
            if re.fullmatch(rf"[ \t]*{mark[0]}{{{len(mark)},}}[ \t]*", rest) and lead < indent + 4:
                i += 1
                break
            if in_list and rest.strip(" \t") and lead < indent:  # 列表结束
                break
            code.append(" " * max(lead - indent, 0) + text if indent else rest)
            i += 1
        body = "\n".join(code)
        if body.strip().startswith(("=", "$=")):  # Dataview 把 = 开头的代码当查询，换掉原文
            code[0] = "\u200b" + code[0]
        longest = max((len(run) for x in code for run in re.findall("`+", x)), default=0)
        tick = "`" * max(3, longest + 1)
        lang = (m[3].split() or [""])[0].lower()
        plain = lang not in _LANGS or "::" in body  # 上色会生成 span，Dataview 会进 span 里改「键:: 值」
        out += [tick + ("text" if plain else lang), *code, tick]
        frames = [[0, False], [0, False]]
    return "\n".join(out).strip("\n")


def _digest(middle: str) -> str:
    return hashlib.sha256(middle.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def _link(label, url) -> str | None:
    url = _url(str(url or "").strip())
    if not url.startswith(("http://", "https://")):
        return None
    return f"- [{_inline(label)}](<{url}>)"


def _item(it: dict) -> list[str]:
    who = it["title"] if it["source"] == "github" else " · ".join(filter(None, [it.get("author_name"), it.get("handle")]))
    out = [f"### {_inline(it.get('one_liner') or it['title'])}", ""]
    if who:
        out += [f"来源：{radar.SOURCE_LABELS[it['source']]} · {_inline(who)}", ""]
    if it.get("pick_reason"):
        out += [f"**为什么挑它**：{_inline(it['pick_reason'])}", ""]
    dd = it.get("deep_dive")
    if not dd:
        out += ["还没有讲解。", ""]
        dd = {}
    else:
        out += [f"**一句话结论**：{_inline(dd.get('tldr'))}", ""]
    order = {k: i for i, k in enumerate(radar.SECTION_KEYS)}
    for sec in sorted(dd.get("sections") or [], key=lambda s: order.get(s.get("key"), len(order))):
        out += [f"#### {_inline(sec.get('title'))}", ""]
        if sec.get("key") == "how" and dd.get("how_steps"):
            out += [f"{n}. **{_inline(s['title'])}**：{_inline(s['text'])}" for n, s in enumerate(dd["how_steps"], 1)] + [""]
        out += [_block(sec.get("md")), ""]
    if dd.get("terms"):
        out += ["#### 词语解释", ""] + [f"- **{_inline(t['word'])}**：{_inline(t['plain'])}" for t in dd["terms"]] + [""]
    links = [_link("GitHub 原仓库" if it["source"] == "github" else "查看原帖", it["url"])]
    links += [_link(lk.get("label"), lk.get("url")) for lk in dd.get("links") or [] if lk.get("url") != it["url"]]
    return out + ["#### 原文链接", ""] + [x for x in links if x] + [""]


def render(db, day: str) -> str | None:
    """两行标记连同中间的内容；那天没有上过页的就是 None。"""
    body: list[str] = []
    for domain, name in radar.DOMAINS:
        items = radar._domain_items(db, domain, day, shown=True, include_deep_dive=True)
        if not items:
            continue
        body += [f"## {name}", ""]
        for it in items:
            body += _item(it)
    if not body:
        return None
    middle = "\n".join(["", "", f"# 前沿雷达 {day}", "", *body, ""]).replace("<%", "< %")  # 拆开 Templater 的记号
    return f"{START}{middle}<!-- radar:end {_digest(middle)} -->"


def merge(old: str, block: str) -> str:
    """把 old 里两行标记之间（含标记）换成 block；标记不是恰好各一行、先后颠倒、中间被手改过就抛 ValueError。"""
    if "\r\n" in old:
        block = block.replace("\n", "\r\n")
    starts = list(re.finditer(rf"^{re.escape(START)}(?=\r?$)", old, re.M))
    ends = list(_END_LINE.finditer(old))
    if len(starts) != 1 or len(ends) != 1 or starts[0].start() > ends[0].start():
        raise ValueError(f"开头标记找到 {len(starts)} 行、结尾标记找到 {len(ends)} 行（应各 1 行、开头在前），"
                         "笔记没动。把两行标记改回原样，或把这个文件改名后重跑")
    if ends[0][1] and ends[0][1] != _digest(old[starts[0].end():ends[0].start()]):  # 旧标记没有校验值
        raise ValueError("标记中间有手改的字，挪到标记外再重跑；要放弃这些改动，把结尾标记里的校验值删掉再跑。笔记没动")
    return old[:starts[0].start()] + block + old[ends[0].end():]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="把某天上过页的前沿雷达条目写进知识库")
    ap.add_argument("--day", default=datetime.now().astimezone().date().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--config", default=ROOT / "data" / "config.json", type=Path, help="默认 data/config.json")
    args = ap.parse_args(argv)
    try:
        day = radar.parse_day(args.day)
        cfg = load_config(args.config)
        if not cfg.vault_dir:
            print("config 里没配 vault_dir，没写")
            return 0
        vault = vault_log.root(cfg)
        db_path = radar.path_for(cfg)
        db_path = db_path if db_path.is_absolute() else ROOT / db_path
        block = None
        if db_path.exists():
            db = radar.connect(db_path)
            try:
                block = render(db, day)
            finally:
                db.close()
        if block is None:
            print(f"{day} 没有上过页的内容，没建文件")
            return 0
        note = vault / "04-AI学习" / "每日雷达" / f"{day}｜雷达｜前沿雷达.md"
        raw = note.read_bytes() if note.exists() else None
        text = block + "\n" if raw is None else merge(raw.decode("utf-8-sig"), block)
        if raw is not None and raw.removeprefix(b"\xef\xbb\xbf") == text.encode("utf-8"):
            print(f"没变，不用写：04-AI学习/每日雷达/{note.name}")
            return 0
        note.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(note, text, bom=bool(raw) and raw.startswith(b"\xef\xbb\xbf"))
    except sqlite3.Error as e:
        print(f"没写：数据库被占着或读不了，过一会儿再跑（{e}）", file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:  # ValidationError、读不了配置、知识库不在、标记坏了、文件被占
        reason = f"{type(e).__name__}：{e.strerror}" if isinstance(e, OSError) and e.strerror else str(e)  # 不带路径
        print(f"没写：{reason}", file=sys.stderr)
        return 1
    print(f"已写：04-AI学习/每日雷达/{note.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
