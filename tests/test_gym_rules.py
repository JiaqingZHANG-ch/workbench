from workbench.gym.rules import MUSCLES, load_exercises

EX = load_exercises()


def test_every_exercise_has_valid_alt_and_pattern():
    patterns = set("h_push h_pull v_push v_pull elbow_flex elbow_ext knee_ext knee_flex "
                   "squat hinge lunge lateral_raise rear_delt calf core".split())
    for e in EX.values():
        assert e.alt in EX and e.alt != e.id, e.id
        # 店里没有就换同部位的动作；核心动作之间可以互换（腹斜肌只有伐木一个动作）
        assert EX[e.alt].primary == e.primary or e.pattern == EX[e.alt].pattern == "core", e.id
        assert e.pattern in patterns and e.primary in MUSCLES
        assert e.kind in ("compound", "isolation", "small")
