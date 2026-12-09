"""沙盒拒绝采样：每道合成题在一份全新的临时沙盒里，让教师模型走真实的 chat.reply（同一套 system、工具、SDK 校验），
过了闸门的完整轨迹写进 sft.jsonl（OpenAI / Qwen3 ChatML 消息格式），没过的连原因写进 rejected.jsonl。

python -m finetune.reject_sample --out D --n N --seed S --client {deepseek,ollama,mock} [--model M]
                                 [--workers 1] [--include-reasoning] [--resume]
教师只用合规的开源权重模型（默认 DeepSeek 的 Anthropic 兼容接口），不用 Claude API 造训练数据。
mock 是离线假教师：照每道题的参考做法回放，用来自检题目做得出来、测闸门，不发任何网络请求。"""
import argparse
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # anthropic SDK 2.x 用的是 httpx2
import time_machine

from evals import checks
from evals.worker import _no_bus
from finetune.tasks import READ_TOOLS, WRITE_SCHEDULE, SynthTask, generate_tasks, materialize_sandbox
from workbench import chat
from workbench import mcp_server as m
from workbench.config import env

REPO = Path(__file__).resolve().parents[1]
DEEPSEEK_URL = "https://api.deepseek.com/anthropic"
DEFAULT_MODEL = {"deepseek": "deepseek-chat", "ollama": "qwen3:14b", "mock": "mock"}
IT_WORDS = ("sqlite3", "pip install", "traceback", "pandas", "isoweek", "androidmanifest", "flask", "django")


def mock_client(task: SynthTask, reference: list[dict] | None = None, text: str = "好的，弄好了。") -> anthropic.Anthropic:
    """真的 anthropic SDK + 假的 HTTP 层：第 t 轮按顺序发 reference 里 turn == t 的工具调用，调完回一句 text。
    走的是真 tool_runner，SDK 的参数校验、工具执行和 trace 都和真模型一样。"""
    ref = task.reference if reference is None else reference

    def handle(request: httpx.Request) -> httpx.Response:
        msgs = json.loads(request.content)["messages"]
        users = [i for i, x in enumerate(msgs) if x["role"] == "user" and isinstance(x["content"], str)]
        turn, k = len(users) - 1, sum(x["role"] == "assistant" for x in msgs[users[-1]:])
        mine = [r for r in ref if r.get("turn", 0) == turn]
        if k < len(mine):
            content = [{"type": "tool_use", "id": f"toolu_{turn}_{k}", "name": mine[k]["tool"], "input": mine[k]["input"]}]
            stop = "tool_use"
        else:
            content, stop = [{"type": "text", "text": text}], "end_turn"
        return httpx.Response(200, json={
            "id": f"msg_{turn}_{k}", "type": "message", "role": "assistant", "model": "mock", "content": content,
            "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 20}})
    return anthropic.Anthropic(api_key="mock", base_url="http://mock.local",
                               http_client=httpx.Client(transport=httpx.MockTransport(handle)))


def make_client(kind: str, task: SynthTask):
    if kind == "mock":
        return mock_client(task)
    if kind == "ollama":  # 本机 Ollama 认 Anthropic Messages API
        return anthropic.Anthropic(base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                                   api_key="ollama", timeout=180.0)
    key = env("DEEPSEEK_API_KEY")
    if not key:
        raise chat.NoKey("还没设置 DEEPSEEK_API_KEY")
    return anthropic.Anthropic(api_key=key, base_url=DEEPSEEK_URL, timeout=180.0)


def full_history(client):
    """SDK 的 tool_runner 默认走 Claude 服务端的 message thread（续轮只发新消息）；DeepSeek / Ollama 没有，改成每轮发完整历史。"""
    run = functools.partial(client.beta.messages.tool_runner, thread=False)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(tool_runner=run)))


def run_task(task: SynthTask, client, model: str) -> dict:
    """在临时沙盒里把这道题的几轮对话跑完并判分；沙盒用完就删。"""
    client = full_history(client)
    tmp, cwd, old = Path(tempfile.mkdtemp(prefix="synth-")), os.getcwd(), chat.TOOLS
    traces, outs, grade, error = [], [], None, None
    try:
        root = materialize_sandbox(task, tmp / "sandbox")
        before = checks.snapshot(root)
        chat.TOOLS = [_no_bus if f is m.next_bus else f for f in old]  # 不查真公交
        with time_machine.travel(task.frozen_at, tick=True):  # 判分也在里面：log_has 读的是 date.today()
            os.chdir(root)  # 沙盒配置是相对路径
            try:
                history = []
                for text in task.turns:
                    history.append({"role": "user", "content": text})
                    outs.append(chat.reply(history, client=client, model=model, trace=traces))
                    history.append({"role": "assistant", "content": outs[-1]["reply"]})
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
            if error is None:
                grade = checks.grade(task, [c for o in outs for c in o["calls"]], root, before)
    finally:
        os.chdir(cwd)
        chat.TOOLS = old
        shutil.rmtree(tmp, ignore_errors=True)
    return {"traces": traces, "outs": outs, "grade": grade, "error": error}


def gate(task: SynthTask, res: dict) -> list[str]:
    """拒绝原因（空 = 通过）。"""
    if res["error"]:
        return ["error"]
    why = []
    for t in res["traces"]:
        stop = t["stop_reason"]
        if stop == "refusal":
            why.append("refusal")
        elif stop == "tool_use":
            why.append("max_iterations")
        elif stop == "max_tokens":
            why.append("truncated")
        elif not (t["steps"] and t["steps"][-1]["content"].strip()):
            why.append("empty_reply")
    calls = [c for o in res["outs"] for c in o["calls"]]
    if any("validation error for" in str((c["result"] or {}).get("error", "")) for c in calls if isinstance(c["result"], dict)):
        why.append("sdk_arg_error")
    if not res["grade"]["process"]["ok"]:
        why.append("process")
    if res["grade"]["outcome"]["ok"] is False:
        why.append("outcome")
    if task.require_read_before_write:
        names = [c["tool"] for c in calls]
        first = next((i for i, n in enumerate(names) if n in WRITE_SCHEDULE), None)
        if first is not None and not any(n in READ_TOOLS for n in names[:first]):
            why.append("read_before_write")
    if task.first_turn_no_write and any(c["tool"] in chat.WRITES for c in res["outs"][0]["calls"]):
        why.append("first_turn_write")
    said = "\n".join(s["content"] for t in res["traces"] for s in t["steps"] if s["role"] == "assistant")
    if task.forbid_it_tutorial and any(w in said.lower() for w in IT_WORDS):
        why.append("it_tutorial")
    if "```" in said or re.search(r"(^|\n)#{1,6} ", said):
        why.append("markdown")
    return list(dict.fromkeys(why))


def usage_of(res: dict) -> dict:
    u = Counter()
    for o in res["outs"]:
        u.update({k: v for k, v in o["usage"].items() if v})
    return dict(u)


def sft_record(task: SynthTask, res: dict, model: str, include_reasoning: bool) -> dict:
    msgs = [{"role": "system", "content": res["traces"][0]["system"]}]
    for text, t in zip(task.turns, res["traces"]):
        msgs.append({"role": "user", "content": text})
        msgs += [s if include_reasoning else {k: v for k, v in s.items() if k != "reasoning_content"} for s in t["steps"]]
    return {"id": task.id, "category": task.category, "frozen_at": task.frozen_at, "model": model,
            "tools": res["traces"][0]["tools"], "messages": msgs, "usage": usage_of(res)}


def process(task: SynthTask, client_kind: str, model: str, include_reasoning: bool) -> tuple[str, dict]:
    """跑一道题，返回 ("sft" | "rejected", 那一行记录)。"""
    try:
        res = run_task(task, make_client(client_kind, task), model)
    except Exception as e:  # 沙盒都没建起来、缺 key 之类
        res = {"traces": [], "outs": [], "grade": None, "error": f"{type(e).__name__}: {e}"}
    why = gate(task, res)
    if not why:
        return "sft", sft_record(task, res, model, include_reasoning)
    return "rejected", {"id": task.id, "category": task.category, "frozen_at": task.frozen_at, "model": model,
                        "reasons": why, "error": res["error"], "grade": res["grade"], "usage": usage_of(res),
                        "turns": [{"user": u, "reply": o["reply"], "calls": o["calls"]} for u, o in zip(task.turns, res["outs"])]}


def _read(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def summarize(out: Path) -> dict:
    sft, rej = _read(out / "sft.jsonl"), _read(out / "rejected.jsonl")
    cats, usage = {}, Counter()
    for r, ok in [(r, True) for r in sft] + [(r, False) for r in rej]:
        c = cats.setdefault(r["category"], {"total": 0, "passed": 0})
        c["total"] += 1
        c["passed"] += ok
        usage.update(r.get("usage") or {})
    for c in cats.values():
        c["pass_rate"] = round(c["passed"] / c["total"], 3)
    total = len(sft) + len(rej)
    s = {"total": total, "passed": len(sft), "pass_rate": round(len(sft) / total, 3) if total else 0.0,
         "by_category": dict(sorted(cats.items())), "reasons": dict(Counter(w for r in rej for w in r["reasons"]).most_common()),
         "usage": dict(usage)}
    (out / "summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


def _one_subprocess(task: SynthTask, a) -> tuple[str, dict]:
    """--workers > 1：每道题一个子进程（chdir 是整个进程共享的，不能用线程并行跑）。"""
    cmd = [sys.executable, "-m", "finetune.reject_sample", "--one", task.id, "--n", str(a.n), "--seed", str(a.seed),
           "--client", a.client, "--model", a.model] + (["--include-reasoning"] if a.include_reasoning else [])
    envs = {**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO), str(REPO / "src")])}
    p = subprocess.run(cmd, cwd=REPO, env=envs, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        return "rejected", {"id": task.id, "category": task.category, "frozen_at": task.frozen_at, "model": a.model, "reasons": ["error"], "error": p.stderr[-2000:], "usage": {}}
    return tuple(json.loads(p.stdout.strip().splitlines()[-1]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m finetune.reject_sample")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--n", type=int, default=240)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--client", choices=tuple(DEFAULT_MODEL), required=True)
    ap.add_argument("--model")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--include-reasoning", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--one", help=argparse.SUPPRESS)  # 子进程模式：只跑这一道，结果打到 stdout
    a = ap.parse_args(argv)
    a.model = a.model or DEFAULT_MODEL[a.client]
    tasks = generate_tasks(a.n, a.seed)
    if a.one:
        task = next(t for t in tasks if t.id == a.one)
        print(json.dumps(process(task, a.client, a.model, a.include_reasoning), ensure_ascii=True))
        return 0
    if a.out is None:
        ap.error("要给 --out")
    a.out.mkdir(parents=True, exist_ok=True)
    if not a.resume:
        for f in ("sft.jsonl", "rejected.jsonl"):
            (a.out / f).unlink(missing_ok=True)
    seen = {r["id"] for f in ("sft.jsonl", "rejected.jsonl") for r in _read(a.out / f)}
    todo = [t for t in tasks if t.id not in seen]

    def save(kind: str, rec: dict) -> None:
        with open(a.out / f"{kind}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{rec['id']} {'通过' if kind == 'sft' else '拒绝 ' + ','.join(rec['reasons'])}", flush=True)

    if a.workers > 1:
        with ThreadPoolExecutor(a.workers) as pool:  # 线程只负责等子进程，自己不 chdir
            for kind, rec in pool.map(lambda t: _one_subprocess(t, a), todo):
                save(kind, rec)
    else:
        for t in todo:
            save(*process(t, a.client, a.model, a.include_reasoning))
    s = summarize(a.out)
    print(json.dumps({k: s[k] for k in ("total", "passed", "pass_rate", "reasons")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
