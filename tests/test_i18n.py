"""界面法语 + 中文（web/i18n.js 的 tr）：认得的界面文字给法语，日程内容这类认不得的不动。"""
import json
import re
import subprocess
from pathlib import Path

MOD = (Path(__file__).parent.parent / "web" / "i18n.js").as_uri()


def tr(*texts):
    js = (f"import {{ tr }} from {json.dumps(MOD)};"
          f"console.log(JSON.stringify({json.dumps(list(texts))}.map(tr)));")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_exact_labels_and_number_templates():
    assert tr("今天", "完成 3 / 7", "3 组 × 8–12 次", "课 2.5 小时") == [
        "Aujourd'hui", "Fait 3 / 7", "3 séries × 8–12 reps", "Cours 2.5 h"]


def test_dates_use_french_weekdays_and_months():
    assert tr("11月24日 · 周二", "2026 年 11 月 24 日 · 星期二", "周日 30") == [
        "mar. 24 nov.", "mardi 24 novembre 2026", "dim. 30"]


def test_prefix_keeps_the_content_and_unknown_text_is_left_alone():
    assert tr("没记上：网络断了", "复习 TP4 的排序算法", "hello", "") == ["Pas noté : 网络断了", None, None, None]


def test_french_review_day_heading():
    assert tr("1 天前 · 11 月 24 日", "7 天前 · 11 月 18 日", "句", "复习过了") == ["Hier · 24 nov.", "Il y a 7 jours · 18 nov.", "fautes", "Revu"]


def test_schedule_meta_line_translates_only_the_kind():
    assert tr("18:15 – 18:45 · 习惯", "AI 学习 1 小时", "还剩 26:37") == ["18:15 – 18:45 · Habitude", None, "Reste 26:37"]


# ---- 11-26：翻译按钮可选 English ----
def tr_en(*texts):
    js = (f"import {{ tr }} from {json.dumps(MOD)};"
          f"console.log(JSON.stringify({json.dumps(list(texts))}.map(t => tr(t, 'en'))));")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_english_exact_dates_prefix_and_templates():
    assert tr_en("今天", "11月24日 · 周二", "2026 年 11 月 24 日 · 星期二", "没记上：网络断了", "hello") == [
        "Today", "Tue 24 Nov", "Tuesday 24 November 2026", "Not saved: 网络断了", None]
    fr, en = tr("完成 3 / 7")[0], tr_en("完成 3 / 7")[0]
    assert fr == "Fait 3 / 7" and "3" in en and "7" in en and en != fr


def test_every_label_has_english():
    js = (f"import {{ EXACT, TEMPLATES }} from {json.dumps(MOD)};"
          f"import {{ EN, EN_TPL }} from {json.dumps(MOD.replace('i18n.js', 'i18n-en.js'))};"
          "const miss = Object.keys(EXACT).filter(k => !EN[k]).concat(TEMPLATES.map(t => t[0]).filter(k => !EN_TPL[k]));"
          "console.log(JSON.stringify(miss));")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == []


def test_fitness_review_messages_translated():
    xs = ("起点体重要比目标中间值重", "不能记以后的体重", "睡得少：重量不加", "还没设目标，不知道一瓶多少毫升")
    assert None not in tr(*xs) and None not in tr_en(*xs)


def test_week_page_has_no_nutrition_badge():
    # 本周页当天简报不放营养标签，从标题认数会认错
    src = (Path(__file__).parent.parent / "web" / "pages" / "week.js").read_text(encoding="utf-8")
    assert re.findall(r"kcal|g prot|L eau", src) == []
