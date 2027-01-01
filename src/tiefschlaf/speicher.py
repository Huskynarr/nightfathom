"""Nächte schreiben und lesen: 5-Minuten-Teile, verlustfrei gepackt, rund 15 MB pro Stunde."""

from __future__ import annotations

import ctypes
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

from tiefschlaf.kamera import EINHEIT, FORM, FPS, KACHEL, SICHTFELD

TEIL_SEKUNDEN = 300


def laeufe(maske) -> list[tuple[int, int]]:
    """Zusammenhängende True-Bereiche als (Anfang, Ende)."""
    k = np.flatnonzero(np.diff(np.r_[0, np.asarray(maske).astype(int), 0]))
    return [(int(a), int(b)) for a, b in zip(k[::2], k[1::2])]


def packe(raster: np.ndarray) -> dict:
    """Zeitliche Differenzen, nach Kacheln sortiert: lässt sich verlustfrei gut zippen."""
    x = raster.reshape(len(raster), -1).T.astype(np.int32)
    d = np.diff(x, axis=1, prepend=0).astype(np.int16).astype(np.int32)
    zickzack = ((d << 1) ^ (d >> 31)).astype(np.uint16)
    return {"unten": (zickzack & 255).astype(np.uint8), "oben": (zickzack >> 8).astype(np.uint8)}


def entpacke(datei: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(datei) as teil:
        zickzack = teil["unten"].astype(np.int32) | (teil["oben"].astype(np.int32) << 8)
        d = (zickzack >> 1) ^ -(zickzack & 1)
        return teil["zeit"], np.cumsum(d, axis=1).astype(np.uint16).T


def wach_halten(an: bool):
    """Verhindert, dass Windows während der Aufnahme in den Energiesparmodus geht."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if an else 0x80000000)


class Schreiber:
    """Sammelt Raster und legt alle 5 Minuten einen Teil ab. Gesperrte Dateien werden später noch einmal versucht."""

    def __init__(self, ziel: Path, ersatz: Path, beginn: float, melde=print):
        self.ordner = Path(ziel) / f"{datetime.fromtimestamp(beginn):%Y-%m-%d_%H-%M-%S}"
        self.ersatz, self.melde = Path(ersatz), melde
        self._zeiten, self._raster, self._teil = [], [], 0
        self._neuer_ordner()

    def _neuer_ordner(self):
        self.ordner.mkdir(parents=True, exist_ok=True)
        (self.ordner / "info.json").write_text(json.dumps({
            "fps": FPS, "kachel": KACHEL, "einheit_mm": EINHEIT, "zeilen": FORM[0], "spalten": FORM[1],
            "sichtfeld_grad": list(SICHTFELD)}), encoding="utf-8")

    def dazu(self, zeit: float, raster: np.ndarray):
        self._zeiten.append(zeit)
        self._raster.append(raster)
        if len(self._zeiten) >= TEIL_SEKUNDEN * FPS and len(self._zeiten) % (10 * FPS) == 0:
            self.sichern()

    def sichern(self) -> bool:
        if self._zeiten:
            try:
                np.savez_compressed(self.ordner / f"teil_{self._teil:04d}.npz", zeit=np.array(self._zeiten),
                                    **packe(np.stack(self._raster)))
            except OSError as fehler:                    # Datei gesperrt oder Platte voll: behalten, später nochmal
                self.melde(f"Speichern verschoben ({fehler})")
                return False
            self._zeiten.clear()
            self._raster.clear()
            self._teil += 1
        return True

    def abschliessen(self, schlafe) -> Path:
        for _ in range(20):
            if self.sichern():
                return self.ordner
            schlafe(1)
        alt, self.ordner = self.ordner, self.ersatz / self.ordner.name      # Laufwerk weg: den Rest retten
        self._neuer_ordner()
        self.sichern()
        self.melde(f"{alt} ist nicht mehr erreichbar, der Rest liegt in {self.ordner}. "
                   "Kopiere die teil-Dateien später zusammen in einen Ordner.")
        return self.ordner


def lade_nacht(ordner: Path, melde=print):
    """Alle Teile auf ein gleichmäßiges Zeitraster legen: (Startzeit, Werte[Zeit, Kachel], vorhanden[Zeit], info)."""
    zeiten = {}
    for datei in sorted(Path(ordner).glob("teil_*.npz")):
        try:
            with np.load(datei) as teil:
                zeiten[datei] = teil["zeit"]
        except Exception:                                # z. B. Stromausfall mitten im Schreiben
            melde(f"{datei.name} ist beschädigt und wird übersprungen.")
    if not zeiten:
        raise SystemExit(f"In {ordner} liegen keine Aufnahmedaten (teil_0000.npz ...).")
    info = json.loads((Path(ordner) / "info.json").read_text(encoding="utf-8"))
    fps = info["fps"]
    t0, t1 = min(t[0] for t in zeiten.values()), max(t[-1] for t in zeiten.values())
    n = int(round((t1 - t0) * fps)) + 1
    D = np.zeros((n, info["zeilen"] * info["spalten"]), np.uint16)
    da = np.zeros(n, bool)
    for datei in zeiten:
        zeit, werte = entpacke(datei)
        platz = np.clip(np.round((zeit - t0) * fps).astype(int), 0, n - 1)
        D[platz], da[platz] = werte, True
    # Lücken bis 3 s (z. B. beim Speichern) geradlinig überbrücken, längere bleiben 0 (= keine Daten)
    for a, b in laeufe(~da):
        if a > 0 and b < n and b - a <= 3 * fps:
            davor, danach = D[a - 1].astype(float), D[b].astype(float)
            anteil = np.arange(1, b - a + 1)[:, None] / (b - a + 1)
            D[a:b] = np.where((davor > 0) & (danach > 0), davor + anteil * (danach - davor), 0).round()
            da[a:b] = True
    return t0, D, da, info
