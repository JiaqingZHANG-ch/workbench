import json

import pytest

from workbench import ai_graph


def lessons(w, dim=None):
    out = [{"id": f"w{w}d{d}", "w": w, "d": d, "min": 90, "title": f"第{w}周第{d}课 it's", "who": "self", "kp": f"要点{w}-{d}", "mc": [{"q": "x", "dim": "cs"}]} for d in (1, 2)]
    if dim:
        for l in out:
            l["dim"] = dim
    return out


# 照真实文件的样子：课程在 JSON.parse('…') / JSON.parse(`…`) 里（JS 字符串转义），线、周、里程碑是压缩后的 JS 对象
def fake_html():
    w1 = json.dumps(lessons(1, "cs"), ensure_ascii=False, separators=(",", ":")).replace("\\", "\\\\").replace("'", "\\'")
    w2 = json.dumps(lessons(2), ensure_ascii=False, separators=(",", ":"))  # 没写 dim：按周归线（≤4 周 = cs）
    w3 = json.dumps(lessons(3, "meta"), ensure_ascii=False, separators=(",", ":"))
    return ("<script>const Mt=[{id:\"cs\",name:\"编程基础\",short:\"编程基础\"},{id:\"meta\",name:\"AI 协作元知识\",short:\"元知识\"}];"
            "qp={w:1,phase:1,hours:\"8 小时\",name:\"Git 与仓库\",goal:\"自己完成一次提交。\",deliver:\"x\"},"
            "qq={w:2,phase:1,hours:\"8 小时\",name:\"读报错\",goal:\"先读最后一行。\",deliver:\"x\"},"
            "qr={w:3,phase:2,hours:\"8 小时\",name:\"给模型的\\\"上下文\\\"\",goal:\"写 CLAUDE.md。\",deliver:\"x\"},"
            f"A=JSON.parse('{w1}'),B=JSON.parse(`{w2}`),C=JSON.parse(`{w3}`);"
            "ho=[{id:\"git\",name:\"第一次提交\",on:!!u.done.w1d2},{id:\"redgreen\",name:\"红灯变绿\",on:!!u.done.w3d2||!!u.done.w2d2}]</script>")


def test_raw_lessons_reads_both_string_kinds():
    ls = ai_graph.raw_lessons(fake_html())
    assert [l["id"] for l in ls] == ["w1d1", "w1d2", "w2d1", "w2d2", "w3d1", "w3d2"]
    assert ls[0]["title"] == "第1周第1课 it's" and "dim" not in ls[2]


def test_broken_lesson_data_raises():
    with pytest.raises(ai_graph.GraphError):
        ai_graph.raw_lessons(fake_html().replace('"title"', '"title', 1))
