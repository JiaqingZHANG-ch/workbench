"""子进程入口：python -m evals.worker <case.toml> <record.json> --client {noop,reference,real,ollama} [--model M]
cwd 必须是沙盒。退出码 0：记录写好了（判分在记录里）；2：配置路径落在沙盒外，没跑。"""
import argparse
import functools
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import anthropic
import time_machine

from evals import cases, checks, sandbox
from workbench import chat
from workbench import mcp_server as m


@functools.wraps(m.next_bus)  # 同名同参数，模型看到的工具说明不变
def _no_bus(**kw):
    return {"error": "评测里不查公交"}


class _Fake:
    """假 Claude：和 SDK 的 beta.messages.tool_runner 一样能迭代、能 until_done()。
    reference=None 是 noop；否则第 i 轮按顺序调 reference 里 turn == i 的工具（不写 turn 算第 0 轮）。"""

    def __init__(self, reference=None):
        self.steps, self.turn = list(reference or []), 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(tool_runner=self.runner))

    def runner(self, **kw):
        tools = {t.name: t for t in kw["tools"]}
        for step in self.steps:
            if step.get("turn", 0) == self.turn:
                tools[step["tool"]].call(step.get("input", {}))
        self.turn += 1
        msg = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="（假回复）")],
                              usage=None, model=kw["model"])

        class Run:
            def __iter__(self):
                yield msg

            def until_done(self):
                return msg
        return Run()


def _client(kind: str, case):
    if kind == "noop":
        return _Fake()
    if kind == "reference":
        return _Fake(case.reference)
    if kind == "ollama":  # 本机 Ollama 认 Anthropic Messages API，不花钱、不要 key
        c = anthropic.Anthropic(base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                                api_key="ollama", timeout=180.0)
        # SDK 默认走 Claude 服务端会话线程（续轮只发新消息 + thread_id），Ollama 没有，会丢掉前面的提问；改成每轮发完整历史
        c.beta.messages.tool_runner = functools.partial(c.beta.messages.tool_runner, thread=False)
        return c
    key = chat._key()
    if not key:
        raise chat.NoKey("还没设置 ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=key)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.worker")
    ap.add_argument("case")
    ap.add_argument("record")
    ap.add_argument("--client", choices=("noop", "reference", "real", "ollama"), required=True)
    ap.add_argument("--model", default=chat.MODEL)
    a = ap.parse_args(argv)
    root = Path.cwd()
    try:
        sandbox.check(root)
    except RuntimeError as e:
        print(f"沙盒检查没过：{e}", file=sys.stderr)
        return 2
    case = cases.load(Path(a.case))
    before = checks.snapshot(root)
    turns, grade, error = [], None, None
    old = chat.TOOLS
    chat.TOOLS = [_no_bus if f is m.next_bus else f for f in old]
    try:
        with time_machine.travel(case.frozen_at, tick=True):  # 判分也在里面：log_has 读的是 date.today()
            try:
                client, history = _client(a.client, case), []
                for text in case.turns:
                    history.append({"role": "user", "content": text})
                    t0 = time.monotonic()
                    out = chat.reply(history, client=client, model=a.model)
                    turns.append({"user": text, "reply": out["reply"], "calls": out["calls"], "usage": out["usage"],
                                  "models": out["models"], "seconds": round(time.monotonic() - t0, 3)})
                    history.append({"role": "assistant", "content": out["reply"]})
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
            if error is None:
                grade = checks.grade(case, [c for t in turns for c in t["calls"]], root, before)
    finally:
        chat.TOOLS = old  # 测试在同一个进程里调 main，不换回来会串到别的测试
    rec = {"id": case.id, "client": a.client, "model": a.model, "turns": turns, "grade": grade, "error": error}
    Path(a.record).write_text(json.dumps(rec, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
