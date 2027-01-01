"""Schlafphasen aus dem Datenexport von Samsung Health lesen und mit der Kinect vergleichen.

Export auf dem Handy: Samsung Health > Einstellungen > Persönliche Daten herunterladen. Es entsteht ein Ordner
samsunghealth_<Name>_<Zeit> mit einer CSV-Datei je Datenart; gebraucht wird nur com.samsung.health.sleep_stage.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ARTEN = {"40001": "wach", "40002": "leicht", "40003": "tief", "40004": "rem"}
MUSTER = "com.samsung.health.sleep_stage."


def _tabellen(pfad: Path):
    """Inhalt aller Schlafphasen-Tabellen unter pfad, auch in Zip-Dateien."""
    if pfad.is_file() and pfad.suffix.lower() == ".zip":
        zips, csvs = [pfad], []
    elif pfad.is_file():
        zips, csvs = [], [pfad]
    else:
        zips, csvs = sorted(pfad.rglob("*samsunghealth*.zip")), sorted(pfad.rglob(MUSTER + "*csv"))
    for datei in csvs:
        yield datei.read_text(encoding="utf-8-sig")
    for datei in zips:
        with zipfile.ZipFile(datei) as z:
            for name in z.namelist():
                if MUSTER in name and name.lower().endswith(".csv"):
                    yield z.read(name).decode("utf-8-sig")


def _zeitstempel(text: str) -> float:
    """Samsung schreibt die Zeiten in UTC, z. B. 2026-12-30 23:28:00.000, oder als Millisekunden."""
    if text.isdigit():
        return int(text) / 1000
    muster = "%Y-%m-%d %H:%M:%S.%f" if "." in text else "%Y-%m-%d %H:%M:%S"
    return datetime.strptime(text, muster).replace(tzinfo=timezone.utc).timestamp()


def lies_export(pfad: Path, von: float = 0, bis: float = float("inf")) -> list[dict]:
    """Schlafphasen zwischen von und bis: [{"art": "rem", "von": Zeitstempel, "bis": Zeitstempel}, ...]."""
    phasen = {}
    for text in _tabellen(Path(pfad)):
        zeilen = list(csv.reader(io.StringIO(text)))
        # In der ersten Zeile steht meist die Datenart, die Spaltennamen kommen danach (teils mit com.samsung... davor)
        kopf = next((i for i, z in enumerate(zeilen[:3]) if any(s.split(".")[-1] == "start_time" for s in z)), None)
        if kopf is None:
            continue
        spalte = {name.split(".")[-1]: i for i, name in enumerate(zeilen[kopf])}
        for z in zeilen[kopf + 1:]:
            if len(z) <= max(spalte["start_time"], spalte["end_time"], spalte["stage"]):
                continue
            art = ARTEN.get(z[spalte["stage"]].strip())
            a, b = (z[spalte[s]].strip() for s in ("start_time", "end_time"))
            if art and a and b:
                a, b = _zeitstempel(a), _zeitstempel(b)
                if b > von and a < bis:
                    phasen[a, b] = {"art": art, "von": a, "bis": b}        # doppelte Einträge aus mehreren Exporten
    return [phasen[schluessel] for schluessel in sorted(phasen)]


def vergleiche(phasen: list[dict], traum: list[tuple], im_bett, t0: float, abschnitt: int) -> dict:
    """Wie gut passen die vermuteten Traumphasen zu den REM-Phasen der Uhr?"""
    n = len(im_bett)
    phasen = [p for p in phasen if p["bis"] > t0 and p["von"] < t0 + n * abschnitt]
    zeit = t0 + (np.arange(n) + 0.5) * abschnitt
    uhr, gemessen = np.full(n, ""), np.zeros(n, bool)
    for p in phasen:
        uhr[(zeit >= p["von"]) & (zeit < p["bis"])] = p["art"][0]
    for a, b in traum:
        gemessen[a:b] = True
    gilt = (uhr != "") & im_bett
    minuten = {art: round((uhr == art[0]).sum() * abschnitt / 60) for art in ARTEN.values()}
    rem, kappa = (uhr == "r")[gilt], None
    if gilt.any():
        gleich = (rem == gemessen[gilt]).mean()
        zufall = rem.mean() * gemessen[gilt].mean() + (1 - rem.mean()) * (1 - gemessen[gilt].mean())
        kappa = round(float((gleich - zufall) / (1 - zufall)), 2) if zufall < 1 else None

    # REM-Phasen mit höchstens 15 min Unterbrechung zusammenfassen und den Beginn vergleichen
    remphasen = []
    for p in phasen:
        if p["art"] == "rem":
            if remphasen and p["von"] - remphasen[-1][1] <= 15 * 60:
                remphasen[-1][1] = p["bis"]
            else:
                remphasen.append([p["von"], p["bis"]])
    getroffen = []
    for von, bis in remphasen:
        nah = [t0 + a * abschnitt - von for a, b in traum if t0 + b * abschnitt > von - 600 and t0 + a * abschnitt < bis]
        getroffen.append(round(nah[0] / 60) if nah else None)
    beginn = datetime.fromtimestamp(t0).astimezone()
    text = lambda wann: (beginn + timedelta(seconds=wann - t0)).isoformat(timespec="seconds")
    return {"minuten": minuten, "rem": [{"von": text(a), "bis": text(b)} for a, b in remphasen],
            "rem_phasen": len(remphasen), "davon_gefunden": sum(g is not None for g in getroffen),
            "beginn_abweichung_min": getroffen, "kappa_rem": kappa}
