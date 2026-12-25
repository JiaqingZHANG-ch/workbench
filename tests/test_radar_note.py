"""tools/radar_note.py：把某天上过页的雷达条目写进知识库。全部用临时目录，绝不碰真知识库和真库。"""
import html
import importlib.util
import json
import os
import random
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

from workbench import radar

ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-20"
NAME = f"{DAY}｜雷达｜前沿雷达.md"
ZW = "\u200b"


def _markdown_it():
    """项目环境没装 markdown-it，就借 PATH 上别的 Python（本机系统 Python）装的那份：纯 Python，借来能用，不加依赖。"""
    for site in [None, *(Path(d) / "Lib" / "site-packages" for d in os.environ.get("PATH", "").split(os.pathsep) if d)]:
        if site and not (site / "markdown_it").is_dir():
            continue
        sys.path += [str(site)] if site else []
        try:
            from markdown_it import MarkdownIt
            return MarkdownIt("commonmark").enable(["table", "strikethrough"])
        except ImportError:
            continue
        finally:
            if site:
                sys.path.remove(str(site))
    return None


MD = _markdown_it()
needs_eyes = pytest.mark.skipif(MD is None, reason="没找到 markdown-it，「Dataview 眼睛」没跑，这条没查")
_HALF = []  # 这条测试里有检查因为没有 markdown-it 只跑了一半


@pytest.fixture(autouse=True)
def _say_when_only_half_checked():
    _HALF.clear()
    yield
    if _HALF:
        pytest.skip("没找到 markdown-it：自带的检查过了，markdown-it 那一半没查")


def _tool():
    spec = importlib.util.spec_from_file_location("radar_note", ROOT / "tools" / "radar_note.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _item(item_id, title, *, one_liner=None, source="github", author=None):
    return {"id": item_id, "source": source, "title": title, "author_name": author, "handle": None, "avatar_url": None,
            "url": "https://github.com/o/a", "desc": "desc", "lang": None, "ai_related": True, "posted_at": None,
            "metric_value": 500, "metric_total": 500, "score": 80, "group": None, "estimated": False}


def _setup(tmp_path, *, vault=True, items=None, dive=None, reason="评测做成产品功能的完整案例"):
    data, vault_dir = tmp_path / "data", tmp_path / "vault"
    data.mkdir()
    (vault_dir / ".obsidian").mkdir(parents=True)
    raw = {"schedule_json": str(data / "s.json"), "courses_dir": str(data), "db_path": str(data / "wb.db"), "vault_name": "T"}
    if vault:
        raw["vault_dir"] = str(vault_dir)
    (data / "config.json").write_text(json.dumps(raw), encoding="utf-8")
    db = radar.connect(data / "radar.db")
    items = items or [_item("gh:o/a", "o/a")]
    radar.save_domain_day(db, "ai_product", DAY, items, started_at=f"{DAY}T08:30:00+01:00")
    radar.save_picks(db, "ai_product", {"picks": [{"id": items[0]["id"], "pick_reason": reason}]})
    dive = dive or {
        "tldr": "一句话结论在这里",
        "sections": [{"key": "value", "title": "对你有什么用", "md": "用处正文"},
                     {"key": "basics", "title": "从头讲起", "md": "从头正文"},
                     {"key": "how", "title": "它怎么做到的", "md": "原理正文"},
                     {"key": "example", "title": "走一遍例子", "md": "例子正文"}],
        "terms": [{"word": "令牌", "plain": "一小段字"}],
        "links": [{"label": "文档", "url": "https://example.com/doc"}],
    }
    radar.save_analysis(db, items[0]["id"], {"one_liner": "中文标题甲", "tags": [], "deep_dive": dive})
    db.close()
    return ["--config", str(data / "config.json")], vault_dir / "04-AI学习" / "每日雷达" / NAME


def test_writes_one_note_with_everything_in_page_order(tmp_path):
    args, note = _setup(tmp_path)
    assert _tool().main([*args, "--day", DAY]) == 0
    text = note.read_text(encoding="utf-8")
    order = ["## AI 产品", "### 中文标题甲", "评测做成产品功能的完整案例", "一句话结论在这里", "从头正文", "原理正文", "例子正文",
             "用处正文", "令牌", "一小段字", "https://github.com/o/a", "https://example.com/doc"]
    assert [text.index(s) for s in order] == sorted(text.index(s) for s in order)
    assert not list(note.parent.glob("*.tmp"))


def test_rerun_replaces_only_its_own_block(tmp_path):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    block = note.read_text(encoding="utf-8")
    block = re.sub(r"<!-- radar:end.*?-->", "<!-- radar:end -->", block)  # 旧标记没有校验值：照旧整段换掉
    note.write_bytes(("我的开头\r\n\r\n" + block.replace("用处正文", "被改过").replace("\n", "\r\n") + "\r\n我的结尾 没换行").encode("utf-8"))
    assert tool.main([*args, "--day", DAY]) == 0
    got = note.read_bytes().decode("utf-8")
    assert got.startswith("我的开头\r\n\r\n<!-- radar:start") and got.endswith("\r\n我的结尾 没换行")
    assert "用处正文" in got and "被改过" not in got and "\n" not in got.replace("\r\n", "")


@pytest.mark.parametrize("damage", [
    lambda t: t.replace("<!-- radar:start", "<!-- radar:begin"),
    lambda t: re.sub(r"<!-- radar:end.*?-->", "", t),
    lambda t: t + t,
    lambda t: "\n".join(reversed(t.split("\n"))),
    lambda t: "只剩我写的字",
])
def test_damaged_markers_refuse_and_keep_the_file(tmp_path, capsys, damage):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    broken = damage(note.read_text(encoding="utf-8")).encode("utf-8")
    note.write_bytes(broken)
    capsys.readouterr()
    assert tool.main([*args, "--day", DAY]) != 0
    assert note.read_bytes() == broken and "标记" in capsys.readouterr().err


def test_failed_replace_leaves_the_old_file_and_no_temp(tmp_path, monkeypatch):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    before = note.read_bytes()
    db = radar.connect(tmp_path / "data" / "radar.db")
    radar.save_analysis(db, "gh:o/a", {"one_liner": "改过的标题", "tags": []})  # 内容变了才会去写
    db.close()

    def boom(*_):
        raise PermissionError("占用中")

    monkeypatch.setattr(os, "replace", boom)
    assert tool.main([*args, "--day", DAY]) != 0
    assert note.read_bytes() == before and list(note.parent.iterdir()) == [note]


def test_no_vault_dir_says_so_and_exits_zero(tmp_path, capsys):
    args, note = _setup(tmp_path, vault=False)
    assert _tool().main([*args, "--day", DAY]) == 0
    assert "没写" in capsys.readouterr().out and not note.exists()


def test_missing_vault_folder_is_not_created(tmp_path):
    args, note = _setup(tmp_path)
    (tmp_path / "vault" / ".obsidian").rmdir()
    assert _tool().main([*args, "--day", DAY]) != 0
    assert not note.parent.exists()


def test_day_without_content_creates_nothing(tmp_path):
    args, note = _setup(tmp_path)
    assert _tool().main([*args, "--day", "2025-01-01"]) == 0
    assert not note.parent.exists()


@pytest.mark.parametrize("bad", ["2026-13-01", "../2026-12-20", "today"])
def test_bad_day_is_rejected_before_any_path_is_built(tmp_path, bad):
    args, note = _setup(tmp_path)
    assert _tool().main([*args, "--day", bad]) != 0
    assert not note.parent.exists()


def test_outside_text_cannot_break_structure_or_forge_markers(tmp_path):
    evil = "坏\n# 假标题\n<!-- radar:end -->\n[[别的笔记]] #标签 %%藏起来"
    dive = {
        "tldr": evil,
        "sections": [{"key": "basics", "title": evil, "md": f"{evil}\n```\n<!-- radar:end -->\n没关的代码块"},
                     {"key": "how", "title": "h", "md": "正文\n---\n[[x]]"},
                     {"key": "example", "title": "e", "md": "~~~\n还是没关"},
                     {"key": "value", "title": "v", "md": "v"}],
        "terms": [{"word": evil, "plain": evil}],
        "links": [{"label": evil, "url": "https://example.com/a) b\n<!-- radar:end -->"}],
    }
    args, note = _setup(tmp_path, items=[_item("gh:o/a", "o/a", author=evil)], dive=dive, reason="理由 [[x]] #标签 <!-- radar:end -->")
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    text = note.read_text(encoding="utf-8")
    lines = text.split("\n")
    assert sum(ln.startswith("<!-- radar:") for ln in lines) == 2 and text.count("<!--") == 2
    assert "(<https://example.com/a)%20b%0A%3C!--%20radar:end%20--%3E>)" in text  # 链接地址一行、不带空白
    assert not any(ln.startswith("# 假标题") for ln in lines)
    assert sum(ln.startswith("### ") for ln in lines) == 1
    assert not re.search(r"(?<!\\)\[\[", text) and not re.search(r"(?<![\\\S])#标签", text) and "%%" not in text
    assert sum(ln.startswith("```") for ln in lines) % 2 == 0 and sum(ln.startswith("~~~") for ln in lines) % 2 == 0
    assert tool.main([*args, "--day", DAY]) == 0  # 自己写的东西下次还认得
    assert note.read_text(encoding="utf-8") == text


def _note_with(tmp_path, md, **dive):
    sections = [{"key": "basics", "title": "从头讲起", "md": md}] + [{"key": k, "title": k, "md": "正文"} for k in ("how", "example", "value")]
    args, note = _setup(tmp_path, dive={"tldr": "结论", "sections": sections, "links": [], **dive})
    assert _tool().main([*args, "--day", DAY]) == 0
    return args, note


_FENCE = re.compile(r"^((?:[ \t]*(?:>|[-*+](?=\s)|\d+[.)](?=\s)))*[ \t]*)(`{3,}|~{3,})(.*)$")


def _split(text):
    """整篇按 Obsidian 的规矩分成（代码外的段落, 代码块语言名）。任何带缩进、列表、引用前缀的围栏都算没拍平。"""
    outside, langs, fence = [], [], ""
    for line in text.split("\n"):
        m = _FENCE.match(line)
        if fence:  # 代码块里带列表、引用前缀的 ``` 只是内容，不算收尾
            if m and not m[1].strip() and m[2].startswith(fence) and not m[3].strip():
                assert not m[1], f"收尾围栏没顶格：{line!r}"
                fence = ""
        elif m and not (m[2][0] == "`" and "`" in m[3]):
            assert not m[1], f"开头围栏没顶格：{line!r}"
            fence = m[2]
            langs.append(m[3].strip())
            outside.append("")
        else:
            outside.append(line)
    assert not fence, "代码块没关上"
    return "\n".join(outside), langs


def _code_spans(text):
    """段落里照 CommonMark 认行内代码：返回（代码外的字, 代码内容列表）。"""
    plain, codes = [], []
    for para in re.split(r"\n\s*\n", text):
        i = 0
        while i < len(para):
            if para[i] == "\\" and i + 1 < len(para):
                plain.append(para[i:i + 2])
                i += 2
                continue
            run = re.match(r"`+", para[i:])
            if not run:
                plain.append(para[i])
                i += 1
                continue
            n = len(run[0])
            close = re.compile(rf"(?<!`)`{{{n}}}(?!`)").search(para, i + n)
            if close:
                codes.append(para[i + n:close.start()])
                plain.append("·")  # 占位：免得代码两边的字被算成挨着
                i = close.end()
            else:
                plain.append(run[0])
                i += n
        plain.append("\n\n")
    return "".join(plain), codes


def _assert_inert(note):
    text = note.read_text(encoding="utf-8")
    body = "\n".join(ln for ln in text.split("\n") if not ln.startswith("<!-- radar:"))
    outside, langs = _split(body)
    plain, codes = _code_spans(outside)
    live = re.sub(r"\]\(<https?://[^>\n]*>\)", "]()", plain)
    live = re.sub(r"\\.", "·", live)
    assert "![" not in live and "<" not in live, live
    assert not [c for c in codes if c.strip().startswith(("=", "$="))], codes
    assert set(langs) <= {"text", "python", "js", "bash", "json"}, langs
    assert "<%" not in text


def _assert_owner_text_stays_outside(args, note):
    note.write_text("我的开头 ![[我的图]]\n\n" + note.read_text(encoding="utf-8") + "\n我的结尾 [[我的笔记]]\n", encoding="utf-8")
    assert _tool().main([*args, "--day", DAY]) == 0
    outside, _ = _split(note.read_text(encoding="utf-8"))
    assert "我的开头 ![[我的图]]" in outside and "我的结尾 [[我的笔记]]" in outside


@pytest.mark.parametrize("md", [
    "```dataviewjs\ndv.pages()\n```", "```dataview\nLIST\n```", "~~~tasks\nnot done\n~~~", "```query\nx\n```",
    "```dataviewjs {a}\nx\n```", "看 `= this.file.name` 这里", "看 `$= dv.current()` 这里", "看 `  = 1 + 1 ` 和 `` $= x `` 这里",
    "正文 <% tp.system.prompt() %>", "行内 `<% tp.file.title %>` 代码", "```js\n<% tp.user.x() %>\n```",
])
def test_nothing_in_the_dive_runs_when_the_note_is_opened(tmp_path, md):
    args, note = _note_with(tmp_path, md, terms=[{"word": "<% x %>", "plain": "`= 1`"}])
    _assert_inert(note)


def test_plain_code_languages_are_kept(tmp_path):
    args, note = _note_with(tmp_path, "```Python\nx = 1\n```\n\n~~~js title\ny\n~~~\n\n```\nz\n```\n\n用 `a_b` 赋值")
    text = note.read_text(encoding="utf-8")
    assert _split(text)[1] == ["python", "js", "text"] and "`a_b`" in text


def test_code_with_an_equals_sign_shows_as_plain_text_with_nothing_lost(tmp_path):
    args, note = _note_with(tmp_path, "用 `a = b` 赋值")
    text = note.read_text(encoding="utf-8")
    assert "用 \\`a \\= b\\` 赋值" in text  # 反斜杠转义，读起来一个字不少


@pytest.mark.parametrize("md", [
    "![](../x.md)", "![](file:///C:/x.md)", "![图](https://example.com/a.png)", "\\`![[x]]\\`", "\\`<iframe src=x>\\`",
    "``a ` b`` ![[y]]", "`` ` ![[y]] ` ``", "`开头\n接着` ![[x]] `收尾", "![\n](x.md)", "\\\\![[x]]", "反引号 ` 落单 ![[x]]",
])
def test_embeds_and_html_cannot_slip_past_inline_code(tmp_path, md):
    args, note = _note_with(tmp_path, md)
    _assert_inert(note)


@pytest.mark.parametrize("md", [
    "- ```text\n  a\n  ```\n\n后面 [[x]]", "1. ```python\n   a\n   ```", "> ```dataview\n> LIST\n> ```\n\n![[x]]", "> - ~~~text\n>   a\n>   ~~~",
    "- ```text\n  没收尾\n\n列表外的字 ![[x]]", "> ```text\n> 没收尾\n引用外的字 ![[x]]", "  ```text\n  a\n  ```",
])
def test_fences_in_lists_and_quotes_stay_paired(tmp_path, md):
    args, note = _note_with(tmp_path, md)
    _assert_inert(note)
    _assert_owner_text_stays_outside(args, note)


def test_hand_edits_inside_the_markers_are_never_overwritten(tmp_path, capsys):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    edited = note.read_text(encoding="utf-8").replace("用处正文", "用处正文\n\n我的批注").encode("utf-8")
    note.write_bytes(edited)
    capsys.readouterr()
    assert tool.main([*args, "--day", DAY]) == 1
    assert note.read_bytes() == edited and "标记中间有手改的字" in capsys.readouterr().err


def test_line_ending_changes_are_not_hand_edits(tmp_path):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    assert re.search(r"^<!-- radar:end [0-9a-f]{16} -->$", note.read_text(encoding="utf-8"), re.M)
    note.write_bytes(b"\xef\xbb\xbf" + note.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert tool.main([*args, "--day", DAY]) == 0


def test_locked_database_says_why_and_exits_one(tmp_path, capsys):
    args, note = _setup(tmp_path)
    holder = sqlite3.connect(tmp_path / "data" / "radar.db")
    holder.execute("BEGIN EXCLUSIVE")
    try:
        assert _tool().main([*args, "--day", DAY]) == 1
    finally:
        holder.close()
    assert "数据库" in capsys.readouterr().err and not note.exists()


# ---- 只放行认得的：下面的检查不管输入长什么样，只看输出里剩下什么 ----

_ALLOWED_LANGS = {"text", "python", "js", "bash", "json", "swift"}


def _safe_code(code):
    code = re.sub(r"(?<=:)\u200b(?=:)", "", code)  # 只还原两个冒号之间的，别处的零宽字符照旧算错
    head = code.strip(" ")[:1]
    return bool(head) and (head.isalnum() or head in "./-@_*~") and not any(
        c in "|=$<>`![]%{}\\" or unicodedata.category(c) in ("Cc", "Cf") for c in code)


def _assert_whitelisted(body):
    """两行标记之间的正文：自带的检查总跑；有 markdown-it（独立的 CommonMark 解析）再查一遍，没有就记下来报跳过。"""
    outside, langs = _split(body)
    plain, codes = _code_spans(outside)
    live = re.sub(r"\]\(<https?://[^<>\n]*>\)", "]()", plain)
    bare = re.compile(r"<https?://[^\s<>`]+>")  # 裸写的网址
    assert not [u for u in bare.findall(live) if "::" in u or "$" in u], live
    live = bare.sub("·", live)
    live = re.sub(r"\\[!-/:-@\[-`{-~]", "·", live)
    assert set(langs) <= _ALLOWED_LANGS, langs
    assert all(_safe_code(c) for c in codes), codes
    assert not re.search(r"!\[|\[\[|%%|[<$~`]", live), live
    assert "<%" not in body and "<!--" not in body
    if MD is None:
        _HALF.append(body)
        return
    tokens = MD.parse("我的开头\n\n" + body + "\n\n我的结尾")
    flat = [t for tok in tokens for t in [tok, *(tok.children or [])]]
    for t in flat:
        assert t.type not in ("image", "html_block", "html_inline", "s_open"), (t.type, body)
        if t.type == "fence":
            assert t.info in _ALLOWED_LANGS, t.info
        if t.type == "code_inline":
            assert _safe_code(t.content), repr(t.content)
        if t.type == "link_open":
            assert t.attrGet("href").startswith(("http://", "https://")), t.attrGet("href")
    texts = [t.content for t in tokens if t.type == "inline"]
    assert texts[0] == "我的开头" and texts[-1].endswith("我的结尾"), body  # 没被代码块吞掉


@pytest.mark.parametrize("body", ["<iframe src=x>", "<https://a b>", "`\u200b= x`", "`a\u200bb`"])
def test_the_whitelist_check_itself_still_says_no(body):
    with pytest.raises(AssertionError):
        _assert_whitelisted(body)


def _body(note):
    text = note.read_text(encoding="utf-8")
    return text[text.index("\n", text.index("<!-- radar:start")):text.index("<!-- radar:end")]


def _check(tmp_path, md):
    args, note = _note_with(tmp_path, md)
    _assert_whitelisted(_body(note))
    _assert_owner_text_stays_outside(args, note)
    return note.read_text(encoding="utf-8")


@pytest.mark.parametrize("space", ["\u00a0", "\u3000"], ids=["nbsp", "u3000"])
@pytest.mark.parametrize("rest", ["  ```dataviewjs\n  dv.pages()\n  ```", "  普通正文"], ids=["dataviewjs", "text"])
def test_odd_spaces_cannot_close_a_code_block_early(tmp_path, space, rest):
    _check(tmp_path, f"- ```text\n{space * 2}```\n{rest}")


@pytest.mark.parametrize("md", [
    "看 `\ufeff$= dv.current()` 这里", "看 `\ufeff= this.file.name` 这里", "看 `\u200b= this.file.name` 这里",
])
def test_invisible_characters_cannot_hide_a_query(tmp_path, md):
    text = _check(tmp_path, md)
    assert "\ufeff" not in text and "\u200b" not in text


@pytest.mark.parametrize("row", [
    "| `a | b` x `![[y]]` c `d | e` |", "| `a | b` x `![](https://example.com/a.png)` c `d | e` |",
    "| `a | b` x `<iframe src=x>` c `d | e` |", "| `a | b` = this.file.path `c | d` |",
])
def test_table_pipes_cannot_split_code_into_live_text(tmp_path, row):
    _check(tmp_path, f"| 1 | 2 | 3 | 4 |\n|---|---|---|---|\n{row}")


def test_math_cannot_swallow_the_backticks(tmp_path):
    _check(tmp_path, "$$ x\n`code` $$\n\n![[y]] `$= dv.current()`")


def test_tab_indented_code_in_a_list_closes_where_it_should(tmp_path):
    text = _check(tmp_path, "- ```text\n\ta = 1\n\t```\n\n后面的字")
    outside, _ = _split(text)
    assert "后面的字" in outside and "a = 1" in text and "a = 1" not in outside


def test_footnote_cannot_open_a_query_block(tmp_path):
    _check(tmp_path, "正文[^1]\n\n[^1]: ~~~dataviewjs\n    dv.pages()\n    ~~~")


def test_links_that_are_not_http_keep_only_their_words(tmp_path):
    text = _check(tmp_path, "看[甲](obsidian://open?vault=x)和[乙](file:///C:/a%20b)和[丙](https://example.com/a_(b))")
    assert "obsidian:" not in text and "file:" not in text
    assert "看甲和乙和[丙](<https://example.com/a_(b)>)" in text


def test_a_longer_fence_wraps_backticks_inside(tmp_path):
    text = _check(tmp_path, "~~~text\n```dataviewjs\n````\n~~~")
    assert "`````text\n```dataviewjs\n````\n`````" in text


_ATOMS = ["```", "~~~", "````", "`", "``", "- ", "> ", "1. ", "# ", "  ", "    ", "\t", "\u00a0", "\u3000", "\ufeff", "\u200b",
          "\u2028", "|", "|---|", "---", "$$", "$= x", "= x", "![[a]]", "![", "[[", "[", "](", ")", "<i>", "<% z %>", "%%",
          "[^1]: ", "https://a.example", "obsidian://x", "file:///x", "dataviewjs", "text", "\\", "**", "*", "_", "=", "!",
          "::", ":", "&", "&#58;", "&colon;", "(k:: ", "https://a.example/x_(y)::z%", "[l](https://a.example/$k$&#58;&#58;v)", "'", "?", ";", "~",
          "a", "字", " ", " ", "\n", "\n", "\n", "\n\n"]


def test_random_mixtures_stay_inside_the_whitelist():
    tool, rng = _tool(), random.Random(20261225)
    for _ in range(5000):
        md = "".join(rng.choice(_ATOMS) for _ in range(rng.randint(1, 18)))
        body = tool._block(md).replace("<%", "< %")
        try:
            _assert_whitelisted(body)
        except AssertionError as e:
            raise AssertionError(f"{md!r} -> {body!r}: {e}") from None


def test_an_ordinary_dive_looks_the_same(tmp_path):
    spec = importlib.util.spec_from_file_location("seed", ROOT / "tools" / "seed_radar_test.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    extra = "用 `login.py` 和 `read_file()` 看 [文档](https://example.com/a)，命令是 `git log --oneline`。\n\n> **注意**：引用\n\n1. 第一步\n2. 第二步"
    dive = {**seed.NEW_DIVE, "sections": [{**s, "md": f"{s['md']}\n\n{extra}" if s["key"] == "example" else s["md"]}
                                          for s in seed.NEW_DIVE["sections"]]}
    args, note = _setup(tmp_path, dive=dive)
    assert _tool().main([*args, "--day", DAY]) == 0
    text = re.sub(r"\]\(<([^<>]*)>\)", r"](\1)", note.read_text(encoding="utf-8"))  # 链接地址带不带尖括号都一样
    for sec in dive["sections"]:
        assert sec["md"] in text, (sec["key"], text)


def test_rerun_after_the_database_changed_updates_the_note(tmp_path):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    before = note.read_text(encoding="utf-8")
    db = radar.connect(tmp_path / "data" / "radar.db")
    radar.save_analysis(db, "gh:o/a", {"one_liner": "改过的标题", "tags": []})
    db.close()
    assert tool.main([*args, "--day", DAY]) == 0
    after = note.read_text(encoding="utf-8")
    assert "改过的标题" in after and "中文标题甲" not in after
    assert re.findall(r"radar:end (\w+)", after) != re.findall(r"radar:end (\w+)", before)


def test_the_refusal_says_how_to_drop_the_edits(tmp_path, capsys):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    note.write_text(note.read_text(encoding="utf-8").replace("用处正文", "我改的"), encoding="utf-8")
    capsys.readouterr()
    assert tool.main([*args, "--day", DAY]) == 1
    assert "把结尾标记里的校验值删掉再跑" in capsys.readouterr().err
    note.write_text(re.sub(r"(radar:end) \w+", r"\1", note.read_text(encoding="utf-8")), encoding="utf-8")
    assert tool.main([*args, "--day", DAY]) == 0 and "用处正文" in note.read_text(encoding="utf-8")


# ---- Dataview 眼睛：主人库里的 Dataview 在笔记渲染成 HTML 以后再动手，所以也在 HTML 里找 ----

def _dataview_sees(text):
    """它会动的地方：= 或 $= 开头的 code（整块、行内都算）；段落、标题、列表、表格里的「键:: 值」。空列表就是什么都不会变。"""
    tokens = MD.parse(text)
    whole = MD.renderer.render(tokens, MD.options, {})
    codes = [html.unescape(c).strip().strip("\ufeff").strip() for c in re.findall(r"<code[^>]*>(.*?)</code>", whole, re.S)]
    prose = MD.renderer.render([t for t in tokens if t.level or t.type not in ("fence", "code_block")], MD.options, {})
    return [c for c in codes if c.startswith(("=", "$="))] + re.findall(r".*::.*", prose)


def _assert_untouched(body):
    _assert_whitelisted(body)
    text = "我的开头 ![[我的图]]\n\n" + body + "\n\n我的结尾 [[我的笔记]]\n"
    assert not _dataview_sees(text), body
    assert not [c for c in re.findall(r"<code[^>]*>(.*?)</code>", MD.render(text), re.S) if "我的" in c], body


def _reads(md):
    """渲染出来看得到的字。"""
    return html.unescape(re.sub(r"<[^>]*>", "", MD.render(md))).replace(ZW, "").strip()


def _types(md):
    return Counter(t.type for tok in MD.parse(md) for t in [tok, *(tok.children or [])])


def _hrefs(md):
    return [t.attrGet("href") for tok in MD.parse(md) for t in tok.children or [] if t.type == "link_open"]


@needs_eyes
@pytest.mark.parametrize("md", ["`= 1`", "`` $= x ``", "```text\n\n  = 1\n```", "    $= x", "(std::move)", "- [k:: v]", "`a::b`", "# (k&#58;&#58; v)",
                                "| (a:: b) |\n|---|", "[x](https://a.example/?a::b)", "> - ```text\n>   (k:: v)\n>   ```"])
def test_the_eyes_really_see_what_dataview_would_change(md):
    assert _dataview_sees(md)


@needs_eyes
@pytest.mark.parametrize("code", ["===== test session starts =====", "=SUM(A1:A9)", "$= dv.current()", "\n\n  = 1 + 1", "\t$= x", "\u3000= x"])
def test_a_code_block_starting_with_equals_shows_its_own_text(tmp_path, code):
    args, note = _note_with(tmp_path, f"前\n\n```text\n{code}\nend\n```")
    _assert_untouched(_body(note))
    fences = [t.content for t in MD.parse(_body(note)) if t.type == "fence"]
    assert [f.replace(ZW, "") for f in fences] == [f"{code}\nend\n"]


@needs_eyes
@pytest.mark.parametrize("md, reads", [
    ("普通的 (std::move) 括号", "普通的 (std::move) 括号"), ("[键:: ![[别的笔记]]]", "[键:: ![[别的笔记]]]"), ("用 `std::move` 搬", "用 std::move 搬"),
    ("(k:\\: v)", "(k:: v)"), ("(k\\:\\:\\: v)", "(k::: v)"), ("(k::: v)", "(k::: v)"), ("(k:::: v)", "(k:::: v)"), ("(k:\u200b: v)", "(k:: v)"),
    ("(k&#58;&#58; v)", "(k&#58;&#58; v)"), ("(k&colon;&colon; v)", "(k&colon;&colon; v)"), ("AT&T 和 a && b", "AT&T 和 a && b"),
    ("# 标题 (k:: v)", "# 标题 (k:: v)"), ("- **(k:: v)**", "(k:: v)"), ("(k:[:](obsidian://x) v)", "(k:: v)"), ("[甲\n| :: |\n乙]", "[甲\n| :: |\n乙]"),
    ("[(k:: v)](https://example.com/a)", "(k:: v)"), ("https://example.com/(a::b)", "https://example.com/(a%3A%3Ab)"),
    ("[x](https://example.com/?(a:::b))", "x"), ("[x](https://example.com/?(a&#58;&#58;b))", "x"), ("https://example.com/?a&#58;&#58;b", "https://example.com/?a&#58%3B&#58%3Bb"),
])
def test_double_colons_in_the_dive_are_not_a_field(tmp_path, md, reads):
    args, note = _note_with(tmp_path, md)
    _assert_untouched(_body(note))
    assert _reads(_tool()._block(md)) == reads


@needs_eyes
def test_double_colons_in_table_cells_are_not_a_field():
    out = _tool()._block("| (a:: b) | `c::d` |\n|:--|--:|\n| [e:: ![[x]]] | f |")
    _assert_untouched(out)
    assert _types(out)["td_open"] == 2 and "[e:: ![[x]]]" in _reads(out)


@needs_eyes
def test_double_colons_in_one_line_fields_are_not_a_field(tmp_path):
    evil = "(键:: ![[别的笔记]]) &#58;&#58; a:::b `std::move`"
    dive = {"tldr": evil, "sections": [{"key": k, "title": evil, "md": "正文"} for k in ("basics", "how", "example", "value")],
            "how_steps": [{"title": evil, "text": evil}] * 3, "terms": [{"word": evil, "plain": evil}],
            "links": [{"label": evil, "url": "https://example.com/(k:: v)?&#58;&#58;"}]}
    args, note = _setup(tmp_path, items=[_item("gh:o/a", evil), ], dive=dive, reason=evil)
    db = radar.connect(tmp_path / "data" / "radar.db")
    radar.save_analysis(db, "gh:o/a", {"one_liner": evil[:40], "tags": []})
    db.close()
    assert _tool().main([*args, "--day", DAY]) == 0
    _assert_untouched(_body(note))
    assert _reads(_body(note)).count(evil) >= 13  # 每一处都看得到原样的字


@pytest.mark.parametrize("url, want", [
    ("https://example.com/\u200ba\ufeffb", "https://example.com/ab"), ("https://example.com/100%", "https://example.com/100%25"),
    ("https://example.com/%zz%4", "https://example.com/%25zz%254"), ("https://example.com/a%20b%E4%BD%A0", "https://example.com/a%20b%E4%BD%A0"),
    ("https://example.com/$x$", "https://example.com/%24x%24"), ("https://example.com/a::b:::c", "https://example.com/a%3A%3Ab%3A%3A%3Ac"),
    ("https://example.com/?a=1&b=2", "https://example.com/?a=1&b=2"), ("https://example.com/?a=1&amp;b=2", "https://example.com/?a=1&b=2"),
    ("https://example.com/?a&amp;#58;&amp;#58;b", "https://example.com/?a&#58%3B&#58%3Bb"),
])
def test_link_addresses_are_cleaned_and_encoded(url, want):
    tool = _tool()
    assert tool._link("文", url) == f"- [文](<{want}>)"
    assert tool._block(f"[文]({url})") == f"[文](<{want}>)"


@needs_eyes
@pytest.mark.parametrize("md, hrefs, reads", [
    ("看 https://example.com/a_b_c。后面", ["https://example.com/a_b_c"], None), ("看 https://example.com/a_b.", ["https://example.com/a_b"], None),
    ("（https://example.com/x）", ["https://example.com/x"], None), ("(https://example.com/x_(y))", ["https://example.com/x_(y)"], None),
    ("https://example.com/a，https://example.com/b；", ["https://example.com/a", "https://example.com/b"], None),
    ("**见 https://example.com/a_b**", ["https://example.com/a_b"], "见 https://example.com/a_b"),
    ("(见 https://example.com/a)的说明", ["https://example.com/a"], None), ("[见 https://example.com/a]的说明", ["https://example.com/a"], None),
    ("看 https://example.com/a_(b_(c))_d(e)f 吧", ["https://example.com/a_(b_(c))_d(e)f"], None),
    ("https://example.com/甲(乙)丙", ["https://example.com/%E7%94%B2(%E4%B9%99)%E4%B8%99"], None),
    ("(https://example.com/a)https://example.com/b", ["https://example.com/a", "https://example.com/b"], None),
    ("https://example.com/?a=1&amp;b=2 好", ["https://example.com/?a=1&b=2"], "https://example.com/?a=1&b=2 好"),
    ("https://example.com/a\\_b 好", ["https://example.com/a_b"], "https://example.com/a_b 好"),
    ("看 <https://example.com/a_b>", ["https://example.com/a_b"], "看 https://example.com/a_b"),
    ("[https://example.com/a_b](https://example.com/a_b)", ["https://example.com/a_b"], "https://example.com/a_b"),
    ("[**https://example.com/a_b**](https://example.com/c)", ["https://example.com/c"], "https://example.com/a_b"),
    ("- https://example.com/?b=1&c=2;", ["https://example.com/?b=1&c=2"], "https://example.com/?b=1&c=2;"),
    ('"https://example.com/a!"', ["https://example.com/a"], None), ("只有 https:// 开头", [], None), ("用 `https://example.com/a_b`", [], "用 https://example.com/a_b"),
])
def test_bare_addresses_stay_clickable_and_whole(md, hrefs, reads):
    out = _tool()._block(md)
    _assert_untouched(out)
    assert _hrefs(out) == hrefs and _reads(out) == (reads or md)


@needs_eyes
def test_a_bare_address_in_a_table_stops_at_the_cell():
    out = _tool()._block("| 甲 | 乙 |\n|---|---|\n|https://example.com/a_b|字|")
    assert _hrefs(out) == ["https://example.com/a_b"] and _types(out)["td_open"] == 2


@needs_eyes
@pytest.mark.parametrize("md, texts", [
    ("- 甲\n  ```bash\n  ls\n  ```\n    说明", ["甲", "说明"]),
    ("- 甲\n  ```bash\n  ls\n  ```\n\n      说明\n      第二行", ["甲", "说明\n第二行"]),
    ("- 甲\n  ```bash\n  ls\n  ```\n    - 子一\n    - 子二\n- 乙\n\n  乙的话", ["甲", "子一", "子二", "乙", "乙的话"]),
    ("1. 甲\n\n    ```bash\n    ls\n    ```\n\n    说明\n\n    - 子\n\n      子的话\n\n2. 乙\n\n    乙的话", ["甲", "说明", "子", "子的话", "乙", "乙的话"]),
    ("1. 甲\n```bash\nls\n```\n    说明\n2. 乙", ["甲", "说明", "乙"]),
    ("1. 甲\n   ```bash\n   ls\n   ```\n   - 子\n2. 乙\n3. 丙", ["甲", "子", "乙", "丙"]),
    ("1. 甲\n   ```bash\n   ls\n   ```\n\n   - 子\n\n   说明\n2. 乙\n\n    乙的话\n3. 丙", ["甲", "子", "说明", "乙", "乙的话", "丙"]),
    ("1. 甲\n   ```bash\n   ls\n   ```\n     说明\n2. 乙", ["甲", "说明", "乙"]),
    ("- 甲\n\t```bash\n\tls\n\t```\n\t说明\n\t\t更深", ["甲", "说明\n更深"]),
    ("- 甲\n    - 子\n      ```bash\n      ls\n      ```\n      说明\n    - 子二\n      续\n- 乙", ["甲", "子", "说明", "子二\n续", "乙"]),
    ("1. 甲\n\n    ```bash\n    ls\n    ```\n\n    > **注意**：别这样", ["甲", "**注意**：别这样"]),
    ("- 甲\n  ```bash\n  ls\n  ```\n      > 引\n      >\n      > - 子\n      >\n      >   子的话\n\n  说明\n- 乙", ["甲", "引", "子", "子的话", "说明", "乙"]),
    ("- 甲\n  ```bash\n  ls\n  ```\n  - 子\n\n    > 引\n\n    子的话\n- 乙", ["甲", "子", "引", "子的话", "乙"]),
    ("1. 甲\n   ```bash\n   ls\n   ```\n   > 引\n2. 乙", ["甲", "引", "乙"]),
    ("> - 甲\n>   ```bash\n>   ls\n>   ```\n>     说明", ["甲", "说明"]),
])
def test_text_after_a_code_block_in_a_list_is_not_code(md, texts):
    out = _tool()._block(md)
    _assert_untouched(out)
    tokens = MD.parse(out)
    assert [t.content for t in tokens if t.type == "inline"] == texts, out
    assert [(t.type, t.content) for t in tokens if t.type in ("fence", "code_block")] == [("fence", "ls\n")], out


@needs_eyes
def test_sub_lists_after_a_code_block_keep_their_level():
    out = _tool()._block("1. 甲\n   ```bash\n   ls\n   ```\n   - 子\n     - 孙\n   - 子二")
    levels = [(t.content, t.level) for t in MD.parse(out) if t.type == "inline"]
    assert levels == [("甲", 3), ("子", 3), ("孙", 5), ("子二", 3)], out


@needs_eyes
@pytest.mark.parametrize("where", ["用 {} 看", "**用 {} 看**", "| 甲 | 乙 |\n|---|---|\n| {} | **看 {} 这** |", "- {}", "> 用 {}", "[看 {}](https://example.com/a)"],
                         ids=["text", "bold", "table", "list", "quote", "link"])
@pytest.mark.parametrize("code", ["__init__.py", "~/.ssh", 'git commit -m "x"', "*.py", "**kwargs", "f(**kwargs)", "a**b", "it's", "a?b;c", "rm *~", "~~x~~"])
def test_everyday_inline_code_stays_code(code, where):
    md = where.replace("{}", f"`{code}`")
    out = _tool()._block(md)
    _assert_untouched(out)
    assert MD.render(out) == MD.render(md)
    assert _types(out)["code_inline"] == md.count(f"`{code}`") and _types(out)["strong_open"] == where.count("**") // 2


@pytest.mark.parametrize("lang, code, want", [
    ("js", "// (键:: ![[别的笔记]])\nf()", "text"), ("cpp", "  std::move(x);", "text"), ("js", "a ? b : c", "js"), ("cpp", "int x;", "cpp"),
])
def test_code_with_double_colons_is_left_uncoloured_and_word_for_word(lang, code, want):
    assert _tool()._block(f"```{lang}\n{code}\n```") == f"```{want}\n{code}\n```"  # 上色会生成 span，Dataview 就会进去改字


def _ordinary_dive():
    spec = importlib.util.spec_from_file_location("seed", ROOT / "tools" / "seed_radar_test.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    extra = ("用 `login.py` 和 `__init__.py`，**先看 `std::move`** 再看 AT&T 的 [文档](https://example.com/a_b)。\n\n1. 第一步\n\n   ```bash\n   = 1\n   ```\n\n"
             "   说明 (k:: v)\n2. 第二步\n\n地址在 https://example.com/a_b。")
    return {**seed.NEW_DIVE, "sections": [{**s, "md": f"{s['md']}\n\n{extra}" if s["key"] == "example" else s["md"]} for s in seed.NEW_DIVE["sections"]]}


@needs_eyes
def test_an_ordinary_dive_keeps_every_format_and_every_word(tmp_path):
    dive = _ordinary_dive()
    kinds = ("table_open", "td_open", "fence", "code_inline", "strong_open", "bullet_list_open", "ordered_list_open", "list_item_open")
    want = sum((_types(s["md"]) for s in dive["sections"]), Counter())
    assert all(want[k] for k in kinds), want  # 种子里真有，下面才算查到了
    args, note = _setup(tmp_path, dive=dive)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    body = _body(note)
    _assert_untouched(body)
    got = sum((_types(tool._block(s["md"])) for s in dive["sections"]), Counter())
    assert {k: got[k] for k in kinds if k != "ordered_list_open"} == {k: want[k] for k in kinds if k != "ordered_list_open"}  # 代码块把有序列表断成两段
    assert got["ordered_list_open"] >= want["ordered_list_open"]
    page = "".join(_reads(body).split())
    for sec in dive["sections"]:
        assert "".join(_reads(sec["md"]).split()) in page, sec["key"]


@needs_eyes
def test_random_mixtures_are_left_alone_by_dataview():
    tool, rng = _tool(), random.Random(20261226)

    def mix(n):
        return "".join(rng.choice(_ATOMS) for _ in range(rng.randint(1, n)))

    for i in range(4000):
        a, b = mix(14), mix(6)
        if i % 2:
            out = tool._block(a)
        else:
            out = f"### {tool._inline(a)}\n\n- **{tool._inline(b)}**：{tool._inline(a)}\n{tool._link(a, 'https://a.example/' + b)}"
        try:
            _assert_untouched(out.replace("<%", "< %"))
            if i % 2:  # 代码块的语言名、不是 http 的地址本来就不留，先避开，别的字一个不许少
                a = re.sub(r"(`{3,}|~{3,})", r"\1\n", a).replace("](", "] (").replace("] (https", "](https")
                kept = re.sub(r"^`{3,}text$", "", out := tool._block(a), flags=re.M)
                assert re.findall("[a-z字]", kept) == re.findall("[a-z字]", a)
            else:
                assert _reads(tool._inline("字" + a)) == " ".join(tool._clean(" ".join(("字" + a).split())).split(" ")).strip()
        except AssertionError as e:
            raise AssertionError(f"{a!r} {b!r} -> {out!r}: {e}") from None


def test_rerun_with_nothing_new_changes_no_byte(tmp_path):
    args, note = _setup(tmp_path, dive=_ordinary_dive(), reason="(k:: v) &#58;")
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    mine = ("我的开头 (评分:: 5) ![[我的图]]\r\n\r\n".encode(), "\r\n我的结尾 `= this.file.name`".encode())
    note.write_bytes(mine[0] + note.read_bytes().replace(b"\n", b"\r\n") + mine[1])
    before = note.read_bytes()
    assert tool.main([*args, "--day", DAY]) == 0
    assert note.read_bytes() == before and before.startswith(mine[0]) and before.endswith(mine[1])


@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"], ids=["plain", "bom"])
def test_rerun_with_nothing_new_does_not_rewrite_the_file(tmp_path, capsys, bom):
    args, note = _setup(tmp_path)
    tool = _tool()
    assert tool.main([*args, "--day", DAY]) == 0
    note.write_bytes(bom + note.read_bytes())
    os.utime(note, (1_700_000_000, 1_700_000_000))
    before = note.stat()
    capsys.readouterr()
    assert tool.main([*args, "--day", DAY]) == 0
    after = note.stat()
    assert (after.st_mtime_ns, after.st_ino) == (before.st_mtime_ns, before.st_ino) and "没变" in capsys.readouterr().out
