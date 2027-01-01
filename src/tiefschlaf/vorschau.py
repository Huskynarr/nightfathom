"""Testbild zum Ausrichten der Kamera, auf Wunsch mit Zeit zum Hinlegen."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from tiefschlaf.einstellungen import Einstellungen, zielordner
from tiefschlaf.kamera import KameraFehler, Kinect


def piep(anzahl=1):
    for _ in range(anzahl):
        try:
            import winsound
            winsound.Beep(880, 300)
        except Exception:
            print("\a", end="", flush=True)
        time.sleep(0.15)


def vorschau(e: Einstellungen, sekunden=0, kamera=None) -> Path | None:
    import matplotlib.pyplot as plt

    farben = plt.get_cmap("Blues_r").with_extremes(bad="#ffc9ae")
    kamera = kamera or Kinect()
    try:
        kamera.oeffne()
    except KameraFehler as fehler:
        raise SystemExit(f"{fehler}\nWartet im Hintergrund schon die geplante Nacht, gibt erst der Befehl stopp die Kamera frei.")
    fig, ax = plt.subplots(figsize=(7, 6.6))
    fenster = plt.get_backend().lower() != "agg"         # ohne Fenstersystem nur ein Bild speichern
    bild = ax.imshow(np.zeros((288, 320)), cmap=farben)
    ax.set(xticks=[], yticks=[])
    fig.text(0.5, 0.03, "Oberkörper in die Bildmitte, 1 bis 2 m Abstand, schräg von oben.\n"
                        "Dunkel = nah, orange = keine Messung (die Ecken sind es immer). Fenster schließen zum Beenden.",
             ha="center", fontsize=9)
    if fenster:
        plt.show(block=False)
    if sekunden:
        print(f"Testbild in {sekunden} Sekunden, leg dich hin. Es piept, wenn das Bild gemacht ist.")
    letztes, anzahl, start = None, 0, time.time()
    try:
        while plt.fignum_exists(fig.number) and (fenster or sekunden or anzahl < 10):
            tiefe = kamera.tiefenbild()
            if tiefe is None or not tiefe.any():
                continue
            anzahl += 1
            letztes = np.where(tiefe > 0, tiefe, np.nan)
            grenzen = np.nanpercentile(letztes, [2, 98])
            bild.set_data(letztes)
            bild.set_clim(*grenzen)
            rest = start + sekunden - time.time()
            abstand = f"Abstand Bildmitte: {np.median(tiefe[124:164, 140:180]) / 1000:.2f} m".replace(".", ",")
            ax.set_title(f"Testbild in {rest:.0f} s" if sekunden and rest > 0 else abstand)
            if fenster:
                plt.pause(0.05)
            if sekunden and rest <= 0:
                piep(2)
                break
    except KeyboardInterrupt:
        pass
    except Exception:
        if plt.fignum_exists(fig.number):                # Fehler nur ignorieren, wenn das Fenster gerade zuging
            raise
    finally:
        kamera.schliesse()
    datei = None
    if letztes is not None:
        datei = zielordner(e) / "tiefenbild.png"
        plt.imsave(datei, letztes.repeat(3, 0).repeat(3, 1), cmap=farben, vmin=grenzen[0], vmax=grenzen[1])
        print(f"Testbild gespeichert: {datei}")
    if sekunden and fenster and plt.fignum_exists(fig.number):
        print("Das Bild bleibt stehen, bis du das Fenster schließt.")
        plt.show()
    plt.close(fig)
    return datei
