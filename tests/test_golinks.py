import json
from urllib.parse import quote
import subprocess
from pathlib import Path

MOD = (Path(__file__).parent.parent / "web" / "golinks.js").as_uri()
WEIGHTS = [
    {"name": "信息论", "code": "INFO301 Théorie de l’information"},
    {"name": "操作系统", "code": "INFO302 Systèmes d’exploitation"},
    {"name": "IoT 项目", "code": "Internet des objets（⚠️推断）"},
]


def links(row):
    js = (f"import {{ goLinks }} from {json.dumps(MOD)};"
          f"console.log(JSON.stringify(goLinks({json.dumps(row)}, {{ weights: {json.dumps(WEIGHTS)} }})));")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def hrefs(row, **kw):
    return [x["href"] for x in links(row, **kw)]


def test_gym_goes_to_train():
    assert hrefs(["08:00", "10:30", "健身：肩 + 三头 + 腹（递减组）", "must"]) == ["#/gym/train"]


def test_not_gym_in_parentheses():
    # 「（今天不健身）」只是备注，不是这件事本身
    assert hrefs(["19:30", "20:00", "读论文（今天不健身）", "proj"]) == []


def test_life_rows_get_nothing():
    assert hrefs(["18:30", "19:15", "健身完吃饭", "life"]) == []


def test_ai_map():
    assert hrefs(["19:30", "21:30", "学习地图：学一天的内容", "proj"]) == ["#/learn"]


def test_every_course_mentioned():
    row = ["19:15", "19:45", "复习今天的课：CM 操作系统、CM Théorie de l'information", "must"]
    assert hrefs(row) == ["#/review?c=%E4%BF%A1%E6%81%AF%E8%AE%BA", "#/review?c=%E6%93%8D%E4%BD%9C%E7%B3%BB%E7%BB%9F"]


def test_note_opens_in_workbench():
    row = ["15:00", "16:00", "改 [[2026-11-22｜设计｜个人工作台|设计稿]]", "proj"]
    assert hrefs(row) == ["#/note?n=2026-11-22%EF%BD%9C%E8%AE%BE%E8%AE%A1%EF%BD%9C%E4%B8%AA%E4%BA%BA%E5%B7%A5%E4%BD%9C%E5%8F%B0"]


def test_unknown_gets_nothing():
    assert links(["10:45", "12:45", "投简历", "proj"]) == []


def test_coding_course():
    assert hrefs(["07:50", "08:30", "编码课：c1 变量", "proj"]) == ["#/code"]
    assert hrefs(["07:50", "08:50", "编码课 40 分钟 + AI 学习 20 分钟", "proj"]) == ["#/code", "#/learn"]


def test_route_code_lesson():
    assert "#/code?id=py12" in hrefs(["08:00", "09:00", "学习路线：找最大值（py12）", "must"])


def test_route_ai_lesson():
    assert "#/lesson?id=p2" in hrefs(["08:00", "09:00", "学习路线：上下文窗口（p2）", "must"])
    assert "#/lesson?id=w17d3" in hrefs(["08:00", "09:00", "学习路线：先建评测集（w17d3）（1 小时）", "must"])


def test_route_without_id_goes_to_code():
    assert hrefs(["08:00", "09:00", "学习路线（1 小时）", "must"]) == ["#/code"]


def test_route_other_ai_lines():
    assert "#/lesson?id=b3" in hrefs(["08:00", "09:00", "学习路线：工作台实战（b3）", "must"])
    assert "#/lesson?id=s2" in hrefs(["08:00", "09:00", "学习路线：数据项目（s2）", "must"])


def test_route_project_id():
    assert hrefs(["16:30", "18:30", "学习路线：照工作台的 AI 老师，自己写一次调 Claude（pj01-1）（2 小时）", "must"]) == ["#/project?id=pj01-1"]
    assert hrefs(["08:00", "09:00", "学习路线：找最大值（py12）", "must"]) == ["#/code?id=py12"]


def test_course_path_in_parentheses():
    # 12-02：课名只写在括号里的路径中，以前括号整个被去掉，CC3 那行点开没有入口
    row = ["08:00", "09:00", "CC3 真题（1 小时）：先限时 20 分钟做第一道往年真题（02-课程/操作系统/CC3真题讲义/），做完对答案", "must"]
    assert links(row) == [
        {"href": "#/note?n=" + quote("02-课程/操作系统/CC3真题讲义", safe=""), "text": "打开「CC3真题讲义」→"},
        {"href": "#/review?c=" + quote("操作系统"), "text": "去「操作系统」复习 →"},
    ]
