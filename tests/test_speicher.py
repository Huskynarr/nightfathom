import numpy as np
import pytest

from tiefschlaf import speicher
from tiefschlaf.kamera import FORM, FPS
from tiefschlaf.speicher import Schreiber, entpacke, lade_nacht, packe


def raster(n, saat=0):
    """Atemähnliche Werte und ein paar Extreme."""
    z = np.random.default_rng(saat)
    x = (18000 + 60 * np.sin(np.arange(n) / 4)[:, None, None] + z.normal(0, 5, (n, *FORM))).astype(np.uint16)
    x[:, 0, 0], x[::7, 5, 5], x[::11, 6, 6] = 0, 0, 65535
    return x


def test_packen_ist_verlustfrei(tmp_path):
    x, zeit = raster(200), np.arange(200) / FPS
    np.savez_compressed(tmp_path / "teil.npz", zeit=zeit, **packe(x))
    zeit2, x2 = entpacke(tmp_path / "teil.npz")
    assert (x2 == x.reshape(200, -1)).all() and (zeit2 == zeit).all()


def schreibe(s, x, beginn=1000.0, auslassen=()):
    for i, bild in enumerate(x):
        if i not in auslassen:
            s.dazu(beginn + i / FPS, bild)


def test_luecken_und_beschaedigte_teile(tmp_path, monkeypatch):
    monkeypatch.setattr(speicher, "TEIL_SEKUNDEN", 20)
    x, meldungen = raster(1000), []
    s = Schreiber(tmp_path, tmp_path, 1000.0)
    schreibe(s, x, auslassen={*range(40, 50), *range(300, 400)})             # 2 s und 20 s fehlen
    ordner = s.abschliessen(lambda _: None)
    teile = sorted(ordner.glob("teil_*.npz"))
    teile[-1].write_bytes(b"Stromausfall")
    t0, D, da, info = lade_nacht(ordner, meldungen.append)
    assert t0 == 1000.0 and info["fps"] == FPS and "beschädigt" in meldungen[0]
    assert da[:300].all() and not da[300:400].any() and not D[300:400].any()
    assert abs(int(D[45, 700]) - 18000) < 100                                # kurze Lücke: überbrückt
    assert (D[50:300] == x.reshape(1000, -1)[50:300]).all()


def test_gesperrte_datei_wird_nochmal_versucht(tmp_path, monkeypatch):
    echt, versuche = np.savez_compressed, []

    def klemmt(*a, **k):
        versuche.append(a[0])
        if len(versuche) <= 2:
            raise PermissionError("von einem anderen Prozess verwendet")
        echt(*a, **k)

    monkeypatch.setattr(np, "savez_compressed", klemmt)
    s = Schreiber(tmp_path / "a", tmp_path / "b", 1000.0, lambda _: None)
    schreibe(s, raster(100))
    ordner = s.abschliessen(lambda _: None)
    assert ordner.parent == tmp_path / "a" and lade_nacht(ordner)[1].shape[0] == 100


def test_laufwerk_weg_rettet_den_rest(tmp_path, monkeypatch):
    echt, meldungen = np.savez_compressed, []

    def weg(datei, **k):
        if "ssd" in str(datei):
            raise OSError("Das Gerät ist nicht bereit")
        echt(datei, **k)

    monkeypatch.setattr(np, "savez_compressed", weg)
    s = Schreiber(tmp_path / "ssd", tmp_path / "ersatz", 1000.0, meldungen.append)
    schreibe(s, raster(50))
    ordner = s.abschliessen(lambda _: None)
    assert ordner.parent == tmp_path / "ersatz" and lade_nacht(ordner)[1].shape[0] == 50
    assert any("nicht mehr erreichbar" in m for m in meldungen)


def test_leerer_ordner(tmp_path):
    with pytest.raises(SystemExit, match="keine Aufnahmedaten"):
        lade_nacht(tmp_path)
