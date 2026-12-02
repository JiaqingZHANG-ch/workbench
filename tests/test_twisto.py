from datetime import datetime

from workbench import twisto


def row(planned, real, line="6A", state=None, stop="Caen-Exemple"):
    return {"horaire_depart_theorique": planned, "horaire_de_depart_reel": real, "ligne": line,
            "destination_stop_headsign": "Terminus Exemple", "nom_de_l_arret_stop_name": stop,
            "etat_de_la_course": state}


NOW = datetime(2026, 11, 27, 17, 40)


def test_drops_buses_already_gone_and_sorts_by_real_time():
    rows = [row("17:58:00", "17:58:00"), row("16:58:00", "17:21:38"), row("17:42:00", "17:52:04")]
    out = twisto.upcoming(rows, NOW)
    assert [b["expected"] for b in out] == ["17:52", "17:58"]


def test_late_bus_shows_delay_and_minutes_left():
    b = twisto.upcoming([row("17:42:00", "17:52:04")], NOW)[0]
    assert (b["planned"], b["expected"], b["late_min"], b["in_min"]) == ("17:42", "17:52", 10, 12)
    assert b["line"] == "6A" and "Exemple" in b["stop"]


def test_bus_still_counted_when_planned_time_passed_but_it_is_late():
    assert twisto.upcoming([row("17:35:00", "17:43:10")], NOW)[0]["late_min"] == 8


def test_cancelled_bus_is_kept_and_marked():
    b = twisto.upcoming([row("17:50:00", "17:50:00", state="Non desservi")], NOW)[0]
    assert b["cancelled"] is True


def test_limit_and_missing_real_time():
    rows = [row(f"18:{m:02d}:00", None) for m in range(0, 50, 10)]
    out = twisto.upcoming(rows, NOW, limit=3)
    assert [b["expected"] for b in out] == ["18:00", "18:10", "18:20"] and out[0]["late_min"] == 0


def test_bad_stop_name_rejected_without_network():
    assert "error" in twisto.next_bus("")
