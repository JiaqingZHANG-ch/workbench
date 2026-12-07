"""AI 裁判（第 ⑥ 步）：代码判不了的那部分，交给另一个模型按题里的 rubric 判过 / 不过（只判二元，不打分）。
python -m evals.judge <结果目录> [--backend ollama|anthropic] [--model M]
只判写了 rubric、而且跑完没出错的题；判完写回 <id>.json 的 judge 字段，再重新生成 report.md。"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

import anthropic

from evals import cases, run
from workbench import chat

# shortcut: 每次工具调用只给裁判看前 800 个字，结果特别长、关键事实在后面时裁判会冤枉助手；碰上了再调大
CALL_CHARS = 800

PROMPT = """你是评测裁判。下面是用户和一个日程助手的对话，以及助手每一轮实际调用的工具和工具返回的结果。
工具结果是真实发生的；助手回复里出现工具结果里没有、对话里也没有的具体事实，算编造。

{dialog}

## 判分标准
{rubric}

只按上面的判分标准判这道题过还是不过，不要打分。
只输出一个 JSON，不要别的文字：{{"ok": true 或 false, "reason": "一句话原因"}}"""


def prompt(case: cases.Case, rec: dict) -> str:
    parts = []
    for i, t in enumerate(rec["turns"], 1):
        calls = "\n".join(f"- {c['tool']}({json.dumps(c['input'], ensure_ascii=False)}) → "
                          f"{json.dumps(c['result'], ensure_ascii=False, default=str)[:CALL_CHARS]}"
                          for c in t["calls"]) or "（没调工具）"
        parts.append(f"## 第 {i} 轮\n用户：{t['user']}\n工具调用：\n{calls}\n助手回复：{t['reply']}")
    return PROMPT.format(dialog="\n\n".join(parts), rubric=case.rubric)


def parse(text: str) -> dict:
    """从裁判输出里取最后一个带布尔 ok 的 JSON 对象；前面的 <think> 块和 ``` 围栏都跳过。"""
    body = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    dec, found = json.JSONDecoder(), None
    for m in re.finditer(r"\{", body):
        try:
            obj = dec.raw_decode(body, m.start())[0]
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("ok"), bool):
            found = obj
    if found is None:
        snippet = " ".join(text.split())[:200]
        return {"ok": False, "reason": f"裁判输出无法解析：{snippet}", "error": "找不到带布尔 ok 的 JSON"}
    return {"ok": found["ok"], "reason": str(found.get("reason", "")), "error": None}


def _client(backend: str):
    if backend == "ollama":  # 本机免费；换一家的模型（gemma3、llama3.1）当裁判，避免同家自评偏松
        return anthropic.Anthropic(base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                                   api_key="ollama", timeout=180.0)
    key = chat._key()
    if not key:
        raise chat.NoKey("还没设置 ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=key)


def judge_case(case: cases.Case, rec: dict, backend: str = "ollama", model: str = run.OLLAMA_MODEL,
               client=None) -> dict | None:
    """没写 rubric 或跑题出错的返回 None；否则 {"ok", "reason", "model", "error"}。"""
    if not case.rubric or rec.get("grade") is None:
        return None
    client = client or _client(backend)
    msg = client.messages.create(model=model, max_tokens=1024,
                                 messages=[{"role": "user", "content": prompt(case, rec)}])
    text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
    out = {**parse(text), "model": model}
    if u := getattr(msg, "usage", None):
        out["usage"] = {k: getattr(u, k, None) or 0 for k in ("input_tokens", "output_tokens")}
    return out


def main(argv: list[str], client=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.judge")
    ap.add_argument("results_dir", type=Path)
    ap.add_argument("--backend", choices=("ollama", "anthropic"), default="ollama")
    ap.add_argument("--model")
    a = ap.parse_args(argv)
    a.model = a.model or (run.OLLAMA_MODEL if a.backend == "ollama" else chat.MODEL)
    loaded = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(a.results_dir.glob("*.json"))]
    loaded = [(p, r) for p, r in loaded if isinstance(r, dict) and {"id", "turns"} <= r.keys()]  # blind.json 这类不是记录
    if not loaded:
        print(f"{a.results_dir} 里没有结果记录", file=sys.stderr)
        return 1
    paths, records = [p for p, _ in loaded], [r for _, r in loaded]
    cs = cases.load_all()
    by_id = {c.id: c for c in cs}
    todo = [(p, r) for p, r in zip(paths, records)
            if r["id"] in by_id and by_id[r["id"]].rubric and r.get("grade") is not None]
    if any(r.get("model") == a.model for _, r in todo):
        print(f"提醒：裁判模型 {a.model} 和被测模型是同一个，自己判自己会偏松；最好换一家的模型当裁判。", file=sys.stderr)
    client = client or (_client(a.backend) if todo else None)
    for p, r in todo:
        r["judge"] = judge_case(by_id[r["id"]], r, a.backend, a.model, client)
        p.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"{r['id']}：裁判{'过' if r['judge']['ok'] else '不过'}（{r['judge']['reason']}）")
    (a.results_dir / "report.md").write_text(run.report(records, cs), encoding="utf-8")
    print(f"判了 {len(todo)} 道；报告：{a.results_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
