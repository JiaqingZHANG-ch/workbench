import pytest

from workbench.gym.progress import deload_next_week, next_load, pain_stop_muscles, should_add_weight
from workbench.gym.rules import Exercise, Prescription
from workbench.gym.store import SetLog



def ex(step, lower=False):
    return Exercise("t", "t", "t", "chest", [], "h_push", "machine", "compound", lower, step, "t")


def rx(lo=8, hi=12):
    return Prescription("t", 3, lo, hi, 2)


def sess(w, *reps):
    return [SetLog("t", i + 1, w, r, False) for i, r in enumerate(reps)]


def test_first_time_no_weight():
    r = next_load(ex(2), rx(), [], None)
    assert r.weight is None and (r.rep_low, r.rep_high) == (8, 12)
    assert r.reason == "第一次：选一个能做到 12 次、还留 2 次力气的重量"


@pytest.mark.parametrize("step,lower,w,want", [(2, False, 40, 42), (2.5, False, 100, 102.5), (2.5, True, 100, 105)])
def test_all_sets_hit_top_adds_upper_2_5pct_or_step(step, lower, w, want):
    r = next_load(ex(step, lower), rx(), [sess(w, 12, 12, 12)], None)
    assert r.weight == want


def test_increment_rounds_up_to_step_multiple():
    # 60 kg 上肢 step 2.5：2.5% = 1.5 -> max(2.5, 1.5) = 2.5；80 kg 下肢 step 3：5% = 4 -> 向上取 6
    assert next_load(ex(2.5), rx(), [sess(60, 12, 12)], None).weight == 62.5
    assert next_load(ex(3, True), rx(), [sess(80, 12, 12)], None).weight == 86


def test_not_all_top_same_weight():
    r = next_load(ex(2), rx(), [sess(40, 12, 12, 10)], None)
    assert r.weight == 40 and r.rep_high == 12
    assert r.reason == "同重量，争取比上次多做 1 次"


def test_big_step_widens_range():
    r = next_load(ex(2), rx(), [sess(8, 12, 12, 12)], None)  # 2/8 = 25%
    assert r.weight == 8 and r.rep_high == 15


def test_big_step_not_all_top_keeps_range():
    r = next_load(ex(2), rx(), [sess(8, 12, 12, 11)], None)
    assert r.weight == 8 and r.rep_high == 12


def test_big_step_adds_after_widened_top():
    assert next_load(ex(2), rx(), [sess(8, 15, 15, 15)], None).weight == 10


def test_two_fails_drop_10pct():
    r = next_load(ex(2.5), rx(), [sess(50, 8, 7, 8), sess(50, 8, 6, 8)], None)
    assert r.weight == 45 and (r.rep_low, r.rep_high) == (8, 12)


def test_two_fails_rounds_down():
    assert next_load(ex(2.5), rx(), [sess(52.5, 7, 8), sess(52.5, 7, 8)], None).weight == 45  # 47.25 向下取 2.5 的倍数


def test_one_fail_does_not_drop():
    assert next_load(ex(2.5), rx(), [sess(50, 8, 8), sess(50, 8, 6)], None).weight == 50


def test_long_break_minus_10pct():
    assert next_load(ex(2.5), rx(), [sess(50, 10, 9)], 14).weight == 45
    assert next_load(ex(2.5), rx(), [sess(50, 10, 9)], 13).weight == 50


def test_long_break_after_increase():
    # 100 下肢 step 2.5 加到 105，再 ×0.9 = 94.5 向下取 92.5
    assert next_load(ex(2.5, True), rx(), [sess(100, 12, 12)], 20).weight == 92.5


def test_deload_every_6_weeks_and_on_3_fails():
    assert deload_next_week(6, 0, 3) and deload_next_week(12, 0, 3)
    assert not deload_next_week(5, 0, 3) and not deload_next_week(7, 2, 3)
    assert deload_next_week(3, 3, 3)


def test_zero_week_counts_as_deload():
    assert deload_next_week(2, 0, 0)


def test_pain_two_sessions_stops_muscle():
    r = pain_stop_muscles({"chest": [True, True], "back": [True, False], "abs": [True], "quads": []})
    assert r == {"chest"}


def test_bodyweight_never_gets_weight_increase(monkeypatch):
    monkeypatch.setattr("workbench.gym.progress.should_add_weight", lambda *a: True)  # 只在这一个测试里
    e = Exercise("t", "t", "t", "abs", [], "core", "bodyweight", "isolation", False, 2.5, "t")
    r = next_load(e, rx(), [sess(0, 12, 12, 12)], None)
    assert r.weight == 0 and "加" not in r.reason
    assert next_load(ex(2.5), rx(), [sess(40, 12, 12, 12)], None).weight == 42.5  # 对照：非自重照加


def test_deload_keeps_weight_even_when_d5_or_d1_would_change_it(monkeypatch):
    monkeypatch.setattr("workbench.gym.progress.should_add_weight", lambda *a: True)
    assert next_load(ex(2.5), rx(), [sess(40, 12, 12, 12)], None, deload=True).weight == 40
    assert next_load(ex(2.5), rx(), [sess(50, 8, 6, 8), sess(50, 8, 6, 8)], None, deload=True).weight == 50


def test_should_add_weight_helper():
    assert should_add_weight(sess(40, 12, 12, 12), 12)
    assert not should_add_weight(sess(40, 12, 12, 11), 12)


def bw(step=1):
    return Exercise("t", "t", "t", "back", [], "v_pull", "bodyweight", "compound", False, step, "t")


def test_bodyweight_zero_stays_zero_after_two_weeks_off():
    # 引体不挂重量做了 4×8，隔 15 天：减 10% 还是 0，不能变成「挂 1 kg」
    assert next_load(bw(), rx(6, 10), [sess(0, 8, 8, 8, 8)], 15).weight == 0


def test_bodyweight_small_added_weight_can_drop_to_zero():
    # 挂 1 kg 连续两次没到下限：减 10% 往下取到 0，而不是卡在 1 kg
    assert next_load(bw(), rx(6, 10), [sess(1, 5, 5), sess(1, 5, 5)], None).weight == 0
