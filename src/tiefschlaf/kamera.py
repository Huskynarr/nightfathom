"""Azure Kinect: nur Tiefe, sofort zu einem groben Raster aus 40 x 36 Abständen verkleinert."""

from __future__ import annotations

import sys
import time

import numpy as np

FPS = 5                  # Bilder pro Sekunde, für Atmung reichen 5
KACHEL = 8               # so viele Pixel Kantenlänge werden zu einem Wert gemittelt
EINHEIT = 0.1            # gespeicherte Auflösung in mm
FORM = (36, 40)          # Zeilen, Spalten des Rasters
SICHTFELD = (75, 65)     # Grad, waagerecht und senkrecht


class KameraFehler(Exception):
    """Vorübergehend, z. B. USB-Aussetzer: später noch einmal versuchen."""


class PaketFehlt(SystemExit):
    """Ohne Hilfe nicht zu beheben: Programm mit Erklärung beenden."""


def verkleinere(tiefe: np.ndarray) -> np.ndarray:
    """Tiefenbild (mm, 0 = ungültig) -> Raster in 0,1-mm-Schritten (0 = ungültig)."""
    k = KACHEL
    z, s = tiefe.shape[0] // k, tiefe.shape[1] // k
    b = tiefe[:z * k, :s * k].reshape(z, k, s, k).transpose(0, 2, 1, 3).reshape(z, s, k * k)
    b = np.sort(b, axis=2)                               # ungültige Pixel stehen vorne
    n = (b > 0).sum(axis=2)
    median = np.take_along_axis(b, (k * k - n + (n - 1) // 2)[..., None], axis=2).astype(np.float32)
    # Mittelwert um den Median; Pixel weit daneben (Kanten) zählen weich immer weniger
    abstand = b.astype(np.float32) - median
    gewicht = np.where(b > 0, np.clip(1 - (abstand / 150) ** 2, 0, None) ** 2, 0)
    mittel = median[..., 0] + (gewicht * abstand).sum(axis=2) / np.maximum(gewicht.sum(axis=2), 1e-6)
    mittel[n < k * k // 2] = 0
    return np.round(mittel / EINHEIT).astype(np.uint16)


def _pyk4a():
    if sys.version_info < (3, 10) and int(np.__version__.split(".")[0]) >= 2:
        raise PaketFehlt(f"Das Kinect-Paket braucht unter Python 3.9 NumPy 1, installiert ist {np.__version__}.\n"
                         f'Beheben mit:  "{sys.executable}" -m pip install "numpy<2"')
    try:
        import pyk4a
    except ModuleNotFoundError:
        raise PaketFehlt(f'Das Kinect-Paket fehlt. Installieren mit:  "{sys.executable}" -m pip install pyk4a-bundle')
    except ImportError as fehler:
        raise PaketFehlt("pyk4a ist installiert, lädt aber nicht. Meist fehlt das "
                         f"'Microsoft Visual C++ Redistributable (x64)'.\n{fehler}")
    return pyk4a


class Kinect:
    """Die Uhr gehört zur Kamera, damit die Simulation eine Nacht im Zeitraffer abspielen kann."""

    jetzt = staticmethod(time.time)
    schlafe = staticmethod(time.sleep)

    def __init__(self):
        self._geraet = None

    def oeffne(self):
        pyk4a = _pyk4a()
        geraet = pyk4a.PyK4A(pyk4a.Config(
            color_resolution=pyk4a.ColorResolution.OFF,  # Farbkamera ganz aus
            depth_mode=pyk4a.DepthMode.NFOV_2X2BINNED,   # 320 x 288 Pixel, 0,5-5,5 m
            camera_fps=pyk4a.FPS[f"FPS_{FPS}"],
            synchronized_images_only=False,              # nötig, wenn Farbe aus ist
            disable_streaming_indicator=True,            # weiße LED vorne aus
        ))
        try:
            geraet.start()
        except Exception as fehler:
            raise KameraFehler(f"Kinect lässt sich nicht starten ({type(fehler).__name__}). Netzteil und USB-3-Anschluss "
                               "prüfen und andere Kinect-Programme schließen.") from fehler
        self._geraet = geraet

    def tiefenbild(self):
        """Volles Tiefenbild in mm (nur für die Vorschau), None bei einem leeren Bild."""
        try:
            return self._geraet.get_capture(timeout=10000).depth
        except Exception as fehler:
            raise KameraFehler(f"Verbindung zur Kinect verloren ({type(fehler).__name__})") from fehler

    def lies(self):
        tiefe = self.tiefenbild()
        return None if tiefe is None else verkleinere(tiefe)

    def schliesse(self):
        geraet, self._geraet = self._geraet, None
        if geraet is not None:
            try:
                geraet.stop()
            except Exception:                            # Kabel gezogen: hier ist nichts mehr zu retten
                pass
