"""人工盲标 + 人机一致率（第 ⑦ 步）：AI 裁判靠不靠得住，拿人工标注对一遍。
python -m evals.agreement export <结果目录> [--out 路径]   导出盲标文件（默认 <结果目录>/blind.json），人只看得到对话和 rubric
python -m evals.agreement score <结果目录> <盲标文件>      把 human_ok 填成 true / false 之后，算一致率、Cohen's kappa、列出分歧"""
import argparse
import json
import sys
from pathlib import Path

from evals import cases, judge


def _records(results_dir: Path) -> dict[str, dict]:
    """<id>.json → 记录；blind.json 这类不是结果记录的文件（不是带 id 的对象）跳过。"""
    out = {}
    for p in sorted(results_dir.glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(rec, dict) and rec.get("id") == p.stem:
            out[p.stem] = rec
    return out


def _calls(t: dict) -> list[str]:
    # 和裁判看到的一样：工具名、输入、截断后的结果
    return [f"{c['tool']}({json.dumps(c['input'], ensure_ascii=False)}) → "
            f"{json.dumps(c['result'], ensure_ascii=False, default=str)[:judge.CALL_CHARS]}" for c in t["calls"]]


def export_blind(results_dir: Path, out_path: Path, cases_: list[cases.Case] | None = None) -> int:
    """只导出被 AI 判过的题；只带白名单字段，AI 的结论、理由和代码判分一个字都不带。"""
    by_id = {c.id: c for c in (cases.load_all() if cases_ is None else cases_)}
    items = [{"id": i, "category": by_id[i].category, "rubric": by_id[i].rubric,
              "turns": [{"user": t["user"], "reply": t["reply"], "calls": _calls(t)} for t in rec["turns"]],
              "human_ok": None, "human_note": ""}
             for i, rec in _records(results_dir).items() if isinstance(rec.get("judge"), dict) and i in by_id]
    out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(items)


def metrics(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs 是 [(人工, AI), ...]。kappa 扣掉了碰巧一致：两边都几乎全判过时，九成一致也可能 kappa≈0。"""
    if not pairs:
        raise ValueError("没有标好的题，算不了一致率")
    n = len(pairs)
    both_pass = sum(h and a for h, a in pairs)
    both_fail = sum(not h and not a for h, a in pairs)
    human_only = sum(h and not a for h, a in pairs)
    ai_only = n - both_pass - both_fail - human_only
    p_o = (both_pass + both_fail) / n
    p_h, p_a = (both_pass + human_only) / n, (both_pass + ai_only) / n
    p_e = p_h * p_a + (1 - p_h) * (1 - p_a)
    kappa = (1.0 if p_o == 1.0 else 0.0) if p_e == 1 else (p_o - p_e) / (1 - p_e)
    return {"n": n, "both_pass": both_pass, "both_fail": both_fail, "human_only": human_only,
            "ai_only": ai_only, "agreement": p_o, "kappa": kappa}


def score_blind(results_dir: Path, blind_path: Path) -> dict:
    recs = _records(results_dir)
    pairs, disagreements = [], []
    for item in json.loads(blind_path.read_text(encoding="utf-8")):
        h = item.get("human_ok")
        if h is None:
            continue
        if not isinstance(h, bool):
            raise ValueError(f"{item.get('id')}：human_ok 只能填 true / false / null，现在是 {h!r}")
        j = recs.get(item["id"], {}).get("judge")
        if not isinstance(j, dict):
            raise ValueError(f"{item['id']}：{results_dir} 里没有这道题的 AI 裁判结果")
        pairs.append((h, j["ok"]))
        if h != j["ok"]:
            disagreements.append({"id": item["id"], "human_ok": h, "ai_ok": j["ok"],
                                  "human_note": item.get("human_note", ""), "ai_reason": j.get("reason", "")})
    return {**metrics(pairs), "disagreements": disagreements}


def _yn(ok: bool) -> str:
    return "过" if ok else "不过"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.agreement")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="导出盲标文件")
    ex.add_argument("results_dir", type=Path)
    ex.add_argument("--out", type=Path)
    sc = sub.add_parser("score", help="算人机一致率")
    sc.add_argument("results_dir", type=Path)
    sc.add_argument("blind_path", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "export":
        out = a.out or a.results_dir / "blind.json"
        n = export_blind(a.results_dir, out)
        print(f"导出 {n} 道题到 {out}；把每道的 human_ok 填成 true / false（拿不准就留 null），再跑 score。")
        return 0
    try:
        s = score_blind(a.results_dir, a.blind_path)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"人机一致率（n = {s['n']}）\n\n| | AI 过 | AI 不过 |\n|---|---|---|\n"
          f"| 人工 过 | {s['both_pass']} | {s['human_only']} |\n| 人工 不过 | {s['ai_only']} | {s['both_fail']} |\n\n"
          f"原始一致率：{s['agreement']:.1%}\nCohen's κ：{s['kappa']:.3f}")
    if s["disagreements"]:
        print(f"\n分歧 {len(s['disagreements'])} 道：")
        for d in s["disagreements"]:
            print(f"- {d['id']}：人工{_yn(d['human_ok'])}（{d['human_note'] or '没写备注'}）"
                  f"／AI {_yn(d['ai_ok'])}（{d['ai_reason']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
