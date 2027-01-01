from datetime import datetime

import matplotlib
import pytest

from tiefschlaf.einstellungen import Einstellungen
from tiefschlaf.simulation import SimKinect

matplotlib.use("Agg")


def uhr(text, tag=15):
    """Zeitstempel für eine Uhrzeit Mitte Januar (Ortszeit)."""
    return datetime.strptime(f"2026-01-{tag} {text}", "%Y-%m-%d %H:%M").timestamp()


@pytest.fixture(autouse=True)
def eigene_stoppdatei(tmp_path, monkeypatch):
    """Ein Testlauf darf keine echte Nacht beenden."""
    monkeypatch.setattr("tiefschlaf.automatik.STOPP", tmp_path / "stopp")


@pytest.fixture
def e(tmp_path):
    return Einstellungen(ordner=tmp_path / "ssd", ersatz=tmp_path / "ersatz")


@pytest.fixture(scope="session")
def nacht(tmp_path_factory):
    """Zwei simulierte Stunden mit Traumphase, Atempause, Gang ins Bad und USB-Aussetzer: (Einstellungen, Ordner, Meldungen)."""
    from tiefschlaf.automatik import nimm_auf

    basis = tmp_path_factory.mktemp("nacht")
    e = Einstellungen(ordner=basis / "ssd", ersatz=basis / "ersatz")
    kamera = SimKinect(uhr("03:30"), im_bett=((20, 80), (86, 150)), traum=((60, 76), (120, 135)), pausen=((105, 14),),
                       ausfaelle=((95, 95.5),), saat=3)
    meldungen = []
    ordner = nimm_auf(e, kamera, meldungen.append)
    return e, ordner, meldungen
