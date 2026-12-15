"""教练旋钮（12-12，W1）：模型只在几个旋钮的范围里选，数字照旧由引擎算（规则 E4 放宽版）。

模型输出一份 knobs（见 SCHEMA），plan() 先查类型、再查放在今天这节合不合理，
任何一条不过就整份不用（KnobError），过了才在引擎的处方上改。
"""
from __future__ import annotations

from datetime import date

from . import plan as P

MAX_SETS, WEEKLY_CAP = 4, 20  # 单项一节最多 4 组；一块肌肉周均最多 20 组（A 规则的上限）

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["drop_one_set", "deload_now", "priority", "swaps", "rationale", "ask"],
    "properties": {
        "drop_one_set": {"type": "boolean", "description": "今天每项少一组（引擎已经因为状态差降过就不再叠加）"},
        "deload_now": {"type": "boolean", "description": "这节按减量周练；只能打开，关不掉引擎判的减量"},
        "priority": {"type": "object", "description": "肌群 → +1/-1：今天这块肌肉的每个动作多/少一组",
                     "propertyNames": {"enum": sorted(P.MUSCLES)},
                     "additionalProperties": {"enum": [-1, 1]}},
        "swaps": {"type": "array", "description": "换动作：to 必须是 from 那项列出的替代动作",
                  "items": {"type": "object", "additionalProperties": False, "required": ["from", "to"],
                            "properties": {"from": {"type": "string"}, "to": {"type": "string"}}}},
        "rationale": {"type": "string", "minLength": 1, "maxLength": 600, "description": "给用户看的理由"},
        "ask": {"type": ["string", "null"], "description": "想问用户的一句话，没有就 null"},
    },
}


class KnobError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("；".join(errors))
        self.errors = errors


def _types(k) -> list[str]:
    if not isinstance(k, dict):
        return ["knobs 不是对象"]
    err = [f"缺 {x}" for x in SCHEMA["required"] if x not in k]
    err += [f"不认识的键 {x}" for x in k if x not in SCHEMA["properties"]]
    if err:
        return err
    for x in ("drop_one_set", "deload_now"):
        if not isinstance(k[x], bool):
            err.append(f"{x} 要是 true/false")
    if not isinstance(k["priority"], dict):
        err.append("priority 要是对象")
    else:
        for m, v in k["priority"].items():
            if m not in P.MUSCLES:
                err.append(f"不认识的肌群 {m}")
            if v not in (-1, 1) or isinstance(v, bool):
                err.append(f"priority.{m} 只能是 1 或 -1")
    if not isinstance(k["swaps"], list) or not all(
            isinstance(s, dict) and set(s) == {"from", "to"} and all(isinstance(v, str) for v in s.values())
            for s in k["swaps"]):
        err.append("swaps 每项要是 {from, to}")
    r = k["rationale"]
    if not isinstance(r, str) or not r.strip() or len(r) > 600:
        err.append("rationale 要有字，最多 600 字")
    if k["ask"] is not None and not isinstance(k["ask"], str):
        err.append("ask 要是字符串或 null")
    return err


def _items(out: dict) -> list[dict]:
    return [x for p in out["pairs"] for x in (p["a"], p["b"]) if x]


def plan(cfg, db, today: date, knobs: dict, kind: str | None = None) -> dict:
    """引擎处方 + 教练旋钮。旋钮有一条不合理就整份不用：抛 KnobError(errors)。"""
    if err := _types(knobs):
        raise KnobError(err)
    out = P.next_session(cfg, db, today, kind, force_deload=knobs["deload_now"])
    if not out["pairs"]:
        raise KnobError(["今天没有排训练"])
    err = []
    for s in knobs["swaps"]:  # 先换动作，后面的组数检查按换完的算
        p, slot = next(((p, c) for p in out["pairs"] for c in ("a", "b") if p[c] and p[c]["id"] == s["from"]), (None, None))
        if not p:
            err.append(f"今天没有 {s['from']} 这项")
            continue
        x = p[slot]
        to = next((a for a in x["alts"] if a["id"] == s["to"]), None)
        if not to:
            err.append(f"{s['to']} 不是 {s['from']} 的替代动作")
            continue
        p[slot] = {**to, "alts": [{k: v for k, v in x.items() if k != "alts"}] + [a for a in x["alts"] if a is not to]}
    vol = P.volume(db, today)
    for m, v in knobs["priority"].items():
        hit = [x for x in _items(out) if x["primary"] == m]
        if not hit:
            err.append(f"今天没有练 {m} 的动作")
        elif v > 0 and any(x["sets"] + 1 > MAX_SETS for x in hit):
            err.append(f"{m} 已经有动作 {MAX_SETS} 组，不能再加")
        elif v > 0 and vol[m] / 4 + len(hit) > WEEKLY_CAP:
            err.append(f"{m} 近 4 周周均 {vol[m] / 4:.0f} 组，再加会超过每周 {WEEKLY_CAP} 组")
    if err:
        raise KnobError(err)
    for m, v in knobs["priority"].items():
        for x in _items(out):
            if x["primary"] == m:
                for y in [x] + x["alts"]:
                    y["sets"] = min(MAX_SETS, max(1, y["sets"] + v))
    if knobs["drop_one_set"] and "tired" not in out:  # 引擎已经因为状态差降过一组：不叠加
        P.drop_one_set(out, db, today, "教练：今天少一组，重量不加")
    else:
        P.remeasure(out)
    out["coach"] = {"knobs": knobs, "rationale": knobs["rationale"], "ask": knobs["ask"]}
    return out
