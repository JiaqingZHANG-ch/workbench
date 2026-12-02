"""今日一说的 AI 教练（用户 12-01 定：就在法语页里说，浏览器听写成文字，Claude 来看）。
第 1 遍：只指出哪几句有错、错在哪一类，不给改法，让用户自己再说一遍（自己改出来记得牢）。
第 2 遍：完整纠错；第二遍里还错的照常经 fr-log.cjs 记进纠错本，两遍的词数记进 french-words.jsonl，再记一笔「法语：今日一说」。
用工作台对话框同一个 key 和模型。没 key / 调用失败 → {"ok": False, "why": ...}，前端照样显示听写的文字。"""
import json
import os
import shutil
import subprocess
from contextlib import closing
from datetime import date
from pathlib import Path

import anthropic

from workbench import chat, french, log

FR_LOG = Path(__file__).resolve().parents[4] / "工具" / "钩子" / "fr-log.cjs"
TITLE = "法语：今日一说"

SYSTEM = """你是一位法语口语老师，学生是在法国读书、实习的中国学生。他刚对着话筒说了一段法语，浏览器把声音听写成了文字。

规矩：
- 听写会丢标点、偶尔听错同音词：先按意思把它断成句子、补上标点；明显是听写造成的（同音、连读）不算他的错。
- 只看语法、搭配、用词和地道程度；口语里正常的省略（不说 ne、用 on）不算错。
- 说明一律用中文，短；法语例句保持法语。"""

ROUND1 = """这是第 1 遍。只告诉他哪几句有错、错在哪一类，**不给改法、不说正确写法、不提示该换成什么词**，让他自己整段再说一遍。
kind 只写 2–6 个字的中文类别（如「阴阳性」「动词变位」「介词」「易混词」「固定说法」），一句有几类用「、」隔开；不写 slug、不加解释。没错的句子 kind 留空。
note 用一两句中文鼓励他，并提醒第二遍重点留意哪一类。"""

ROUND2 = """这是第 2 遍（第 1 遍的听写和你当时指出的问题附在下面）。这次完整纠错：
- naturel：把他这一遍要表达的意思，用年轻法国人平时的口语说一遍。
- fautes：这一遍里还有的错，每条 faux（他说的那几个词）、correct（改法）、pourquoi（一句中文为什么）、regle（规则 slug，优先从给你的规则表里挑；没有合适的就自己起一个小写连字符的 slug）。
- bravo：一两句中文，说哪条本周重点规则这次用对了，或者第二遍改对了什么。"""

S1 = {"type": "object", "additionalProperties": False, "required": ["sentences", "note"], "properties": {
    "sentences": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["text", "wrong", "kind"],
                                              "properties": {"text": {"type": "string"}, "wrong": {"type": "boolean"}, "kind": {"type": "string"}}}},
    "note": {"type": "string"}}}
S2 = {"type": "object", "additionalProperties": False, "required": ["naturel", "fautes", "bravo"], "properties": {
    "naturel": {"type": "string"},
    "fautes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["faux", "correct", "pourquoi", "regle"],
                                           "properties": {k: {"type": "string"} for k in ("faux", "correct", "pourquoi", "regle")}}},
    "bravo": {"type": "string"}}}


def _words(text: str) -> int:
    return len(text.split())


def _prompt(cfg, scene: dict, focus: list[dict], text: str, first: dict | None) -> str:
    rules = french.rule_names(cfg)
    parts = [f"【今天的场景】{scene.get('fr', '')}（{scene.get('zh', '')}）",
             "【本周重点规则】" + "；".join(f"{f['regle']}（{f['fr']} / {f['zh']}）" for f in focus)]
    if rules:
        parts.append("【规则表 slug】" + "、".join(rules))
    if first:
        parts += ["【第 1 遍的听写】", first.get("text", ""),
                  "【第 1 遍你指出的问题】", *(f"- {s['text']}（{s['kind']}）" for s in first.get("sentences", []) if s.get("wrong"))]
    parts += [f"【这一遍的听写】", text]
    return "\n".join(parts)


def _log_fautes(cfg, text: str, out: dict) -> bool:
    """第二遍还错的经 fr-log.cjs 记进纠错本（和 Claude Code 里纠错走同一个写法）。没配知识库（测试）或没有 node 就不记。"""
    node = shutil.which("node")
    if not (cfg.vault_dir and node and FR_LOG.exists() and out["fautes"]):
        return False
    fdir = Path(cfg.vault_dir) / "07-个人档案" / "法语"
    env = {**os.environ, "FR_DATA_DIR": str(Path(cfg.db_path).parent), "FR_LOG_PATH": str(fdir / "法语纠错本.md"),
           "FR_RULES_PATH": str(fdir / "法语规则表.md"), "FR_EXPR_PATH": str(fdir / "法语表达本.md")}
    msg = {"original": text, "naturel": out["naturel"], "fautes": out["fautes"], "tr": {}}
    try:
        r = subprocess.run([node, str(FR_LOG)], input=json.dumps(msg, ensure_ascii=False), text=True, encoding="utf-8",
                           env=env, capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def _record(cfg, today: date, words: int) -> None:
    with open(Path(cfg.db_path).with_name("french-words.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": today.isoformat(), "words": words}) + "\n")


def coach(cfg, today: date, text: str, rnd: int, scene: dict, focus: list[dict], first: dict | None = None, client=None) -> dict:
    text = " ".join(text.split())
    if not text:
        raise ValueError("没听到内容")
    try:
        if client is None:
            key = chat._key()
            if not key:
                return {"ok": False, "why": "还没设置 ANTHROPIC_API_KEY"}
            client = anthropic.Anthropic(api_key=key)
        msg = client.beta.messages.create(
            model=chat.MODEL, max_tokens=4000, system=SYSTEM + "\n\n" + (ROUND1 if rnd == 1 else ROUND2),
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": S1 if rnd == 1 else S2}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": _prompt(cfg, scene, focus, text, first)}],
        )
    except anthropic.APIError:
        return {"ok": False, "why": "AI 老师这会儿连不上"}
    raw = "".join(b.text for b in msg.content if b.type == "text")
    if msg.stop_reason != "end_turn" or not raw:
        return {"ok": False, "why": "AI 老师没答上来"}
    try:
        out = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "why": "AI 老师没答上来"}
    words = _words(text)
    _record(cfg, today, words)
    if rnd == 2:
        out["logged"] = _log_fautes(cfg, text, out)
        with closing(log.connect(log.path_for(cfg))) as db:
            log.add(db, "done", TITLE, today, source="web")
    return {"ok": True, "round": rnd, "text": text, "words": words, **out}
