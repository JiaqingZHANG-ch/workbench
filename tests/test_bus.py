import io
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from workbench import bus


def row(planned, real, line="5A", state=None, stop="Ville-Exemple"):
    return {"horaire_depart_theorique": planned, "horaire_de_depart_reel": real, "ligne": line,
            "destination_stop_headsign": "Terminus Exemple", "nom_de_l_arret_stop_name": stop,
            "etat_de_la_course": state}


NOW = datetime(2026, 11, 27, 17, 40)


def test_drops_buses_already_gone_and_sorts_by_real_time():
    rows = [row("17:58:00", "17:58:00"), row("16:58:00", "17:21:38"), row("17:42:00", "17:52:04")]
    out = bus.upcoming(rows, NOW)
    assert [b["expected"] for b in out] == ["17:52", "17:58"]


def test_late_bus_shows_delay_and_minutes_left():
    b = bus.upcoming([row("17:42:00", "17:52:04")], NOW)[0]
    assert (b["planned"], b["expected"], b["late_min"], b["in_min"]) == ("17:42", "17:52", 10, 12)
    assert b["line"] == "5A" and "Exemple" in b["stop"]


def test_bus_still_counted_when_planned_time_passed_but_it_is_late():
    assert bus.upcoming([row("17:35:00", "17:43:10")], NOW)[0]["late_min"] == 8


def test_cancelled_bus_is_kept_and_marked():
    b = bus.upcoming([row("17:50:00", "17:50:00", state="Non desservi")], NOW)[0]
    assert b["cancelled"] is True


def test_limit_and_missing_real_time():
    rows = [row(f"18:{m:02d}:00", None) for m in range(0, 50, 10)]
    out = bus.upcoming(rows, NOW, limit=3)
    assert [b["expected"] for b in out] == ["18:00", "18:10", "18:20"] and out[0]["late_min"] == 0


def test_bad_stop_name_rejected_without_network():
    assert "error" in bus.next_bus("")


@pytest.mark.parametrize("url", ["", None, "file:///C:/x.json", "http://bus.example/x"])
def test_no_source_says_so_and_stays_offline(monkeypatch, url):
    monkeypatch.setattr(bus, "load_config", lambda: SimpleNamespace(bus_url=url))
    monkeypatch.setattr(bus.urllib.request, "urlopen", lambda *a, **k: pytest.fail("没配数据源还去联网"))
    assert bus.next_bus("Gare") == {"error": bus.NO_SOURCE}


def test_reads_the_configured_url(monkeypatch):
    seen = []

    def urlopen(url, timeout):
        seen.append(url)
        return io.BytesIO(json.dumps([row("23:59:00", None)]).encode())
    monkeypatch.setattr(bus, "load_config", lambda: SimpleNamespace(bus_url="https://bus.example/exports/json"))
    monkeypatch.setattr(bus.urllib.request, "urlopen", urlopen)
    assert bus.next_bus("Gare", "12")["buses"][0]["expected"] == "23:59"
    assert seen[0].startswith("https://bus.example/exports/json?where=") and "Gare" in seen[0]
