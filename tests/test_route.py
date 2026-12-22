import json
from datetime import date

import pytest

from workbench import code_course, lessons, route
from workbench.config import Config


def cfg(tmp_path):
    return Config(tmp_path / "s.json", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V",
                  map_progress_json=tmp_path / "4" / "进度.json")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """编码课 py01 过了（第1级）、py60 没过（第6级）；AI 课 p1 还没写、p2 写好没学"""
    c = cfg(tmp_path)
    code = {"py01": {"status": "passed", "level": "第1级"}, "py60": {"status": "new", "level": "第6级"}}
    ai = {"p2": "上下文窗口"}
    mins = {}
    done = {}
    monkeypatch.setattr(code_course, "list_all", lambda cfg, exps: [{"id": k, "title": "课" + k, **v} for k, v in code.items()])

    def get(lid, cfg=None):
        if lid not in ai:
            raise lessons.NotReady(lid)
        return {"title": ai[lid], "min": mins.get(lid)}
    monkeypatch.setattr(lessons, "get", get)
    monkeypatch.setattr(lessons, "_done", lambda cfg: done)

    def write(text):
        p = route.path(c)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    write.mins = mins
    return c, code, done, write


def checks(c, d):
    route.checks_path(c).write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")


NOTE = """# 学习路线
说明
## 第1周 ｜ 让模型跑起来 ｜ 2026-11-30
目标：本机和云端各跑通一次
- code:py01 print
- ai:p2
- wf:w1-read 读懂调本地模型那段（90）
## 第2周 ｜ 看懂 Transformer ｜ 2026-12-07
目标：看懂在算什么
- code:py60
- iv:w2-pitch 用法语讲 1 分钟（30）
"""
MON, SAT = date(2026, 11, 30), date(2026, 12, 5)


def test_weeks_parse_title_goal_minutes(world):
    c, _, _, write = world
    write(NOTE)
    out = route.status(c, [], MON)
    w1, w2 = out["weeks"]
    assert (w1["n"], w1["title"], w1["start"], w1["goal"]) == (1, "让模型跑起来", "2026-11-30", "本机和云端各跑通一次")
    assert [s["min"] for s in w1["steps"]] == [60, 25, 90]
    assert w1["min_plan"] == 175 and w1["min_done"] == 60 and w1["by_kind"]["code"] == [60, 60]
    assert w1["steps"][2]["note"] == "读懂调本地模型那段" and w1["steps"][2]["href"] == ""
    assert w2["steps"][0]["tag"] == "面试题型"


def test_note_min_overrides_default(world):
    c, _, _, write = world
    write.mins["p2"] = 40
    write(NOTE)
    assert route.status(c, [], MON)["weeks"][0]["steps"][1]["min"] == 40


def test_next_is_first_ready_undone_and_sets_week(world):
    c, _, _, write = world
    write(NOTE)
    out = route.status(c, [], MON)
    assert out["next"]["id"] == "p2" and out["week"] == 1


def test_next_skips_unready_into_next_week(world):
    c, _, _, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- code:py01\n- ai:p1\n## 第2周 ｜ 乙 ｜ 2026-12-07\n- code:py60\n")
    out = route.status(c, [], MON)
    assert out["next"]["id"] == "py60" and out["week"] == 2 and not out["stuck"] and out["missing"] == ["p1"]


def test_wf_done_comes_from_checks(world):
    c, _, _, write = world
    write(NOTE)
    checks(c, {"w1-read": "2026-11-30"})
    assert route.status(c, [], MON)["weeks"][0]["steps"][2]["done"] is True


def test_bad_checks_file_reads_as_empty_but_toggle_keeps_it(world):
    # 显示时坏文件当空；打勾时不能把它当空再整份覆盖，不然之前的勾全没了
    c, _, _, write = world
    write(NOTE)
    checks(c, "{坏")
    assert route.status(c, [], MON)["weeks"][0]["steps"][2]["done"] is False
    with pytest.raises(ValueError):
        route.toggle(c, "w1-read", MON)
    assert route.checks_path(c).read_text(encoding="utf-8") == "{坏"


def test_toggle_flips_and_rejects_unknown(world):
    c, _, _, write = world
    write(NOTE)
    assert route.toggle(c, "w2-pitch", MON) is True and route.toggle(c, "w2-pitch", MON) is False
    for bad in ("py01", "nope"):
        with pytest.raises(KeyError):
            route.toggle(c, bad, MON)


def test_steps_before_first_week_are_stray(world):
    c, _, _, write = world
    write("- code:py01\n## 第1周 ｜ 甲 ｜ 2026-11-30\n- ai:p2\n")
    out = route.status(c, [], MON)
    assert out["stray"] == ["py01"] and [s["id"] for s in out["steps"]] == ["p2"]


def test_week_header_accepts_ascii_bar(world):
    c, _, _, write = world
    write("## 第1周 | 甲 | 2026-11-30\n- ai:p2\n")
    assert route.status(c, [], MON)["weeks"][0]["title"] == "甲"


def test_today_weekday_fills_budget(world):
    c, _, _, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- ai:p2\n- wf:a 甲（30）\n- wf:b 乙（30）\n- wf:c 丙（30）\n")
    out = route.status(c, [], MON)  # 工作日预算 60：25 + 30 = 55 < 60，再加 30 达标后停（不超 3 步）
    assert out["budget"] == 60 and [s["id"] for s in out["today"]] == ["p2", "a", "b"]


def test_today_weekend_budget_and_runs_out(world):
    c, _, done, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- ai:p2\n- wf:a 甲（30）\n")
    out = route.status(c, [], SAT)
    assert out["budget"] == 90 and [s["id"] for s in out["today"]] == ["p2", "a"]
    done["p2"] = True
    checks(c, {"a": "2026-12-05"})
    out = route.status(c, [], SAT)
    assert out["today"] == [] and out["next"] is None


def test_video_step_extracts_youtube_timestamp_url(world):
    c, _, _, write = world
    write("## 第3周 ｜ RAG ｜ 2026-12-14\n- wf:v03 看《RAG》youtu.be/psLc-46GqY0 片段 23:28–29:25（30）\n")
    out = route.status(c, [], MON)
    assert out["weeks"][0]["steps"][0]["video_url"] == "https://youtu.be/psLc-46GqY0?t=1408"


def test_video_step_title_drops_link_and_keeps_clip_apart(world):
    c, _, _, write = world
    write("## 第5周 ｜ 评测 ｜ 2026-12-14\n- wf:v05 看《Eval》youtu.be/8fNP4N46RRo 片段 28:00–54:06：当评委的三种偏差（35）\n"
          "- wf:v06 看《LoRA》youtu.be/DhRoTONcyZE 全片：为什么两个小矩阵就够（15）\n- wf:v07 看《RAG》youtu.be/psLc-46GqY0 片段 1:00–2:00 切块\n"
          "- wf:v08 看《RAG》youtu.be/psLc-46GqY0 片段 3:00–4:10 切块 + 48:42–1:02:34 混合检索（30）\n- wf:v09 看《RAG》youtu.be/psLc-46GqY0 片段 1:00–2:00（30）\n")
    s = route.status(c, [], MON)["weeks"][0]["steps"]
    assert [(x["title"], x["clip"]) for x in s] == [("看《Eval》：当评委的三种偏差", "片段 28:00–54:06"),
                                                    ("看《LoRA》：为什么两个小矩阵就够", "全片"), ("看《RAG》：切块", "片段 1:00–2:00"),
                                                    ("看《RAG》：切块、混合检索", "片段 3:00–4:10 + 48:42–1:02:34"), ("看《RAG》", "片段 1:00–2:00")]
    assert not any("youtu" in x["title"] for x in s)


def test_code_ability_counts_whole_course_like_code_page(world, monkeypatch):
    """11-30：学习页、主页、#/code 三处同一份——整门编码课（不只路线里排到的课），级数照 #/code 的路线图（含还没出课的级）"""
    c, code, _, write = world
    code["py40"] = {"status": "passed", "level": "第4级"}  # 不在路线里，也要算
    monkeypatch.setattr(code_course, "levels", lambda cfg, exps: [
        {"n": 1, "n_passed": 1, "lessons": [code["py01"]]}, {"n": 4, "n_passed": 1, "lessons": [code["py40"]]},
        {"n": 6, "n_passed": 0, "lessons": [code["py60"]]}, {"n": 7, "n_passed": 0, "lessons": []}])
    write(NOTE)
    out = route.status(c, [{"done": True}, {"done": False}], MON)
    assert out["code"] == {"passed": 2, "total": 3, "labs": 1,
                           "levels": [{"n": 1, "passed": 1, "total": 1}, {"n": 4, "passed": 1, "total": 1},
                                      {"n": 6, "passed": 0, "total": 1}, {"n": 7, "passed": 0, "total": 0}]}
    assert out["feedback"]["passed"] == out["code"]["passed"]


def test_duplicate_id_counts_once(world):
    c, _, _, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- code:py01\n- code:py01\n")
    out = route.status(c, [], MON)
    assert out["dup"] == ["py01"] and out["total"] == 1


def test_missing_file_has_full_empty_shape(world):
    out = route.status(world[0], [], MON)
    assert out["error"] and out["weeks"] == [] and out["today"] == [] and out["budget"] == 120
    assert out["code"] == {"passed": 0, "total": 0, "labs": 0, "levels": []} and out["next"] is None


def test_stray_id_still_counts_inside_week(world):
    c, _, _, write = world
    write("- code:py01\n## 第1周 ｜ 甲 ｜ 2026-11-30\n- code:py01\n")
    out = route.status(c, [], MON)
    assert out["stray"] == ["py01"] and out["dup"] == [] and [s["id"] for s in out["steps"]] == ["py01"]


def test_check_api_toggles_and_404(world, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    c, _, _, write = world
    write(NOTE)
    monkeypatch.setattr(api, "load_config", lambda: c)
    t = TestClient(api.app)
    assert t.post("/api/route/check/w1-read").json() == {"id": "w1-read", "done": True}
    assert t.post("/api/route/check/w1-read").json() == {"id": "w1-read", "done": False}
    r = t.post("/api/route/check/py01")
    assert r.status_code == 404 and "路线里没有" in r.json()["detail"]


def test_no_week_header_is_error(world):
    c, _, _, write = world
    write("- code:py01\n- ai:p2\n")
    out = route.status(c, [], MON)
    assert "周头" in out["error"] and out["weeks"] == [] and out["next"] is None


# ---- 首页路线卡的反馈（用户 11-28 选了 B 版）----
def test_feedback_counts_steps_done_before_first_week(world):
    c, code, _, write = world
    write(NOTE)
    fb = route.status(c, [], date(2026, 11, 28))["feedback"]
    assert fb["ahead"] == 1          # py01 在第 1 周开始前就过了
    assert route.status(c, [], MON)["feedback"]["ahead"] == 0


def test_feedback_hard_lists_lessons_with_two_or_more_first_guess_wrongs(world, monkeypatch):
    c, _, _, write = world
    write(NOTE)
    monkeypatch.setattr(code_course, "_state", lambda cfg: {
        "py01": {"quiz": True, "wrong": [{"q": 1}, {"q": 2}]}, "py60": {"quiz": True, "wrong": [{"q": 1}]}})
    assert route.status(c, [], MON)["feedback"]["hard"] == [{"id": "py01", "title": "课py01", "wrong": 2}]


def test_feedback_peeked_counts_passed_lessons_with_a_looked_answer(world):
    c, _, _, write = world
    write(NOTE)
    fb = route.status(c, [{"lesson": "py01", "peeked": True}, {"lesson": "py60", "peeked": True}], MON)["feedback"]
    assert (fb["passed"], fb["peeked"]) == (1, 1)   # py60 没过关，不算


def test_project_step_links_to_its_lab_and_is_done_when_green(world):
    # 用户 11-29：项目步点得开。wf:pjNN-k 对应练习场里 pjNN-k-名字 那个实验；没出实验算待补，检查绿了算做完
    c, _, _, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- wf:pj01-1 读懂老师那段（60）\n- wf:pj01-2 本机模型出口（120）\n- wf:w1-talk 录一段演示（30）\n")
    lab = {"id": "pj01-1-读懂AI老师怎么调Claude", "lesson": "pj01", "done": None, "redo": False}
    s1, s2, s3 = route.status(c, [lab], MON)["weeks"][0]["steps"]
    assert (s1["ready"], s1["done"], s1["href"], s1["title"], s1["min"]) == (True, False, "#/project?id=pj01-1", "读懂老师那段", 60)
    assert s2["ready"] is False and s3["ready"] is True and s3["href"] == ""
    assert route.status(c, [{**lab, "done": "2026-11-30"}], MON)["weeks"][0]["steps"][0]["done"] is True
    assert route.status(c, [{**lab, "done": "2026-11-30", "redo": True}], MON)["weeks"][0]["steps"][0]["done"] is False


# ---- 12-22：一周一站的短名、选学周、只算必学的进度 ----
@pytest.mark.parametrize("head", ["目标：会跑\n短名：起步", "短名: 起步\n\n目标: 会跑"])
def test_short_name_and_goal_in_any_order(world, head):
    c, _, _, write = world
    write(f"## 第1周 ｜ 甲 ｜ 2026-11-30\n{head}\n- code:py01\n短名：太晚了\n## 第2周 ｜ 乙 ｜ 2026-12-07\n- code:py60\n")
    a, b = route.status(c, [], MON)["weeks"]
    assert (a["short"], a["goal"]) == ("起步", "会跑")
    assert (b["short"], b["goal"]) == ("", "")  # 没写就是空；第一步后面的不认


def test_optional_weeks_stay_out_of_core_progress(world):
    c, _, _, write = world
    write("## 第1周 ｜ 甲 ｜ 2026-11-30\n- code:py01\n- code:py60\n## 第2周 ｜ 选学：乙 ｜ 2026-12-07\n- wf:x1 看（30）\n- ai:p2\n"
          "## 第3周 ｜ 不是选学 ｜ 2026-12-14\n- iv:x2 说（30）\n")
    checks(c, {"x1": "2026-12-08"})
    out = route.status(c, [], MON)
    assert [w["optional"] for w in out["weeks"]] == [False, True, False]
    assert (out["core_done"], out["core_total"]) == (1, 3)
    assert (out["done"], out["total"]) == (2, 5)  # 原来的两个数含义不变


def test_core_progress_is_there_even_without_a_route(world):
    c, _, _, write = world
    out = route.status(c, [], MON)
    assert (out["core_done"], out["core_total"]) == (0, 0)
    write("没有周头\n")
    assert route.status(c, [], MON)["core_total"] == 0
