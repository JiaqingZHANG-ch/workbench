import json
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "tools" / "export_schedule.mjs"
HTML = Path(__file__).parent / "fixtures" / "两周日程表-合成.html"


def run(src, out, *extra):
    return subprocess.run(["node", str(SCRIPT), str(src), str(out), *extra],
                          capture_output=True, text=True, encoding="utf-8")


def test_export_rows_and_format(tmp_path):
    out = tmp_path / "日程.json"
    r = run(HTML, out, "--today", "2026-03-06")
    assert r.returncode == 2, r.stderr  # 写了，但 7 天里只有 2 天
    assert "03-08 没有安排" in r.stderr and "03-06 有课但课前没有出门" in r.stderr
    data = json.loads(out.read_text(encoding="utf-8"))
    assert datetime.fromisoformat(data["updated"]).tzinfo is not None
    assert set(data["days"]) == {"2026-03-06", "2026-03-07"}  # 03-20 超出 7 天
    d = data["days"]["2026-03-06"]
    assert d["head"] == "周五（改）" and d["note"] == "临时改了"
    assert [r[0] for r in d["rows"]] == ["06:00", "06:15", "08:00", "10:00", "19:30", "22:30"]
    assert d["rows"][3] == ["10:00", "12:00", "项目甲", "proj"]  # null 换成 p1.h
    assert d["rows"][4][2] == "项目乙"


def test_weekend_uses_T_E(tmp_path):
    out = tmp_path / "日程.json"
    run(HTML, out, "--today", "2026-03-06")
    rows = json.loads(out.read_text(encoding="utf-8"))["days"]["2026-03-07"]["rows"]
    assert rows[0][2] == "早起" and rows[1][2] == "周末项目"


def test_missing_input_keeps_old_output(tmp_path):
    out = tmp_path / "日程.json"
    out.write_text("OLD", encoding="utf-8")
    r = run(tmp_path / "nope.html", out)
    assert r.returncode != 0
    assert out.read_text(encoding="utf-8") == "OLD"


def test_year_rollover_keeps_january(tmp_path):
    out = tmp_path / "日程.json"
    r = run(HTML, out, "--today", "2026-12-29")
    assert r.returncode == 2, r.stderr
    days = json.loads(out.read_text(encoding="utf-8"))["days"]
    assert sorted(days) == ["2026-12-29", "2027-01-01", "2027-01-03"]  # 01-20 超出 7 天


def test_no_match_fails_and_keeps_old_output(tmp_path):
    out = tmp_path / "日程.json"
    out.write_text("OLD", encoding="utf-8")
    r = run(HTML, out, "--today", "2026-08-01")
    assert r.returncode == 1 and "没匹配" in r.stderr
    assert out.read_text(encoding="utf-8") == "OLD"


@pytest.mark.parametrize("n", ["0", "abc", "-3", "1.5"])
def test_bad_days_rejected(tmp_path, n):
    out = tmp_path / "日程.json"
    out.write_text("OLD", encoding="utf-8")
    r = run(HTML, out, "--today", "2026-03-06", "--days", n)
    assert r.returncode == 1
    assert out.read_text(encoding="utf-8") == "OLD"


def test_clean_day_no_warning(tmp_path):
    r = run(HTML, tmp_path / "日程.json", "--today", "2026-03-07", "--days", "1")
    assert r.returncode == 0 and "警告" not in r.stderr, r.stderr
