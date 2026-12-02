"""上课页「跟着做」的文字怎么分块（web/steps.js，不碰 DOM，用 node 直接跑）。"""
import json
import subprocess
from pathlib import Path

MOD = (Path(__file__).parent.parent / "web" / "steps.js").as_uri()


def blocks(text):
    js = f"import {{ parseSteps }} from {json.dumps(MOD)}; console.log(JSON.stringify(parseSteps({json.dumps(text, ensure_ascii=False)})));"
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_intro_line_then_numbers_without_blank_line():
    # Obsidian 里这样写就是一段话加一个列表，页面上不能挤成一行
    assert blocks("第一轮，两步：\n1. 打开文件夹\n2. 对它说一句话") == [
        {"type": "p", "text": "第一轮，两步："},
        {"type": "ol", "start": 1, "items": ["打开文件夹", "对它说一句话"]}]


def test_loose_list_keeps_counting():
    # 步骤之间空一行也是同一个列表，不能变成两个都从 1 开始的列表
    assert blocks("1. 打开\n\n2. 说话\n\n3. 检查") == [{"type": "ol", "start": 1, "items": ["打开", "说话", "检查"]}]


def test_wrapped_line_belongs_to_the_step_above():
    assert blocks("1. 对它说：先问我\n   它会先问给谁用\n2. 回答") == [
        {"type": "ol", "start": 1, "items": ["对它说：先问我 它会先问给谁用", "回答"]}]


def test_paragraph_between_lists_starts_a_new_list():
    assert blocks("第一轮：\n\n1. 甲\n2. 乙\n\n第二轮：\n\n1. 丙") == [
        {"type": "p", "text": "第一轮："}, {"type": "ol", "start": 1, "items": ["甲", "乙"]},
        {"type": "p", "text": "第二轮："}, {"type": "ol", "start": 1, "items": ["丙"]}]


def test_dash_list_and_plain_paragraphs():
    assert blocks("先准备：\n- Claude Code\n- Obsidian\n\n做完检查：它问了为什么吗？") == [
        {"type": "p", "text": "先准备："}, {"type": "ul", "items": ["Claude Code", "Obsidian"]},
        {"type": "p", "text": "做完检查：它问了为什么吗？"}]
