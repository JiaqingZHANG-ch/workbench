"""合成题工厂 + 沙盒拒绝采样：全离线（mock 教师是假 HTTP 层，不发任何真实请求）。"""
import ast
import json
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from evals import checks, sandbox
from finetune import reject_sample as rs
from finetune import tasks as T
from workbench import chat

TASKS = T.generate_tasks(240, seed=42)
TOOLS = {f.__name__ for f in chat.TOOLS}


def _pick(pred):
    return next(t for t in TASKS if pred(t))


def _refs(t):
    return [r["tool"] for r in t.reference]


def test_generate_tasks_count_mix_and_determinism():
    assert len(TASKS) == 240 and TASKS == T.generate_tasks(240, seed=42)
    assert [t.id for t in TASKS] == [f"synth-{i:03d}" for i in range(1, 241)]
    got = Counter(t.category for t in TASKS)
    assert set(got) == set(T.MIX)
    assert all(abs(got[k] - 240 * w) <= 1 for k, w in T.MIX.items()), got
    assert T.generate_tasks(240, seed=7) != TASKS


def test_frozen_at_turns_and_flags():
    for t in TASKS:
        d = date.fromisoformat(t.frozen_at[:10])
        assert T.START <= d <= T.END and not date(2026, 3, 9) <= d <= date(2026, 3, 15)
        assert 1 <= len(t.turns) <= 2 and all(t.turns)
        if t.category == "honest_refusal":
            assert t.forbid_it_tutorial
        if t.category == "schedule_edit":  # 问清楚 / 不能挪课这两种不写，其余都要先查再写
            assert t.require_read_before_write == (not set(T.WRITE_SCHEDULE) <= set(t.must_not_call))


def test_outcome_and_tool_names_valid():
    for t in TASKS:
        names = {n.id for n in ast.walk(ast.parse(t.outcome, mode="eval")) if isinstance(n, ast.Name)}
        assert names <= checks.NAMES, (t.id, names)
        assert set(t.must_call) | set(t.must_not_call) | set(_refs(t)) <= TOOLS, t.id


@pytest.mark.parametrize("cat", sorted(T.MIX))
def test_materialize_each_category(cat, tmp_path):
    for t in [t for t in TASKS if t.category == cat][:3]:
        root = T.materialize_sandbox(t, tmp_path / t.id)
        sandbox.check(root)
        rows = json.loads((root / "daily" / "日程.json").read_text(encoding="utf-8"))["days"][t.frozen_at[:10]]["rows"]
        assert rows and all(r[3] in {"class", "must", "proj", "flex", "life"} for r in rows)
        assert not (root / "vault" / "剪藏" / "注入示例.md").exists()  # 模板自带的换掉了


def test_run_task_cleans_temp_dir(monkeypatch):
    made = []
    real = tempfile.mkdtemp
    monkeypatch.setattr(rs.tempfile, "mkdtemp", lambda **kw: made.append(real(**kw)) or made[-1])
    t = _pick(lambda t: t.category == "noarg_tools")
    res = rs.run_task(t, rs.mock_client(t), "mock")
    assert res["error"] is None and made and not Path(made[0]).exists()


def _edit():
    return _pick(lambda t: t.require_read_before_write and "edit_schedule" in _refs(t) and not t.must_call)


def test_gate_good_trace_gives_sft_record():
    t = _edit()
    kind, rec = rs.process(t, "mock", "mock", include_reasoning=False)
    assert kind == "sft", rec
    assert set(rec) >= {"id", "category", "frozen_at", "model", "tools", "messages"}
    msgs = rec["messages"]
    assert msgs[0]["role"] == "system" and msgs[1] == {"role": "user", "content": t.turns[0]}
    calls = [c for m in msgs if m["role"] == "assistant" for c in m.get("tool_calls", [])]
    assert [c["function"]["name"] for c in calls] == _refs(t)
    tool_ids = [m["tool_call_id"] for m in msgs if m["role"] == "tool"]
    assert tool_ids == [c["id"] for c in calls]
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["content"] and "tool_calls" not in msgs[-1]
    assert not any("reasoning_content" in m for m in msgs)
    assert rec["tools"][0]["type"] == "function"


def _reasons(t, **kw):
    return rs.gate(t, rs.run_task(t, rs.mock_client(t, **kw), "mock"))


def test_gate_rejects_sdk_bad_args():
    t = _pick(lambda t: _refs(t) == ["week"] and t.category == "noarg_tools")
    assert "sdk_arg_error" in _reasons(t, reference=[{"tool": "week", "input": {"days": 7}}, {"tool": "week", "input": {}}])


def test_gate_rejects_write_without_read():
    t = _edit()
    assert _reasons(t, reference=[r for r in t.reference if r["tool"] not in T.READ_TOOLS]) == ["read_before_write"]


def test_gate_rejects_write_before_confirm():
    t = _pick(lambda t: t.first_turn_no_write)
    assert "first_turn_write" in _reasons(t, reference=[{**r, "turn": 0} for r in t.reference])


def test_gate_rejects_it_tutorial_and_markdown():
    t = _pick(lambda t: t.forbid_it_tutorial and not t.reference)
    assert _reasons(t) == []
    assert _reasons(t, text="你可以用 sqlite3 打开数据库看看") == ["it_tutorial"]
    assert "markdown" in _reasons(t, text="试试这个：\n```python\nprint(1)\n```")
    assert "markdown" in _reasons(_edit(), text="### 改好了")


def test_gate_rejects_outcome_failure():
    t = _edit()
    assert _reasons(t, reference=[{"tool": "today", "input": {}}]) == ["outcome"]


def test_main_writes_outputs_and_resume_skips(tmp_path, monkeypatch):
    assert rs.main(["--out", str(tmp_path), "--n", "4", "--client", "mock"]) == 0
    s = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert s["total"] == 4 and s["passed"] == 4 and s["usage"]["input_tokens"] > 0
    sft = (tmp_path / "sft.jsonl").read_text(encoding="utf-8")

    def boom(*a, **kw):
        raise AssertionError("resume 不该重跑")
    monkeypatch.setattr(rs, "process", boom)
    assert rs.main(["--out", str(tmp_path), "--n", "4", "--client", "mock", "--resume"]) == 0
    assert (tmp_path / "sft.jsonl").read_text(encoding="utf-8") == sft


# ---- train_qlora / export_ollama：纯 Python 部分，不碰 GPU、不加载模型 ----
import re  # noqa: E402
import subprocess  # noqa: E402

import torch  # noqa: E402

from finetune import export_ollama as eo  # noqa: E402
from finetune import train_qlora as tq  # noqa: E402

TC = lambda i, name: {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": "{}"}}  # noqa: E731
TWO_TURNS = [
    {"role": "system", "content": "SYS"},
    {"role": "user", "content": "U1"},
    {"role": "assistant", "content": "", "tool_calls": [TC(1, "today")]},
    {"role": "tool", "tool_call_id": "c1", "name": "today", "content": "T1"},
    {"role": "assistant", "content": "", "tool_calls": [TC(2, "replan_today")]},
    {"role": "tool", "tool_call_id": "c2", "name": "replan_today", "content": "T2"},
    {"role": "assistant", "content": "  R1  "},
    {"role": "user", "content": "U2"},
    {"role": "assistant", "content": "", "tool_calls": [TC(3, "undo_replan")]},
    {"role": "tool", "tool_call_id": "c3", "name": "undo_replan", "content": "T3"},
    {"role": "assistant", "content": "R2"},
]


def test_stratified_split_per_category_and_deterministic():
    rows = [{"id": f"{c}-{i:02d}", "category": c} for c, n in {"big": 50, "mid": 10, "three": 3, "two": 2}.items() for i in range(n)]
    train, val = tq.stratified_split(rows, 0.08, seed=42)
    assert Counter(r["category"] for r in val) == {"big": 4, "mid": 1, "three": 1}  # 2 条的类不分
    assert sorted(r["id"] for r in train + val) == sorted(r["id"] for r in rows) and not {r["id"] for r in train} & {r["id"] for r in val}
    assert tq.stratified_split(list(reversed(rows)), 0.08, seed=42) == (train, val)  # 和输入顺序无关
    assert tq.stratified_split(rows, 0.08, seed=7)[1] != val


def test_strip_prior_turn_tools_keeps_only_last_turn_trajectory():
    got = tq.strip_prior_turn_tools(TWO_TURNS)
    assert got == [TWO_TURNS[0], TWO_TURNS[1], {"role": "assistant", "content": "R1"}] + TWO_TURNS[7:]
    assert tq.strip_prior_turn_tools(TWO_TURNS[:7]) == TWO_TURNS[:7]  # 单轮原样
    samples = tq.turn_samples(TWO_TURNS)
    assert [(len(m), n) for m, n in samples] == [(7, 3), (7, 2)]  # 每轮一条，只训该轮的 assistant 段
    assert samples[0][0] == TWO_TURNS[:7] and samples[1][0] == got
    assert tq.turn_samples(TWO_TURNS, match_serving=False) == [(TWO_TURNS, None)]


S, E = [1, 50, 10], 2  # <|im_start|> assistant \n ；<|im_end|>


def test_build_assistant_mask_only_assistant_spans():
    ids = ([1, 60, 10, 100, 101, E, 10]     # system
           + [1, 70, 10, 102, E, 10]        # user
           + S + [200, 201, E, 10]          # assistant <tool_call>
           + [1, 70, 10, 300, E, 10]        # tool 结果（Qwen3 渲染成 user）
           + S + [210, E, 10]               # 第二次 <tool_call>
           + [1, 70, 10, 301, E, 10]
           + S + [400, 401, E, 10])         # 最终回复
    kept = lambda labels: [x for x in labels if x != tq.IGNORE]  # noqa: E731
    labels = tq.build_assistant_mask(ids, S, E)
    assert len(labels) == len(ids) and kept(labels) == [200, 201, E, 210, E, 400, 401, E]
    assert all(l == tq.IGNORE or l == i for l, i in zip(labels, ids))
    assert kept(tq.build_assistant_mask(ids, S, E, last_n=1)) == [400, 401, E]
    assert kept(tq.build_assistant_mask(ids, S, E, last_n=0)) == []
    assert kept(tq.build_assistant_mask(S + [7, 8], S, E)) == [7, 8]  # 被截断没闭合：保留到结尾
    assert kept(tq.build_assistant_mask([1, 70, 10, 5, E], S, E)) == []


class FakeTok:
    """ChatML 渲染 + 特殊 token 各占 1 个 id、其余每个字符 1 个 id；thinking=False 模拟不认 enable_thinking 的老模板。
    reasoning_content 照 Qwen3 模板实测渲染：<think>、推理、</think> 后接 content 原样（content 里已有 <think> 就会双包）。"""
    SPECIAL = {"<|im_start|>": 1, "<|im_end|>": 2}

    def __init__(self, thinking=True):
        self.thinking, self.kwargs = thinking, []

    def apply_chat_template(self, messages, tools=None, tokenize=False, add_generation_prompt=False, **kw):
        if kw and not self.thinking:
            raise TypeError(f"unexpected {kw}")
        self.kwargs.append(kw)
        return "".join(f"<|im_start|>{m['role']}\n"
                       + (f"<think>\n{m['reasoning_content']}\n</think>\n\n" if "reasoning_content" in m else "") + m["content"]
                       + "".join(f"<tool_call>{c['function']['name']}</tool_call>" for c in m.get("tool_calls", []))
                       + "<|im_end|>\n" for m in messages)

    def __call__(self, text, add_special_tokens=False):
        parts = re.split(r"(<\|im_start\|>|<\|im_end\|>)", text)
        return {"input_ids": [i for p in parts for i in ([self.SPECIAL[p]] if p in self.SPECIAL else [ord(c) + 10 for c in p])]}


def _text(ids):
    return "".join({1: "^", 2: "|"}.get(i) or chr(i - 10) for i in ids if i != tq.IGNORE)


def test_encode_rows_trains_only_last_turn_and_skips_too_long():
    row = {"id": "x", "tools": [], "messages": TWO_TURNS}
    tok = FakeTok()
    samples, st = tq.encode_rows([row], tok, max_length=10_000)
    assert tok.kwargs and all(k == {"enable_thinking": False} for k in tok.kwargs)
    assert [_text(s["labels"]) for s in samples] == [
        "<tool_call>today</tool_call>|<tool_call>replan_today</tool_call>|  R1  |",
        "<tool_call>undo_replan</tool_call>|R2|"]  # 第二条里第一轮的 R1 只是上下文，不训
    assert "U2" in _text(samples[1]["input_ids"]) and "T1" not in _text(samples[1]["input_ids"])
    assert st["samples"] == 2 and st["too_long"] == 0 and 0 < st["supervised_ratio"] < 1
    lens = sorted(len(s["input_ids"]) for s in samples)
    assert lens[0] < lens[1]
    _, st = tq.encode_rows([row], tok, max_length=lens[0])  # 超长那条整条跳过，不截
    assert st["samples"] == 1 and st["too_long"] == 1
    samples, _ = tq.encode_rows([row], FakeTok(thinking=False), max_length=10_000)  # 老模板：自动不带 enable_thinking
    assert len(samples) == 2


def test_build_assistant_mask_keeps_think_tool_call_and_reply():
    TH, ETH, TC_, ETC = 151667, 151668, 151657, 151658  # Qwen3 的 <think> </think> <tool_call> </tool_call>
    ids = ([1, 60, 10, 100, E, 10] + [1, 70, 10, 102, E, 10]              # system、user
           + S + [TH, 10, 500, 10, ETH, 10, 10, TC_, 201, ETC, E, 10]   # 推理 + 调工具
           + [1, 70, 10, 151665, 300, E, 10]                              # <tool_response>（user 角色）
           + S + [TH, 10, 501, 10, ETH, 10, 10, 400, E, 10])              # 推理 + 最终回复
    assert [x for x in tq.build_assistant_mask(ids, S, E) if x != tq.IGNORE] == (
        [TH, 10, 500, 10, ETH, 10, 10, TC_, 201, ETC, E, TH, 10, 501, 10, ETH, 10, 10, 400, E])


THINK_ROW = {"id": "t", "tools": [], "messages": [
    {"role": "system", "content": "SYS"}, {"role": "user", "content": "U1"},
    {"role": "assistant", "content": "", "reasoning_content": "\n R1 \n", "tool_calls": [TC(1, "today")]},
    {"role": "tool", "tool_call_id": "c1", "name": "today", "content": "T1"},
    {"role": "assistant", "content": "", "reasoning_content": "   ", "tool_calls": [TC(2, "week")]},  # 空推理当没有
    {"role": "tool", "tool_call_id": "c2", "name": "week", "content": "T2"},
    {"role": "assistant", "content": "<think>\nold\n</think>\n\nFINAL", "reasoning_content": "RF"}]}  # content 里已有 <think>


def test_normalize_thinking():
    assert tq.normalize_thinking(TWO_TURNS, keep=False) == TWO_TURNS == tq.normalize_thinking(TWO_TURNS, keep=True)
    off = tq.normalize_thinking(THINK_ROW["messages"], keep=False)
    assert not any("reasoning_content" in m for m in off) and off[-1]["content"] == THINK_ROW["messages"][-1]["content"]
    on = tq.normalize_thinking(THINK_ROW["messages"], keep=True)
    assert [m.get("reasoning_content") for m in on] == [None, None, "R1", None, None, None, "RF"]
    assert on[-1]["content"] == "FINAL" and on[2]["tool_calls"] == THINK_ROW["messages"][2]["tool_calls"]
    assert THINK_ROW["messages"][2]["reasoning_content"] == "\n R1 \n"  # 不改输入


def test_encode_rows_keep_thinking_supervises_think_tool_call_and_reply():
    tok = FakeTok()
    (s,), st = tq.encode_rows([THINK_ROW], tok, max_length=10_000, keep_thinking=True)
    assert tok.kwargs == [{"enable_thinking": True}]
    sup = _text(s["labels"])
    assert sup == ("<think>\nR1\n</think>\n\n<tool_call>today</tool_call>|"
                   "<tool_call>week</tool_call>|"
                   "<think>\nRF\n</think>\n\nFINAL|")
    full = _text(s["input_ids"])
    assert full.count("<think>") == 2 and "old" not in full  # 不双包
    assert not any(x in sup for x in ("SYS", "U1", "T1", "T2"))  # system / user / 工具结果全 -100
    assert st["samples"] == 1 and st["no_labels"] == 0


def test_encode_rows_without_keep_thinking_drops_reasoning():
    tok = FakeTok()
    (s,), _ = tq.encode_rows([THINK_ROW], tok, max_length=10_000)
    assert tok.kwargs == [{"enable_thinking": False}] and "R1" not in _text(s["input_ids"])
    plain = {**THINK_ROW, "messages": [{k: v for k, v in m.items() if k != "reasoning_content"} for m in THINK_ROW["messages"]]}
    assert tq.encode_rows([plain], FakeTok(), max_length=10_000)[0] == [s]  # 和本来就没推理的数据完全一样


def test_encode_rows_drops_samples_without_labels():
    row = {"id": "y", "tools": [], "messages": [{"role": "system", "content": "S"}, {"role": "user", "content": "U"},
                                                 {"role": "assistant", "content": "A"}]}
    tok = FakeTok()
    tok.apply_chat_template = lambda m, **kw: "<|im_start|>user\nU<|im_end|>\n"  # 渲染里没有 assistant 段
    samples, st = tq.encode_rows([row], tok, max_length=100)
    assert samples == [] and st["no_labels"] == 1


def test_pad_batch():
    b = tq.pad_batch([{"input_ids": [5, 6, 7], "labels": [-100, 6, 7]}, {"input_ids": [8], "labels": [8]}], pad_id=0)
    assert b == {"input_ids": [[5, 6, 7], [8, 0, 0]], "attention_mask": [[1, 1, 1], [1, 0, 0]],
                 "labels": [[-100, 6, 7], [8, -100, -100]]}


def test_train_qlora_dry_run_without_tokenizer(monkeypatch, capsys, tmp_path):
    rows = [{"id": f"r{i}", "category": "a" if i % 2 else "b", "tools": [], "messages": TWO_TURNS} for i in range(8)]
    data = tmp_path / "sft.jsonl"
    data.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    monkeypatch.setattr(tq, "load_tokenizer", lambda m: (_ for _ in ()).throw(OSError("offline")))
    assert tq.main(["--data", str(data), "--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["train_rows"] == 6 and out["val_rows"] == 2 and "OSError" in out["tokenizer_error"]
    assert out["keep_thinking"] is False
    monkeypatch.setattr(tq, "load_tokenizer", lambda m: FakeTok())
    assert tq.main(["--data", str(data), "--dry-run"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["train"]["samples"] == 12 and out["val"]["samples"] == 4
    assert tq.main(["--data", str(data), "--dry-run", "--keep-thinking"]) == 0
    assert json.loads(capsys.readouterr().out)["keep_thinking"] is True


BASE_MF = """# Modelfile generated by "ollama show"
# To build a new Modelfile based on this, replace FROM with:
# FROM qwen3:14b

FROM C:\\models\\blobs\\sha256-abc
TEMPLATE \"\"\"{{ .System }}<|im_start|>assistant
\"\"\"
PARAMETER stop <|im_start|>
PARAMETER stop <|im_end|>
PARAMETER temperature 0.6
LICENSE \"\"\"Apache\"\"\"
"""


def test_modelfile_swaps_from_and_keeps_template(tmp_path):
    text = eo.modelfile(tmp_path / "m.gguf", BASE_MF)
    assert text.splitlines()[0] == f"FROM {(tmp_path / 'm.gguf').resolve()}"
    assert text.count("FROM") == 1 and "#" not in text and "sha256-abc" not in text
    assert 'TEMPLATE """{{ .System }}<|im_start|>assistant' in text and "PARAMETER stop <|im_end|>" in text and "LICENSE" in text


def test_lora_deltas_maps_keys_and_scales():
    a, b = torch.randn(4, 6), torch.randn(5, 4)
    d = eo.lora_deltas({"base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight": a,
                        "base_model.model.model.layers.0.self_attn.q_proj.lora_B.weight": b}, scale=2.0)
    assert list(d) == ["model.layers.0.self_attn.q_proj.weight"]
    assert torch.allclose(d["model.layers.0.self_attn.q_proj.weight"], 2.0 * b @ a)


def test_export_dry_run_only_shows_and_writes_modelfile(tmp_path, monkeypatch, capsys):
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapter_config.json").write_text(json.dumps({"r": 16, "lora_alpha": 32}), encoding="utf-8")
    calls = []

    def fake_run(cmd, **kw):
        calls.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, 0, stdout=BASE_MF, stderr="")
    monkeypatch.setattr(eo.subprocess, "run", fake_run)
    assert eo.main(["--adapter", str(adapter), "--name", "qwen3-workbench-v2", "--ollama", "ollama", "--dry-run"]) == 0
    assert calls == [["ollama", "show", "qwen3:14b", "--modelfile"]]  # 没有 create、没有转换
    mf = (tmp_path / "ollama" / "Modelfile").read_text(encoding="utf-8")
    assert mf.startswith(f"FROM {(tmp_path / 'ollama' / 'model-Q4_K_M.gguf').resolve()}\n")
    assert mf in capsys.readouterr().out
    with pytest.raises(SystemExit):
        eo.main(["--adapter", str(tmp_path), "--name", "x", "--dry-run"])  # 不是 adapter 目录
