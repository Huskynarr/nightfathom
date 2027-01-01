"""Verkleinern, Atmung und Pausen an Bildern mit bekanntem Inhalt."""

import numpy as np
import pytest

from tiefschlaf.atmung import MIN_GUETE, SICHER_GUETE, atemguete, atmung, bewegte_flaeche, kachelflaeche
from tiefschlaf.automatik import erlaubte_kacheln
from tiefschlaf.einstellungen import GANZES_BILD
from tiefschlaf.kamera import FORM, FPS, SICHTFELD, verkleinere
from tiefschlaf.pausen import finde_pausen
from tiefschlaf.simulation import SimKinect


def aufnahme(minuten, ab=0, **drehbuch):
    kamera = SimKinect(0, **drehbuch)
    kamera.oeffne()
    kamera.schlafe(60 * ab)
    return kamera, np.stack([kamera.lies() for _ in range(int(minuten * 60 * FPS))]).reshape(-1, FORM[0] * FORM[1])


def test_verkleinern():
    bild = np.full((288, 320), 1800, np.uint16)
    bild[:8, :8] = 0                                                         # ganz ungültig
    bild[:8, 8:16] = np.where(np.arange(64).reshape(8, 8) < 40, 0, 1800)     # zu wenig gültige Pixel
    bild[:8, 16:20], bild[:8, 20:24] = 1801, 1802                            # Mittelwert zwischen zwei Stufen
    bild[:8, 24:32] = np.where(np.arange(64).reshape(8, 8) < 10, 3000, 1800)  # Kante: Ausreißer zählen nicht
    r = verkleinere(bild)
    assert r.shape == FORM and r.dtype == np.uint16
    assert list(r[0, :5]) == [0, 0, 18015, 18000, 18000]


@pytest.mark.parametrize("rate", [9.0, 15.0, 24.0])
def test_atemfrequenz(rate):
    _, x = aufnahme(1, ab=30, im_bett=((0, 60),), traum=(), rate=rate, saat=7)
    gemessen, guete, schwankung, kacheln = atmung(x, FPS, FORM)
    assert gemessen == pytest.approx(rate, abs=1.6) and guete > SICHER_GUETE
    assert schwankung < 12 and kacheln.sum() >= 9


def test_leeres_bett_atmet_nicht():
    _, x = aufnahme(5, ab=10, im_bett=((60, 70),))
    gueten = [atemguete(x[i:i + 60 * FPS], FPS, FORM, SICHTFELD) for i in range(0, len(x), 60 * FPS)]
    assert max(gueten) < MIN_GUETE


def test_pausen():
    kamera, x = aufnahme(20, ab=20, im_bett=((0, 60),), traum=(), pausen=((24, 12), (30, 7), (35, 20)), saat=5)
    erlaubt = erlaubte_kacheln(GANZES_BILD)
    flaeche = bewegte_flaeche(x, FPS, kachelflaeche(x, FPS, FORM, SICHTFELD)[1], FORM)
    pausen = finde_pausen(x, FPS, FORM, erlaubt, flaeche)
    assert [round((20 * 60 + s) / 60) for s, _ in pausen] == [24, 35]        # 7 s sind zu kurz
    assert [d for _, d in pausen] == pytest.approx([12, 20], abs=3)
