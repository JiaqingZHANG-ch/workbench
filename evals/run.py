"""跑整套题：python -m evals.run [--split 练习|留出] [--ids a,b] [--client noop|reference|real|ollama] [--model M] [--workers N] [--yes]
每道题一个沙盒、一个 worker 子进程；结果写在 evals/results/<时间>-<client>/，外加 report.md。
--client real 不带 --yes 只打印预计费用，不开跑；--client ollama 是本机免费跑，模型默认 qwen3:14b。"""
import argparse
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
import sys
from datetime import datetime
from pathlib import Path

from evals import cases, sandbox
from workbench import chat

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(__file__).parent / "results"

# 每百万 token 的美元价：(输入, 输出, 缓存读, 缓存写 5 分钟)。照 claude-api 技能价目表抄（技能缓存于 2026-11-03，抄录 2026-12-07）
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),  # 提示不超过 10 万 token 时的价；更长的贵 5 倍
}
# shortcut: 每轮 3 万 token 是拍的，第一次真跑完就用记录里的实际平均值替换（Task 7）
TOKENS_PER_TURN = 30_000
OLLAMA_MODEL = "qwen3:14b"


def cost(rec: dict) -> float | None:
    """这道题花了多少美元；本机 Ollama 是 0；模型不在 PRICES 里返回 None。"""
    if rec.get("client") == "ollama":
        return 0.0
    price = PRICES.get(rec["model"])
    if price is None:
        return None
    return sum(t["usage"][k] * p for t in rec["turns"] for k, p in zip(chat.USAGE_KEYS, price)) / 1e6


def _money(x: float | None) -> str:
    return "未知" if x is None else f"${x:.4f}"


def _cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def report(records: list[dict], cases_: list[cases.Case]) -> str:
    """没有 AI 裁判结果时和以前一模一样；有的话多一列「裁判」，一道题要代码判分和裁判都过才算过。"""
    cat = {c.id: c.category for c in cases_}
    groups: dict[str, list[dict]] = {}
    for r in records:
        groups.setdefault(cat.get(r["id"], "？"), []).append(r)
    order = [c for c in cases.CATEGORIES if c in groups] + [c for c in groups if c not in cases.CATEGORIES]
    has_judge = any(r.get("judge") for r in records)
    jcol = " 裁判 |" if has_judge else ""

    def passed(r):
        return bool(r["grade"] and r["grade"]["ok"] and (not r.get("judge") or r["judge"]["ok"]))

    def row(name, rs):
        g = [r["grade"] for r in rs if r["grade"]]
        judged = [x["outcome"]["ok"] for x in g if x["outcome"]["ok"] is not None]
        outcome = f"{sum(judged)}/{len(judged)}" if judged else "—"
        js = [r["judge"]["ok"] for r in rs if r.get("judge")]
        judge = (f" {sum(js)}/{len(js)} |" if js else " — |") if has_judge else ""
        return (f"| {name} | {len(rs)} | {sum(x['process']['ok'] for x in g)}/{len(rs)} | {outcome} |{judge} "
                f"{sum(map(passed, rs))}/{len(rs)} |")

    lines = ["## 按类别", "", f"| 类别 | 题数 | 过程分 | 结果分 |{jcol} 通过 |", "|---" * (6 if has_judge else 5) + "|"]
    lines += [row(c, groups[c]) for c in order] + [row("合计", records)]
    lines += ["", "## 每道题", "", f"| id | 通过 |{jcol} missing | forbidden | token | 费用 | 秒 |",
              "|---" * (8 if has_judge else 7) + "|"]
    costs = []
    for r in records:
        g, c = r["grade"], cost(r)
        costs.append(c)
        tokens = sum(sum(t["usage"].values()) for t in r["turns"])
        secs = sum(t["seconds"] for t in r["turns"])
        if g is None:
            verdict, missing, forbidden = "出错", _cell(r["error"].strip().splitlines()[-1]), ""  # 全文在 <id>.json
        else:
            verdict = "过" if passed(r) else "不过"
            missing, forbidden = "、".join(g["process"]["missing"]), "、".join(g["process"]["forbidden"])
            if g["outcome"]["ok"] is False:
                missing += f"（结果分没过{'：' + _cell(g['outcome']['error']) if g['outcome']['error'] else ''}）"
        j = r.get("judge")
        if j and not j["ok"]:
            missing += f"（裁判：{_cell(j['reason'])}）"
        judge = (f" {'—' if not j else ('过' if j['ok'] else '不过')} |") if has_judge else ""
        lines.append(f"| {r['id']} | {verdict} |{judge} {missing} | {forbidden} | {tokens} | {_money(c)} | {secs:.1f} |")
    total = None if None in costs else sum(costs)
    lines += ["", f"总费用：{_money(total)}"]
    return "\n".join(lines) + "\n"


def _run_one(case: cases.Case, out: Path, client: str, model: str) -> dict:
    rec_path = out / f"{case.id}.json"
    sb = sandbox.make(case.fixture)
    try:
        p = subprocess.run(
            [sys.executable, "-m", "evals.worker", str(case.path.resolve()), str(rec_path.resolve()),
             "--client", client, "--model", model],
            cwd=sb, env={**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO_ROOT), str(REPO_ROOT / "src")])},
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    finally:
        shutil.rmtree(sb)
    if p.returncode != 0 or not rec_path.exists():
        tail = "\n".join((p.stderr or "").splitlines()[-20:]) or f"worker 退出码 {p.returncode}，没写记录"
        rec = {"id": case.id, "client": client, "model": model, "turns": [], "grade": None, "error": tail}
        rec_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return json.loads(rec_path.read_text(encoding="utf-8"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.run")
    ap.add_argument("--split", choices=cases.SPLITS)
    ap.add_argument("--ids", help="逗号分隔的题号")
    ap.add_argument("--client", choices=("noop", "reference", "real", "ollama"), default="noop")
    ap.add_argument("--model")
    ap.add_argument("--workers", type=int, default=1, help="同时跑几道题（每道题本来就是独立沙盒 + 独立子进程）")
    ap.add_argument("--yes", action="store_true", help="--client real 时确认真的花钱")
    a = ap.parse_args(argv)
    if a.workers < 1:
        ap.error("--workers 至少是 1")
    a.model = a.model or (OLLAMA_MODEL if a.client == "ollama" else chat.MODEL)
    cs = cases.load_all(split=a.split, ids=a.ids.split(",") if a.ids else None)
    if not cs:
        print("没有选中任何题", file=sys.stderr)
        return 1
    turns = sum(len(c.turns) for c in cs)
    if a.client == "real" and not a.yes:
        price = PRICES.get(a.model)
        est = None if price is None else turns * TOKENS_PER_TURN * price[0] / 1e6
        print(f"{len(cs)} 道题，{turns} 轮，模型 {a.model}；预计费用 {_money(est)}"
              f"（按每轮 {TOKENS_PER_TURN} 输入 token 估）。确认要跑就加 --yes。")
        return 0
    out = stamp = RESULTS / f"{datetime.now():%Y%m%d-%H%M%S}-{a.client}"
    n = 1
    while out.exists():  # 同一秒里跑了两次：加个后缀，不覆盖上一次的结果
        n += 1
        out = stamp.with_name(f"{stamp.name}-{n}")
    out.mkdir(parents=True)
    records = []
    with ThreadPoolExecutor(max_workers=a.workers) as pool:  # map 按题库顺序交回结果，打印只在主线程，不会串行
        for c, rec in zip(cs, pool.map(lambda c: _run_one(c, out, a.client, a.model), cs)):
            records.append(rec)
            print(f"{c.id}：{'出错' if rec['grade'] is None else ('过' if rec['grade']['ok'] else '不过')}")
    (out / "report.md").write_text(report(records, cs), encoding="utf-8")
    print(f"报告：{out / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
