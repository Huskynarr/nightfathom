from datetime import datetime

import pytest

from conftest import uhr
from tiefschlaf import automatik
from tiefschlaf.automatik import naechster, nimm_auf
from tiefschlaf.einstellungen import Einstellungen
from tiefschlaf.simulation import SimKinect
from tiefschlaf.speicher import lade_nacht


def test_naechster():
    from datetime import time
    assert naechster(uhr("23:00"), time(5)) == uhr("05:00", 16)
    assert naechster(uhr("03:00"), time(5)) == uhr("05:00")


def test_niemand_da(e):
    meldungen = []
    kamera = SimKinect(uhr("11:00"), im_bett=((500, 510),))
    assert nimm_auf(e, kamera, meldungen.append) is None
    assert not e.ordner.exists() and "Niemand" in meldungen[-1]
    assert kamera.jetzt() == pytest.approx(uhr("12:00"), abs=1)              # spätestens mittags ist Schluss


def test_ganze_nacht(nacht):
    """Beginn mit Vorlauf, ein Ordner trotz Badbesuch und USB-Aussetzer, Ende von selbst."""
    _, ordner, meldungen = nacht
    t0, D, da, _ = lade_nacht(ordner)
    beginn, ende = datetime.fromtimestamp(t0), datetime.fromtimestamp(t0 + len(D) / 5)
    assert f"{beginn:%H:%M}" < "03:50" and "06:15" < f"{ende:%H:%M}" < "06:27"
    assert [m.split(" (")[0].split(",")[0].split(":")[0] for m in meldungen] == [
        "Kinect verbunden", "Jemand liegt im Bett", "Verbindung zur Kinect verloren", "Kinect lässt sich nicht starten",
        "Kinect verbunden", "Aufnahme beendet"]
    assert len(list(ordner.parent.glob("20*"))) == 1 and 20 < (~da).sum() / 5 < 60


def test_kamera_erst_spaeter_angesteckt(e):
    meldungen = []
    kamera = SimKinect(uhr("10:30"), im_bett=((500, 510),), ausfaelle=((0, 45),))
    nimm_auf(e, kamera, meldungen.append)
    assert meldungen[:2] == ["Kinect lässt sich nicht starten (simuliert)", "Kinect verbunden, ich warte auf Atmung im Bett"]


def test_lange_weg_ist_nur_eine_pause(tmp_path):
    """Nachts eine halbe Stunde nicht im Bett: gleiche Nacht, gleicher Ordner."""
    from datetime import time
    e = Einstellungen(ordner=tmp_path, fruehestes_ende=time(5), leer_minuten=10)
    meldungen = []
    ordner = nimm_auf(e, SimKinect(uhr("03:20"), im_bett=((8, 30), (60, 110)), traum=()), meldungen.append)
    assert [m[:12] for m in meldungen].count("Jemand liegt") == 2
    assert any("ich warte weiter" in m for m in meldungen) and len(list(tmp_path.iterdir())) == 1
    _, D, da, _ = lade_nacht(ordner)
    assert 100 < len(D) / 300 < 125 and (~da).sum() > 0


def test_sofort_mit_dauer(e):
    ordner = nimm_auf(e, SimKinect(uhr("20:00"), im_bett=((0, 30),)), lambda _: None, sofort=True, minuten=2)
    assert len(lade_nacht(ordner)[1]) == pytest.approx(600, abs=3)


def test_stopp_aus_einem_anderen_fenster(e):
    class Gestoppt(SimKinect):
        def lies(self):
            if self.jetzt() > uhr("20:05"):
                automatik.STOPP.write_text("")
            return super().lies()

    automatik.STOPP.write_text("")                                           # von gestern übrig: zählt nicht
    meldungen = []
    ordner = nimm_auf(e, Gestoppt(uhr("20:00"), im_bett=((0, 30),)), meldungen.append)
    assert meldungen[-2] == "Von Hand beendet" and len(lade_nacht(ordner)[1]) == pytest.approx(1500, abs=5)
    assert not automatik.STOPP.exists()


def test_laufwerk_fehlt(tmp_path):
    (tmp_path / "datei").write_text("")                                      # darunter lässt sich kein Ordner anlegen
    e = Einstellungen(ordner=tmp_path / "datei" / "ssd", ersatz=tmp_path / "ersatz")
    meldungen = []
    ordner = nimm_auf(e, SimKinect(uhr("20:00"), im_bett=((0, 30),)), meldungen.append, sofort=True, minuten=0.5)
    assert ordner.parent == tmp_path / "ersatz" and any("nicht erreichbar" in m for m in meldungen)
