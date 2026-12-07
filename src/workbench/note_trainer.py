"""课程笔记 S-F-R-I-D 互动实训引擎（2026-12-02）：
围绕任意一篇复习笔记，生成并批改三类高认知负荷练习：
- faded：渐隐推演题（Sweller Worked→Faded，给出第1步示范，后半截由学生独立推导）
- exam：法国大学考官闭卷抽查（法语题干+中文说明，要求写出因果推导与可上卷面的法语表达）
- interleave：跨章混考变式题（Rohrer 交错练习，混合同课程其他章节，不提示该用哪种方法）"""
import json
from pathlib import Path
from typing import Literal

from workbench import chat, notes
from workbench.config import load_config

Mode = Literal["faded", "exam", "interleave"]

GEN_SYSTEM = """你是法国大学课程的严格导师，擅长认知科学 S-F-R-I-D 高效训练。
你要根据提供的课程笔记原文，出一道高质量、不能靠常识蒙对的实战训练题。

严格规矩：
- 只基于笔记里真实出现的公式、定理、算法与考点出题，绝不编造课程外不存在的结论。
- 区分三种模式：
  - faded（渐隐推演）：给出具体数字/小图/代码片段，先示范第 1 步怎么列式或起手（放进 setup），把最关键的中间推导与最终结论留给学生自己补全（放进 task）。
  - exam（法语考官抽查）：出一道法国大学笔试风格的真实大题或简答题，question_fr 用地道考试法语，task 用简洁中文点出需要回答的核心维度。
  - interleave（跨章混考）：结合本课和其他章节目录，出一道「不提示属于哪章/用哪条定理」的综合判别与计算/推导题，逼学生先识别该用什么方法再作答。
- rubric 给 2–4 条明确可判定得分点（中文）。
- model_answer 给清晰中文推导 + 可直接写上法语考卷的标准法语答案（不要太长，3–5 句法语即可）。"""

GEN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "question_fr", "setup", "task", "hint", "rubric", "model_answer"],
    "properties": {
        "title": {"type": "string"},
        "question_fr": {"type": "string"},
        "setup": {"type": "string"},
        "task": {"type": "string"},
        "hint": {"type": "string"},
        "rubric": {"type": "array", "items": {"type": "string"}},
        "model_answer": {"type": "string"},
    },
}

GRADE_SYSTEM = """你是法国大学课程严格但不傲慢的考官。学生刚完成了一道基于本课的渐隐推演 / 闭卷抽查 / 跨章混考题。

规矩：
- 不要迎合、不打圆场；只写空泛概念或漏掉关键公式条件/步骤的不算通过。
- 严格逐条对照 rubric：答到位的进 hits，漏掉或算错/判错的进 misses。
- 全部核心得分点到位才 passed=true；只要有计算错、方法判错或漏掉关键条件就是 passed=false。
- critique 用 2–4 句简短中文直接点出对在哪、错在哪一步。
- followup：若未通过，提 1 个最精准的追问逼学生补齐缺口；若通过，提 1 个小变式思考题。
- french_polish：把学生要表达的核心答案润色成 2–4 句可直接写上法国考试卷面的标准法语。"""

GRADE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["passed", "hits", "misses", "critique", "followup", "french_polish"],
    "properties": {
        "passed": {"type": "boolean"},
        "hits": {"type": "array", "items": {"type": "string"}},
        "misses": {"type": "array", "items": {"type": "string"}},
        "critique": {"type": "string"},
        "followup": {"type": "string"},
        "french_polish": {"type": "string"},
    },
}


def _siblings(cfg, course: str | None, current_name: str) -> list[str]:
    if not course or not cfg.courses_dir:
        return []
    cdir = Path(cfg.courses_dir) / course
    if not cdir.is_dir():
        return []
    names = sorted(p.stem for p in cdir.rglob("*.md") if p.stem != current_name and "复习进度" not in p.stem and "没懂的问题" not in p.stem)
    return names[:20]


def _call(system: str, schema: dict, content: str, client=None) -> dict:
    out, why = chat.structured(system, content, schema, "AI 考官", client=client)
    return {"ok": False, "why": why} if out is None else {"ok": True, **out}


def generate(name: str, mode: Mode, cfg=None, client=None) -> dict:
    cfg = cfg or load_config()
    note = notes.read_note(cfg, name)
    if not note:
        raise FileNotFoundError(name)
    parts = [
        f"【模式】{mode}",
        f"【课程】{note.get('course') or '课程笔记'}",
        f"【当前笔记】{note['name']}",
    ]
    if mode == "interleave":
        sibs = _siblings(cfg, note.get("course"), note["name"])
        if sibs:
            parts.append("【同课程其他章节目录（可挑 1–2 个相关概念做跨章混淆/辨析，不要在题干里透露章节名）】\n" + "\n".join(f"- {s}" for s in sibs))
    parts.append("【当前笔记正文（截断至 8000 字）】\n" + note["text"][:8000])
    return _call(GEN_SYSTEM + chat.about(cfg), GEN_SCHEMA, "\n\n".join(parts), client=client)


def grade(name: str, mode: Mode, problem: dict, answer: str, history: list[dict] | None = None, cfg=None, client=None) -> dict:
    cfg = cfg or load_config()
    note = notes.read_note(cfg, name)
    if not note:
        raise FileNotFoundError(name)
    ans = " ".join(answer.split())
    if not ans:
        raise ValueError("先写下你的回答再提交")
    parts = [
        f"【模式】{mode} · 【笔记】{note['name']}",
        f"【法语题干】{problem.get('question_fr', '')}",
        f"【前置/示范】{problem.get('setup', '')}",
        f"【学生任务】{problem.get('task', '')}",
        "【评分标准 rubric】\n" + "\n".join(f"- {r}" for r in problem.get("rubric", [])),
        f"【参考解答（仅供考官对照）】\n{problem.get('model_answer', '')}",
    ]
    if history:
        parts.append("【前几轮交锋】\n" + "\n".join(
            f"学生：{str(h.get('answer', ''))[:500]}\n考官：{str(h.get('critique', ''))[:400]}"
            for h in history[-3:]
        ))
    parts.append(f"【学生本轮回答】\n{ans[:3000]}")
    res = _call(GRADE_SYSTEM + chat.about(cfg), GRADE_SCHEMA, "\n\n".join(parts), client=client)
    if res.get("ok"):
        res["model_answer"] = problem.get("model_answer", "")
    return res
