"""RTX 5080 16GB 上的 Qwen3-14B QLoRA 微调（只算 assistant 段的 loss）。

python -m finetune.train_qlora --data finetune/data/v1_240/sft.jsonl --out D [--model Qwen/Qwen3-14B]
       [--epochs 3] [--lr 1.5e-4] [--r 16] [--alpha 32] [--max-length 8192] [--grad-accum 4] [--seed 42]
       [--no-match-serving-history] [--keep-thinking] [--dry-run]

要在 GPU 环境（AI工作空间/环境/qlora-venv）里跑，先加载 加载AI工作空间.ps1 让 HF 缓存落在 U 盘。
torch / transformers / peft 只在函数里导入：workbench/.venv 是轻量 CPU 环境，测试只用到上面的纯 Python 部分。

match-serving-history（默认开）：线上 chat.reply 收到的 history 里，已结束的轮次只有 user + 最终回复纯文字。
所以一条 n 轮的样本拆成 n 条：第 k 条 = 前 k-1 轮（只留 user + 最终回复）+ 第 k 轮完整轨迹，只训第 k 轮的 assistant 段。
不这样的话，前几轮的「弄好了」会在看不到工具结果的上下文里被训练，等于教模型没调工具就说做完了。

keep-thinking（默认关 = v2 无思考版）：保留 assistant 步的 reasoning_content 一起训（v3 推理链蒸馏版）。
Qwen3-8B 模板实测：最后一条 user 之后的每个 assistant 步（含调工具步）都渲染成 `<think>\n{推理}\n</think>\n\n{内容/tool_call}`，
更早轮次的推理丢掉（和推理时一样）；enable_thinking 只管生成提示，不会过滤 reasoning_content，所以关的时候要自己删。"""
import argparse
import json
import random
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

IGNORE = -100
ASSISTANT_START = "<|im_start|>assistant\n"
IM_END = "<|im_end|>"
THINK_BLOCK = re.compile(r"^\s*<think>.*?</think>\s*", re.S)
TARGET_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load_dataset_rows(path: Path) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def stratified_split(rows: list[dict], val_ratio: float = 0.08, seed: int = 42) -> tuple[list[dict], list[dict]]:
    """按 category 分层；>= 3 条的类至少 1 条进 val。先按 id 排序再洗，结果和输入顺序无关。"""
    rng = random.Random(seed)
    by = defaultdict(list)
    for r in rows:
        by[r["category"]].append(r)
    train, val = [], []
    for cat in sorted(by):
        group = sorted(by[cat], key=lambda r: r["id"])
        rng.shuffle(group)
        k = max(1, round(len(group) * val_ratio)) if len(group) >= 3 else 0
        val += group[:k]
        train += group[k:]
    return train, val


def strip_prior_turn_tools(messages: list[dict]) -> list[dict]:
    """前面已结束的轮次只留 user + 该轮最后一条 assistant 的文字（chat.reply 的 reply 也是 strip 过的）；最后一轮原样保留。"""
    users = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if not users:
        return list(messages)
    out = list(messages[:users[0]])
    for a, b in zip(users, users[1:]):
        last = [m for m in messages[a:b] if m["role"] == "assistant"][-1]
        out += [messages[a], {"role": "assistant", "content": (last.get("content") or "").strip()}]
    return out + list(messages[users[-1]:])


def turn_samples(messages: list[dict], match_serving: bool = True) -> list[tuple[list[dict], int | None]]:
    """[(要渲染的消息, 只训最后几段 assistant)]；None = 所有 assistant 段都训。"""
    if not match_serving:
        return [(list(messages), None)]
    users = [i for i, m in enumerate(messages) if m["role"] == "user"]
    out = []
    for k, a in enumerate(users):
        end = users[k + 1] if k + 1 < len(users) else len(messages)
        out.append((strip_prior_turn_tools(messages[:end]), sum(m["role"] == "assistant" for m in messages[a:end])))
    return out


def build_assistant_mask(input_ids: list[int], start_seq: list[int], end_id: int, last_n: int | None = None) -> list[int]:
    """labels：每个 `<|im_start|>assistant\\n` 之后到 `<|im_end|>`（含）的 token 原样保留，其余（system / user / tool 结果、
    assistant 头本身）全是 -100。last_n 只保留最后 last_n 段。截断后没闭合的段保留到结尾。"""
    n, spans, i = len(start_seq), [], 0
    while i + n <= len(input_ids):
        if input_ids[i:i + n] == start_seq:
            j = i + n
            while j < len(input_ids) and input_ids[j] != end_id:
                j += 1
            spans.append((i + n, min(j + 1, len(input_ids))))
            i = j
        else:
            i += 1
    if last_n is not None:
        spans = spans[-last_n:] if last_n else []
    labels = [IGNORE] * len(input_ids)
    for a, b in spans:
        labels[a:b] = input_ids[a:b]
    return labels


def normalize_thinking(messages: list[dict], keep: bool) -> list[dict]:
    """keep=False 删掉所有 reasoning_content（模板不会替你删）；keep=True 推理去首尾空白，空的删掉，
    并去掉 content 里已有的 <think> 块：模板见到 reasoning_content 就不再拆 content，会渲染出两个 <think>（实测）。"""
    out = []
    for m in messages:
        r = (m.get("reasoning_content") or "").strip()
        m = {k: v for k, v in m.items() if k != "reasoning_content"}
        if keep and r:
            m["reasoning_content"] = r
            m["content"] = THINK_BLOCK.sub("", m.get("content") or "", count=1)
        out.append(m)
    return out


def render(tok, messages: list[dict], tools: list[dict] | None, keep_thinking: bool = False) -> str:
    """Qwen3 模板；老模板不认 enable_thinking 就不带。"""
    messages = normalize_thinking(messages, keep_thinking)
    kw = {"tools": tools or None, "tokenize": False, "add_generation_prompt": False}
    try:
        return tok.apply_chat_template(messages, enable_thinking=keep_thinking, **kw)
    except TypeError:
        return tok.apply_chat_template(messages, **kw)


def encode_rows(rows: list[dict], tok, max_length: int, match_serving: bool = True,
                keep_thinking: bool = False) -> tuple[list[dict], dict]:
    """→ ([{id, input_ids, labels}], 统计)。超长的整条跳过（截掉开头会丢 system 和工具定义），没有监督 token 的也跳过。"""
    start = tok(ASSISTANT_START, add_special_tokens=False)["input_ids"]
    end = tok(IM_END, add_special_tokens=False)["input_ids"]
    assert len(end) == 1, f"{IM_END} 应是单个特殊 token，实际 {end}"
    samples, lengths, too_long, empty, sup, tot = [], [], 0, 0, 0, 0
    for r in rows:
        for msgs, last_n in turn_samples(r["messages"], match_serving):
            ids = tok(render(tok, msgs, r.get("tools"), keep_thinking), add_special_tokens=False)["input_ids"]
            lengths.append(len(ids))
            if len(ids) > max_length:
                too_long += 1
                continue
            labels = build_assistant_mask(ids, start, end[0], last_n)
            k = sum(x != IGNORE for x in labels)
            if k == 0:  # 全 -100 的样本喂进去 loss 是 NaN
                empty += 1
                continue
            sup, tot = sup + k, tot + len(ids)
            samples.append({"id": r["id"], "input_ids": ids, "labels": labels})
    q = sorted(lengths)
    stats = {"rows": len(rows), "samples": len(samples), "too_long": too_long,
             "no_labels": empty, "supervised_ratio": round(sup / tot, 4) if tot else 0.0,
             "len_p50": int(statistics.median(q)) if q else 0, "len_p95": q[min(len(q) - 1, int(0.95 * len(q)))] if q else 0,
             "len_max": q[-1] if q else 0}
    return samples, stats


def pad_batch(batch: list[dict], pad_id: int) -> dict:
    """动态 pad 到这一批最长；batch=1 时不 pad。"""
    n = max(len(b["input_ids"]) for b in batch)
    fill = lambda xs, v: xs + [v] * (n - len(xs))
    return {"input_ids": [fill(b["input_ids"], pad_id) for b in batch],
            "attention_mask": [fill([1] * len(b["input_ids"]), 0) for b in batch],
            "labels": [fill(b["labels"], IGNORE) for b in batch]}


def load_tokenizer(model: str):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(model)


def dry_run(a, train_rows, val_rows) -> dict:
    out = {"model": a.model, "keep_thinking": bool(a.keep_thinking), "train_rows": len(train_rows), "val_rows": len(val_rows),
           "train_by_category": dict(sorted(Counter(r["category"] for r in train_rows).items())),
           "val_by_category": dict(sorted(Counter(r["category"] for r in val_rows).items()))}
    try:
        tok = load_tokenizer(a.model)
    except Exception as e:  # 没装 transformers / 没缓存又离线：只报数据和切分
        out["tokenizer_error"] = f"{type(e).__name__}: {e}"[:300]
        return out
    for name, rows in (("train", train_rows), ("val", val_rows)):
        out[name] = encode_rows(rows, tok, a.max_length, a.match_serving_history, a.keep_thinking)[1]
    return out


def train(a, train_rows, val_rows) -> dict:
    import torch
    import torch.nn.functional as F
    from peft import LoraConfig, get_peft_model
    from torch.nn.attention import SDPBackend, sdpa_kernel
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, Trainer, TrainingArguments

    t0 = time.time()
    tok = load_tokenizer(a.model)
    train_ds, train_stats = encode_rows(train_rows, tok, a.max_length, a.match_serving_history, a.keep_thinking)
    val_ds, val_stats = encode_rows(val_rows, tok, a.max_length, a.match_serving_history, a.keep_thinking)
    print(json.dumps({"train": train_stats, "val": val_stats}, ensure_ascii=False), flush=True)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

    model = AutoModelForCausalLM.from_pretrained(
        a.model, device_map={"": 0}, dtype=torch.bfloat16, attn_implementation="sdpa",
        use_kernels=False,  # 装了 kernels 包时 transformers 5 默认换 liger 内核，要 triton，Windows 没有
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                               bnb_4bit_compute_dtype=torch.bfloat16))
    model.config.use_cache = False
    # 不用 peft.prepare_model_for_kbit_training：它把没量化的 embed + lm_head（Qwen3-14B 共 1.56B 参数）升成 fp32，
    # 多吃 ~6GB，16GB 卡放不下。这里只做它另外两件事：梯度检查点 + 让输入带梯度（检查点 + 冻结 embed 时必须）。
    model.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=a.r, lora_alpha=a.alpha, lora_dropout=0.05, bias="none",
                                             task_type="CAUSAL_LM", target_modules=TARGET_MODULES))
    trainable, total = model.get_nb_trainable_parameters()

    class AssistantOnlyTrainer(Trainer):
        """只对有标签的位置过 lm_head：8192 × 151936 的整段 fp32 logits 有 5GB，反传再翻倍，会爆显存。"""
        loss_is_scaled_for_ga = False  # 返回的是本条平均 loss，由 Trainer 除以梯度累积步数

        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            target = inputs["labels"][:, 1:]  # 位置 i 的 logits 预测第 i+1 个 token
            keep = (target[0] != IGNORE).nonzero().squeeze(-1)  # per_device batch 固定为 1
            out = model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"], logits_to_keep=keep)
            loss = F.cross_entropy(out.logits[0].float(), target[0, keep])
            return (loss, out) if return_outputs else loss

    out = Path(a.out)
    trainer = AssistantOnlyTrainer(
        model=model, train_dataset=train_ds, eval_dataset=val_ds,
        data_collator=lambda b: {k: torch.tensor(v) for k, v in pad_batch(b, pad_id).items()},
        args=TrainingArguments(
            output_dir=str(out / "checkpoints"), bf16=True, per_device_train_batch_size=1, per_device_eval_batch_size=1,
            gradient_accumulation_steps=a.grad_accum, learning_rate=a.lr, lr_scheduler_type="cosine", warmup_steps=0.08,  # transformers 5 去掉了 warmup_ratio，< 1 就是比例
            num_train_epochs=a.epochs, optim="paged_adamw_8bit", eval_strategy="epoch", save_strategy="epoch",
            load_best_model_at_end=True, metric_for_best_model="eval_loss", greater_is_better=False,
            prediction_loss_only=True, logging_steps=5, report_to="none", remove_unused_columns=False,
            torch_empty_cache_steps=4, seed=a.seed))
    torch.cuda.reset_peak_memory_stats()
    # Windows 版 torch 没有 FlashAttention，efficient 内核又不支持 GQA，默认会掉到 MATH 内核：整张 L×L 注意力矩阵，
    # 0.6B 在 7.5k 长度就要 14.7GB（实测）。只许 cuDNN（支持 GQA）/ efficient，没得用就报错，不悄悄爆显存。
    with sdpa_kernel([SDPBackend.CUDNN_ATTENTION, SDPBackend.EFFICIENT_ATTENTION]):
        res = trainer.train(resume_from_checkpoint=a.resume)
        ev = trainer.evaluate()
    model.save_pretrained(out / "adapter")
    tok.save_pretrained(out / "adapter")
    metrics = {"model": a.model, "keep_thinking": bool(a.keep_thinking), "train_samples": len(train_ds), "val_samples": len(val_ds),
               "train_rows": len(train_rows), "val_rows": len(val_rows), "trainable_params": trainable, "total_params": total,
               "trainable_pct": round(100 * trainable / total, 4), "train_loss": res.training_loss, "eval_loss": ev["eval_loss"],
               "best_checkpoint": trainer.state.best_model_checkpoint, "log_history": trainer.state.log_history,
               "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2), "wall_seconds": round(time.time() - t0, 1),
               "data": {"train": train_stats, "val": val_stats}, "args": {k: str(v) for k, v in vars(a).items()}}
    (out / "train_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    return metrics


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m finetune.train_qlora")
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--model", default="Qwen/Qwen3-14B")
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=1.5e-4)
    ap.add_argument("--r", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    # system + 工具定义固定就有 ~5.5k token：6144 只留得下 v1_240 的 47%，8192 留 95%；
    # 带思考平均多 ~150 token，v3_think_240 在 8192 下仍留 93%（Qwen3-8B tokenizer 实测）
    ap.add_argument("--max-length", type=int, default=8192)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--val-ratio", type=float, default=0.08)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--resume", default=None)
    ap.add_argument("--match-serving-history", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--keep-thinking", action="store_true", help="保留 reasoning_content 一起训（v3）；默认不带（v2）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    rows = load_dataset_rows(a.data)
    train_rows, val_rows = stratified_split(rows, a.val_ratio, a.seed)
    if a.dry_run:
        print(json.dumps(dry_run(a, train_rows, val_rows), ensure_ascii=False, indent=2))
        return 0
    if a.out is None:
        ap.error("真训练要给 --out")
    m = train(a, train_rows, val_rows)
    print(json.dumps({k: v for k, v in m.items() if k not in ("log_history", "args", "data")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
