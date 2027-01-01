import csv
import json
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from conftest import uhr
from tiefschlaf import arztblatt, uebersicht
from tiefschlaf.auswertung import LEER, RUHIG, UNRUHIG, vermutete_traumphasen, werte_aus, zuckungen_in_reihen
from tiefschlaf.seiten import abend, im_bett

MINUTE = 60


@pytest.fixture(scope="module")
def ergebnis(nacht):
    e, ordner, _ = nacht
    rem = [{"art": "rem", "von": uhr("04:31"), "bis": uhr("04:45")}, {"art": "leicht", "von": uhr("04:45"), "bis": uhr("05:30")},
           {"art": "rem", "von": uhr("05:30"), "bis": uhr("05:44")}, {"art": "wach", "von": uhr("05:44"), "bis": uhr("05:59")}]
    return werte_aus(ordner, e, rem, lambda _: None)


def minuten(text):
    return (datetime.fromisoformat(text).timestamp() - uhr("03:30")) / MINUTE


def test_zeit_im_bett(ergebnis):
    assert ergebnis["im_bett_min"] == pytest.approx(124, abs=3)              # 20 bis 80 und 86 bis 150
    von, bis = im_bett(ergebnis)
    assert f"{von:%H:%M}" in ("03:49", "03:50") and f"{bis:%H:%M}" in ("06:00", "06:01")
    assert f"{abend(ergebnis):%d.%m.}" == "14.01."                           # nachts um vier gehört zum Abend davor


def test_atmung_und_pause(ergebnis):
    assert ergebnis["atem"]["median"] == pytest.approx(15, abs=1.2) and ergebnis["signal_prozent"] > 90
    assert len(ergebnis["pausen"]) == 1
    assert minuten(ergebnis["pausen"][0]["zeit"]) == pytest.approx(105, abs=0.5)
    assert ergebnis["pausen"][0]["sekunden"] == pytest.approx(14, abs=3)


def test_traumphasen_und_uhr(ergebnis):
    assert [round(minuten(p["von"]), -1) for p in ergebnis["traumphasen"]] == [60, 120]
    assert ergebnis["uhr"]["rem_phasen"] == ergebnis["uhr"]["davon_gefunden"] == 2
    assert ergebnis["uhr"]["kappa_rem"] > 0.5
    assert ergebnis["uhr"]["minuten"] == {"wach": 15, "leicht": 45, "tief": 0, "rem": 28}


def test_dateien(nacht, ergebnis):
    _, ordner, _ = nacht
    assert json.loads((ordner / "ergebnis.json").read_text(encoding="utf-8")) == ergebnis
    assert (ordner / "bericht.png").stat().st_size > 50_000
    zeilen = list(csv.reader((ordner / "verlauf.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert len(zeilen) == len(ergebnis["status"]) + 1 and zeilen[60][1] == "ruhig" and "," in zeilen[60][2]


def test_seiten(nacht, ergebnis):
    e, ordner, _ = nacht
    seite = uebersicht.schreibe(e).read_text(encoding="utf-8")
    assert f'href="{ordner.name}/bericht.png"' in seite and "1 Nacht," in seite and "2 von 2" in seite
    blatt = arztblatt.schreibe(e).read_text(encoding="utf-8")
    assert "15.01.2026" not in blatt and "14.01.2026" in blatt and "laut Uhr" in blatt
    ohne_uhr = arztblatt.seite([{**ergebnis, "uhr": None}, ergebnis])
    assert ohne_uhr.count("<figure>") == 2 and "2 Nächte" in ohne_uhr
    for text in (seite, blatt):                                              # eine Datei, nichts wird nachgeladen
        assert "<script" not in text and "src=" not in text and "@import" not in text and "nan" not in text.lower().split("<body>")[1]


def test_falscher_bereich_findet_niemanden(nacht, tmp_path):
    """Ausschnitt neben dem Bett: keine Atmung, keine Nacht in der Übersicht, aber auch kein Absturz."""
    import shutil
    e, ordner, _ = nacht
    kopie = tmp_path / "ssd" / ordner.name
    shutil.copytree(ordner, kopie)
    e = replace(e, ordner=tmp_path / "ssd", ersatz=tmp_path / "ssd", bereich=(0, 0, 6, 6))
    r = werte_aus(kopie, e, melde=lambda _: None)
    assert r["im_bett_min"] == 0 and r["atem"]["median"] is None and r["pausen"] == []
    assert uebersicht.schreibe(e) is None and arztblatt.schreibe(e) is None


def test_traumphasen_regeln():
    status, schwankung = np.array([RUHIG] * 400, object), np.full(400, 5.0)
    schwankung[10:40] = schwankung[100:130] = schwankung[145:160] = schwankung[300:304] = 25
    # Einschlafen zählt nicht, 10 min Abstand gehören zusammen, 2 min sind zu kurz
    [(von, bis)] = vermutete_traumphasen(schwankung, status)
    assert von == pytest.approx(100, abs=3) and bis == pytest.approx(160, abs=3)
    assert vermutete_traumphasen(schwankung, np.array([LEER] * 400, object)) == []


def test_zuckungen_nur_in_reihen():
    flaeche = np.zeros(2000)
    flaeche[[100, 130, 160, 190, 220]] = 5                                   # fünf im 30-Sekunden-Takt
    flaeche[[800, 830]] = 5                                                  # nur zwei
    flaeche[1200:1240] = 60                                                  # Lagewechsel
    assert zuckungen_in_reihen(flaeche) == 5 and UNRUHIG == "u"
