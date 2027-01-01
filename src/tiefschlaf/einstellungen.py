"""Einstellungen: Vorgaben stehen hier, eigene Werte in tiefschlaf.ini im Benutzerordner."""

from __future__ import annotations

import configparser
import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path

GANZES_BILD = (0, 0, 40, 36)

INI = """\
# Einstellungen für Tiefschlaf. Nach dem Ändern einfach speichern, ein Neustart ist nicht nötig.

[ordner]
# Hier landen alle Nächte. Ist das Laufwerk nicht angeschlossen, wird der Ersatzordner benutzt.
aufnahmen = {ordner}
ersatz = {ersatz}

[bett]
# Ausgewerteter Ausschnitt des 40 x 36 Felder großen Rasters: Spalte1 Zeile1 Spalte2 Zeile2.
# Die Karte im Nachtbericht zeigt ihn als Rahmen. 0 0 40 36 = ganzes Bild.
bereich = {bereich}

[automatik]
# Vor fruehestes_ende wird bei leerem Bett nur pausiert, danach ist die Nacht zu Ende.
fruehestes_ende = {fruehestes_ende}
spaetestes_ende = {spaetestes_ende}
# So lange muss das Bett leer sein, bis es als verlassen gilt.
leer_minuten = {leer_minuten}

[uhr]
# Ordner, in dem die Datenexporte von Samsung Health liegen (leer = keine Uhr).
export = {uhr_export}
"""


@dataclass(frozen=True)
class Einstellungen:
    ordner: Path = Path.home() / "Schlafaufnahmen"
    ersatz: Path = Path.home() / "Schlafaufnahmen"
    bereich: tuple = GANZES_BILD
    fruehestes_ende: time = time(5, 0)
    spaetestes_ende: time = time(12, 0)
    leer_minuten: int = 20
    uhr_export: Path | None = None


def ini_datei() -> Path:
    return Path(os.environ.get("TIEFSCHLAF_INI") or Path.home() / "tiefschlaf.ini")


def uhrzeit(text: str) -> time:
    """Versteht 7:30, 7.30 und 7."""
    text = text.lower().replace("uhr", "").replace(".", ":").strip()
    return datetime.strptime(text if ":" in text else text + ":00", "%H:%M").time()


def bereich(text: str) -> tuple:
    s0, z0, s1, z1 = (int(zahl) for zahl in text.replace(",", " ").split())
    if not (0 <= s0 < s1 <= 40 and 0 <= z0 < z1 <= 36):
        raise ValueError("Der Bereich muss im 40 x 36 Felder großen Raster liegen, z. B. 0 12 34 36.")
    return s0, z0, s1, z1


def lade(datei: Path | None = None) -> Einstellungen:
    datei = datei or ini_datei()
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(datei, encoding="utf-8-sig")
    wert = lambda abschnitt, name: ini.get(abschnitt, name, fallback="").strip()
    umwandeln = {
        "ordner": ("ordner", "aufnahmen", lambda t: Path(t).expanduser()),
        "ersatz": ("ordner", "ersatz", lambda t: Path(t).expanduser()),
        "bereich": ("bett", "bereich", bereich),
        "fruehestes_ende": ("automatik", "fruehestes_ende", uhrzeit),
        "spaetestes_ende": ("automatik", "spaetestes_ende", uhrzeit),
        "leer_minuten": ("automatik", "leer_minuten", int),
        "uhr_export": ("uhr", "export", lambda t: Path(t).expanduser()),
    }
    gefunden = {}
    for feld, (abschnitt, name, wandle) in umwandeln.items():
        text = wert(abschnitt, name)
        if text:
            try:
                gefunden[feld] = wandle(text)
            except ValueError as fehler:
                raise SystemExit(f"{datei}: {name} = {text} verstehe ich nicht. {fehler}")
    return Einstellungen(**gefunden)


def schreibe(e: Einstellungen, datei: Path | None = None) -> Path:
    datei = datei or ini_datei()
    datei.write_text(INI.format(
        ordner=e.ordner.as_posix(), ersatz=e.ersatz.as_posix(), bereich=" ".join(map(str, e.bereich)),
        fruehestes_ende=f"{e.fruehestes_ende:%H:%M}", spaetestes_ende=f"{e.spaetestes_ende:%H:%M}",
        leer_minuten=e.leer_minuten, uhr_export=e.uhr_export.as_posix() if e.uhr_export else ""),
        encoding="utf-8")
    return datei


def zielordner(e: Einstellungen, melde=print) -> Path:
    """Der eingestellte Ordner, oder der Ersatz, wenn das Laufwerk gerade fehlt."""
    try:
        e.ordner.mkdir(parents=True, exist_ok=True)
        return e.ordner
    except OSError:
        melde(f"{e.ordner} ist nicht erreichbar, ich nehme stattdessen {e.ersatz}.")
        e.ersatz.mkdir(parents=True, exist_ok=True)
        return e.ersatz


def alle_naechte(e: Einstellungen) -> list[Path]:
    """Alle Aufnahmeordner, älteste zuerst. Der Name beginnt mit Datum und Uhrzeit."""
    ordner = {p.parent.name: p.parent for basis in (e.ersatz, e.ordner) for p in basis.glob("*/info.json")}
    return [ordner[name] for name in sorted(ordner)]
