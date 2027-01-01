"""Die Befehle so aufrufen, wie es am Rechner passiert."""

import sys
from dataclasses import replace
from datetime import time
from pathlib import Path

import pytest

from conftest import uhr
from tiefschlaf import automatik, cli, planen
from tiefschlaf.einstellungen import Einstellungen, lade, schreibe
from tiefschlaf.simulation import SimKinect


@pytest.fixture(autouse=True)
def eigene_einstellungen(tmp_path, monkeypatch):
    monkeypatch.setenv("TIEFSCHLAF_INI", str(tmp_path / "tiefschlaf.ini"))
    geoeffnet = []
    monkeypatch.setattr(cli.webbrowser, "open", geoeffnet.append)
    return geoeffnet


def test_einrichten(tmp_path):
    cli.main(["einrichten", "--ordner", str(tmp_path / "Nächte"), "--bereich", "0", "12", "34", "36"])
    cli.main(["einrichten", "--uhr", str(tmp_path / "Export")])              # ändert nur die Uhr
    assert lade() == Einstellungen(ordner=tmp_path / "Nächte", bereich=(0, 12, 34, 36), uhr_export=tmp_path / "Export")


def test_einstellungen_von_hand(tmp_path):
    datei = schreibe(Einstellungen())
    datei.write_text(datei.read_text(encoding="utf-8").replace("fruehestes_ende = 05:00", "fruehestes_ende = 6.30"),
                     encoding="utf-8-sig")                                   # so speichert der Windows-Editor
    assert lade().fruehestes_ende == time(6, 30)
    datei.write_text("[bett]\nbereich = 0 0 99 99", encoding="utf-8")
    with pytest.raises(SystemExit, match="bereich = 0 0 99 99"):
        lade()


def test_auswertung_uebersicht_arzt(nacht, eigene_einstellungen, capsys):
    e, ordner, _ = nacht
    schreibe(e)
    cli.main(["auswertung"])
    assert "2 h 0" in capsys.readouterr().out and eigene_einstellungen[-1].endswith("/uebersicht.html")
    cli.main(["uebersicht"])
    cli.main(["arzt", "--naechte", "1"])
    assert eigene_einstellungen[-1].endswith("/arztblatt.html") and (e.ordner / "arztblatt.html").exists()


def test_ohne_naechte(tmp_path):
    schreibe(Einstellungen(ordner=tmp_path / "leer", ersatz=tmp_path / "leer"))
    for befehl in ("auswertung", "uebersicht", "arzt"):
        with pytest.raises(SystemExit, match="Es gibt noch keine"):
            cli.main([befehl])
    with pytest.raises(SystemExit, match="Wo liegt der Export"):
        cli.main(["uhr"])


def test_hilfe_und_stopp(capsys):
    cli.main([])
    assert "einrichten" in capsys.readouterr().out
    cli.main(["stopp"])
    assert automatik.STOPP.exists()


def test_unlesbarer_uhr_export(nacht, tmp_path, capsys):
    e, _, _ = nacht
    (tmp_path / "com.samsung.health.sleep_stage.1.csv").write_text("start_time,end_time,stage\ngestern,heute,40004\n")
    schreibe(replace(e, uhr_export=tmp_path))
    cli.main(["auswertung"])
    ausgabe = capsys.readouterr().out
    assert "Den Uhr-Export kann ich nicht lesen (ValueError" in ausgabe and "15,1 Atemzüge" in ausgabe


def test_geplante_nacht(e):
    from datetime import datetime
    kamera = SimKinect(uhr("09:00"))
    assert cli.nacht(e, geplant=True, kamera=kamera, jetzt=lambda: datetime.fromtimestamp(kamera.jetzt())) is None
    protokoll = (e.ordner / "tiefschlaf.log").read_text(encoding="utf-8")
    assert "15.01.2026 09:00:00  Der geplante Start ist verpasst" in protokoll and kamera.jetzt() == uhr("09:00")


def test_fehler_stehen_im_protokoll(e):
    class Kaputt(SimKinect):
        def lies(self):
            raise ZeroDivisionError("unerwartet")

    with pytest.raises(SystemExit):
        cli.nacht(e, kamera=Kaputt(uhr("22:00")))
    assert "ZeroDivisionError: unerwartet" in (e.ordner / "tiefschlaf.log").read_text(encoding="utf-8")


def test_ohne_kinect_paket(e, monkeypatch):
    """Ohne das Kinect-Paket: eine Erklärung statt einer Fehlerliste."""
    monkeypatch.setitem(sys.modules, "pyk4a", None)
    with pytest.raises(SystemExit):
        cli.nacht(e, minuten=0.1, sofort=True)
    assert "Traceback" not in (e.ordner / "tiefschlaf.log").read_text(encoding="utf-8")


def test_aufgabenplanung(tmp_path, monkeypatch):
    python = tmp_path / "O'Neil" / "python.exe"
    python.parent.mkdir()
    skript = planen.anlegen_skript(time(22, 30), python)
    assert "O''Neil" in skript and "python.exe'" in skript and "-At '22:30'" in skript
    python.with_name("pythonw.exe").write_text("")
    assert "pythonw.exe'" in planen.anlegen_skript(time(22, 30), python)
    monkeypatch.setattr(planen.sys, "platform", "linux")
    with pytest.raises(SystemExit, match="cron"):
        cli.main(["planen", "22:30"])


def test_demo(tmp_path, monkeypatch, eigene_einstellungen):
    """Nur die Verdrahtung, mit einer kurzen Nacht statt einer ganzen."""
    import tiefschlaf.simulation as simulation
    monkeypatch.setattr(simulation, "SimKinect", lambda beginn, **_: SimKinect(
        beginn + 6 * 3600, im_bett=((10, 80),), traum=(), pausen=()))
    cli.main(["demo", "--naechte", "1", "--ordner", str(tmp_path / "demo")])
    assert {p.name for p in Path(tmp_path / "demo").iterdir()} >= {"uebersicht.html", "arztblatt.html", "tiefschlaf.log"}
