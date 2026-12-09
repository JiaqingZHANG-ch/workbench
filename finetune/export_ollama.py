"""把 train_qlora 训出的 LoRA adapter 变成本机 Ollama 能跑的模型。

python -m finetune.export_ollama --adapter D/adapter --name qwen3-workbench-v2 [--base qwen3:14b] [--out O]
       [--hf-base 本地基座目录] [--quant Q4_K_M] [--dry-run]

为什么不直接 Modelfile 里写 ADAPTER（2026-12-08 在 Ollama 0.40.16 实测）：
- `ADAPTER <safetensors 目录>` 和 `ADAPTER <x.gguf>` 都报 "LoRA adapters are no longer supported"；
- `FROM <safetensors 目录>` 要 MLX 运行时，Windows 便携版没有（"MLX runtime is not available"），
  `-q` 也只认 int4/int8/nvfp4/mxfp4/mxfp8；
- `FROM <x.gguf>` 能用，但 Ollama 不给 GGUF 做 create 时量化（"quantize GGUF models before importing"）。
所以走：LoRA 合并进 bf16 基座（按 shard 流式，32GB 内存够）→ llama.cpp convert_hf_to_gguf.py 转 bf16 GGUF
→ llama-quantize 量化成 Q4_K_M → Modelfile 用 FROM 这个 GGUF，TEMPLATE / PARAMETER / LICENSE 原样抄 `ollama show <base>`，
线上看到的提示词格式和 qwen3:14b 一模一样。中间产物：merged/ ~30GB、bf16 GGUF ~30GB、Q4_K_M ~9GB，都在 --out 里。
已经存在的产物会跳过，中途失败重跑不用从头来。要在 GPU 环境（qlora-venv）里跑：合并和转换要 torch / transformers。"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

# 从仓库往上找第一个放着「工具与运行环境」的文件夹；没有就用仓库里的 .tools
_UP = Path(__file__).resolve().parents
TOOLS = next((p / "工具与运行环境" for p in _UP if (p / "工具与运行环境").is_dir()), _UP[1] / ".tools")
OLLAMA = TOOLS / "Ollama" / "bin" / "ollama.exe"
LLAMA_CPP = TOOLS / "llama.cpp"  # 放 convert_hf_to_gguf.py + gguf-py/（源码）和 llama-quantize.exe（release 包）


def modelfile(gguf: Path, base_modelfile: str) -> str:
    """把 `ollama show <base> --modelfile` 的 FROM 换成我们的 GGUF，去掉注释行，其余（TEMPLATE、stop、采样参数、LICENSE）不动。"""
    lines = [x for x in base_modelfile.splitlines() if not x.startswith("#")]
    body = "\n".join(x for x in lines if not re.match(r"FROM\s", x)).strip("\n")
    return f"FROM {Path(gguf).resolve()}\n{body}\n"


def lora_deltas(lora: dict, scale: float) -> dict:
    """{基座权重名: scale · B @ A}。PEFT 存的键是 base_model.model.<模块>.lora_A.weight，基座里是 <模块>.weight。"""
    import torch
    out = {}
    for k, a in lora.items():
        if k.endswith(".lora_A.weight"):
            mod = k[len("base_model.model."):-len(".lora_A.weight")]
            b = lora[k.replace(".lora_A.", ".lora_B.")]
            out[mod + ".weight"] = scale * (b.to(torch.float32) @ a.to(torch.float32))
    return out


def merge_lora(base_dir: Path, adapter_dir: Path, out_dir: Path) -> int:
    """逐个 shard 读基座、加上 LoRA 增量、写回；一次只占一个 shard 的内存。返回合并了多少个矩阵。"""
    import torch
    from safetensors.torch import load_file, save_file
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    if cfg.get("use_dora") or cfg.get("use_rslora") or cfg.get("fan_in_fan_out"):
        raise SystemExit("只支持普通 LoRA（不支持 DoRA / rsLoRA / fan_in_fan_out）")
    deltas = lora_deltas(load_file(adapter_dir / "adapter_model.safetensors"), cfg["lora_alpha"] / cfg["r"])
    tmp = out_dir.with_name(out_dir.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    done = 0
    for f in sorted(base_dir.iterdir()):
        if f.suffix == ".safetensors":
            t = load_file(f)
            for k in t.keys() & deltas.keys():
                t[k] = (t[k].to(torch.float32) + deltas.pop(k)).to(t[k].dtype)
                done += 1
            save_file(t, tmp / f.name, metadata={"format": "pt"})
        elif f.is_file():
            shutil.copy2(f, tmp / f.name)  # config / tokenizer / index：shard 名不变，index 照样能用
    if deltas:
        raise SystemExit(f"有 {len(deltas)} 个 LoRA 权重在基座里找不到，比如 {next(iter(deltas))}：adapter 和基座不配套")
    tmp.rename(out_dir)  # 写完才改名：半截的 merged/ 不会被下次当成已完成
    return done


def resolve_base(adapter_dir: Path, hf_base: str | None) -> Path:
    if hf_base and Path(hf_base).is_dir():
        return Path(hf_base)
    from huggingface_hub import snapshot_download  # 训练时已缓存，这里不会再下
    repo = hf_base or json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))["base_model_name_or_path"]
    return Path(snapshot_download(repo, allow_patterns=["*.safetensors", "*.json", "*.txt"]))


def run(cmd: list) -> None:
    print("$", " ".join(map(str, cmd)), flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m finetune.export_ollama")
    ap.add_argument("--adapter", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--base", default="qwen3:14b", help="抄它的 TEMPLATE / PARAMETER 的 Ollama 模型")
    ap.add_argument("--out", type=Path, help="默认 adapter 旁边的 ollama/")
    ap.add_argument("--hf-base", help="合并用的 HF 基座（目录或 repo）；默认读 adapter_config 里的 base_model_name_or_path")
    ap.add_argument("--quant", default="Q4_K_M")
    ap.add_argument("--ollama", default=str(OLLAMA if OLLAMA.exists() else "ollama"))
    ap.add_argument("--convert", type=Path, default=LLAMA_CPP / "convert_hf_to_gguf.py")
    ap.add_argument("--quantize-bin", type=Path, default=LLAMA_CPP / "llama-quantize.exe")
    ap.add_argument("--dry-run", action="store_true", help="只生成并打印 Modelfile，不合并、不转换、不 ollama create")
    a = ap.parse_args(argv)
    adapter = a.adapter.resolve()
    if not (adapter / "adapter_config.json").exists():
        ap.error(f"{adapter} 里没有 adapter_config.json")
    out = (a.out or adapter.parent / "ollama").resolve()
    merged, bf16, gguf = out / "merged", out / "model-bf16.gguf", out / f"model-{a.quant}.gguf"
    show = subprocess.run([a.ollama, "show", a.base, "--modelfile"], capture_output=True, text=True, encoding="utf-8")
    if show.returncode != 0:
        raise SystemExit(f"读不到 {a.base} 的 Modelfile（Ollama 没启动？）：{show.stderr.strip()}")
    text = modelfile(gguf, show.stdout)
    out.mkdir(parents=True, exist_ok=True)
    (out / "Modelfile").write_text(text, encoding="utf-8")
    print(text)
    if a.dry_run:
        print(f"（dry-run）Modelfile 写在 {out / 'Modelfile'}；正式跑会依次生成 {merged}、{bf16}、{gguf}，再 ollama create {a.name}")
        return 0
    for p, what in ((a.convert, "convert_hf_to_gguf.py"), (a.quantize_bin, "llama-quantize")):
        if not p.exists():
            raise SystemExit(f"找不到 {what}：{p}（见文件头说明，要先装 llama.cpp）")
    if not merged.exists():
        print(f"合并了 {merge_lora(resolve_base(adapter, a.hf_base), adapter, merged)} 个 LoRA 矩阵 → {merged}", flush=True)
    if not bf16.exists():
        run([sys.executable, a.convert, merged, "--outtype", "bf16", "--outfile", bf16])
    if not gguf.exists():
        run([a.quantize_bin, bf16, gguf, a.quant])
    run([a.ollama, "create", a.name, "-f", out / "Modelfile"])
    print(f"已注册 {a.name}：{a.ollama} run {a.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
