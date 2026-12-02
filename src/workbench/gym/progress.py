"""下次重量（双重渐进 D1–D7、A1、E3）。纯函数，无随机、无大模型。"""
import math
from dataclasses import dataclass

from workbench.gym.rules import Exercise, Prescription
from workbench.gym.store import SetLog

EPS = 1e-9


@dataclass
class Load:
    weight: float | None
    rep_low: int
    rep_high: int
    reason: str


def _up(x: float, step: float) -> float:
    return round(math.ceil(x / step - EPS) * step, 4)


def _down(x: float, step: float, floor: float | None = None) -> float:
    """往下取到一档的整数倍；最少一档。自重动作的附加重量可以减到 0（floor=0）。"""
    return round(max(step if floor is None else floor, math.floor(x / step + EPS) * step), 4)


def should_add_weight(last_sets: list[SetLog], rep_high: int) -> bool:
    """D1 的判断：上次这个动作的每一组，次数都达到 rep_high 了吗？"""
    return bool(last_sets) and all(s.reps >= rep_high for s in last_sets)  # 没有记录不加；差一次也不加


def next_load(ex: Exercise, rx: Prescription, hist: list[list[SetLog]],
              days_since_last_any: int | None, deload: bool = False) -> Load:
    lo, hi = rx.rep_low, rx.rep_high
    if not hist:
        return Load(None, lo, hi, f"第一次：选一个能做到 {hi} 次、还留 2 次力气的重量")
    last = hist[0]
    w = max(s.weight for s in last)
    step = ex.step_kg
    bodyweight = ex.equipment == "bodyweight"
    if w <= 0 and not bodyweight:  # 坏数据（0 kg）：当作没有可用历史，不除零
        return Load(None, lo, hi, f"第一次：选一个能做到 {hi} 次、还留 2 次力气的重量")

    if deload:  # D6：减量周重量不变（组数、RIR 由 build_session 管）
        why = "减量周：重量不变"
    elif w > 0 and len(hist) >= 2 and all(any(s.reps < lo for s in h) for h in hist[:2]):  # D5
        w, why = _down(w * 0.9, step, 0 if bodyweight else None), "连续两次有组没到下限，减 10%"
    elif not bodyweight and should_add_weight(last, hi):  # D1；自重动作不给加重建议
        if w > 0 and step / w > 0.10 and not should_add_weight(last, hi + 3):  # D4
            hi += 3
            why = f"一档 {step:g} kg 超过 10%，先不加重，次数上限放宽到 {hi}"
        else:
            inc = _up(max(step, w * (0.05 if ex.lower else 0.025)), step)
            w, why = w + inc, f"上次每组都做满 {hi} 次，加 {inc:g} kg"
    else:  # D3
        why = "同重量，争取比上次多做 1 次"

    if days_since_last_any is not None and days_since_last_any >= 14:  # A1
        w, why = _down(w * 0.9, step, 0 if bodyweight else None), why + "；休息超过两周，再减 10%"
    return Load(w, lo, hi, why)


def deload_next_week(weeks_trained: int, d5_count_this_week: int, n_this_week: int) -> bool:
    return n_this_week == 0 or (weeks_trained > 0 and weeks_trained % 6 == 0) or d5_count_this_week >= 3


def pain_stop_muscles(db_hist_by_muscle: dict[str, list[bool]]) -> set[str]:
    """每个肌群的列表是最近在前的各次课是否标痛；最近两次都痛就停（E3）。"""
    return {m for m, h in db_hist_by_muscle.items() if len(h) >= 2 and h[0] and h[1]}
