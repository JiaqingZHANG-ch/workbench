from datetime import date

import pytest

from workbench import timetable
from workbench.config import Config
from workbench.schedule import today_view, week_view

ICS = """BEGIN:VCALENDAR\r
BEGIN:VTIMEZONE\r
TZID:Europe/Paris\r
BEGIN:STANDARD\r
DTSTART:16010101T030000\r
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU\r
END:STANDARD\r
END:VTIMEZONE\r
BEGIN:VEVENT\r
SUMMARY:CM Systèmes d’exploitation  (INFO302)\r
DESCRIPTION:Salle : B12 204\\n\\nEnseignant : X\r
LOCATION:B12 204\r
DTSTART;TZID="Europe/Paris":20261201T080000\r
DTEND;TZID="Europe/Paris":20261201T100000\r
STATUS:CONFIRMED\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:TP Systèmes d’exploitation  (ctre Exemple) (INFO302)\r
DTSTART:20261203T070000Z\r
DTEND:20261203T090000Z\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:CC2 Théorie de l’information (INFO301)\r
LOCATION:EN 2\r
 12\r
DTSTART;TZID="Europe/Paris":20261208T101500\r
DTEND;TZID="Europe/Paris":20261208T121500\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:Cours annulé\r
STATUS:CANCELLED\r
DTSTART;TZID="Europe/Paris":20261209T101500\r
DTEND;TZID="Europe/Paris":20261209T121500\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:Déjà passé\r
DTSTART;TZID="Europe/Paris":20261120T101500\r
DTEND;TZID="Europe/Paris":20261120T121500\r
END:VEVENT\r
END:VCALENDAR\r
"""
TODAY = date(2026, 11, 29)


def cfg(tmp_path) -> Config:
    return Config(tmp_path / "none.json", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def test_parse_cleans_titles_times_and_skips_cancelled():
    cs = timetable.parse_ics(ICS)
    assert [c["title"] for c in cs] == ["Déjà passé", "CM Systèmes d’exploitation", "TP Systèmes d’exploitation (ctre Exemple)",
                                        "CC2 Théorie de l’information"]
    assert cs[2]["start"] == "08:00"  # 07:00Z = 巴黎 08:00（冬令时）
    assert cs[3]["room"] == "EN 212"  # 续行接回去


def test_rrule_in_event_is_refused():
    with pytest.raises(ValueError, match="重复规则"):
        timetable.parse_ics(ICS.replace("STATUS:CONFIRMED", "RRULE:FREQ=WEEKLY"))


def test_save_keeps_future_and_feeds_solver_fixed(tmp_path):
    c = cfg(tmp_path)
    data = timetable.save(c, ICS, today=TODAY)
    assert len(data["classes"]) == 3  # 11-20 那节过去了
    assert timetable.fixed(c, date(2026, 12, 3)) == [{"id": "class-0800", "title": "TP Systèmes d’exploitation (ctre Exemple)",
                                                       "start": "08:00", "end": "10:00", "where": "other", "kind": "class"}]
    assert timetable.fixed(c, date(2026, 12, 8))[0]["kind"] == "exam"
    assert list(timetable.weeks(c)) == ["2026-11-30", "2026-12-07"]


def test_empty_export_does_not_wipe_old(tmp_path):
    c = cfg(tmp_path)
    timetable.save(c, ICS, today=TODAY)
    with pytest.raises(ValueError):
        timetable.save(c, "BEGIN:VCALENDAR\nEND:VCALENDAR", today=TODAY)
    assert len(timetable.load(c)["classes"]) == 3


def test_unplanned_days_show_timetable_classes(tmp_path):
    c = cfg(tmp_path)
    timetable.save(c, ICS, today=TODAY)
    days = week_view(c, date(2026, 12, 1))["days"]
    assert days[0]["source"] == "timetable" and days[0]["rows"] == [["08:00", "10:00", "CM Systèmes d’exploitation · B12 204", "class"]]
    assert days[1]["rows"] == []  # 12-02 没课
    from datetime import datetime
    assert today_view(c, datetime(2026, 12, 1, 7, 0))["next"][0] == "08:00"
