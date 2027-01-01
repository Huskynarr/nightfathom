"""Gemeinsame Bausteine der HTML-Seiten (Übersicht und Arztblatt). Alles steht in einer Datei, ohne Internet."""

from __future__ import annotations

from datetime import datetime, timedelta

NBSP = "\u00a0"          # geschütztes Leerzeichen: Zahl und Einheit bleiben in einer Zeile
TAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def zeit(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=None)


def im_bett(e: dict) -> tuple[datetime, datetime]:
    """Vom ersten bis zum letzten Abschnitt, in dem jemand im Bett lag."""
    status, schritt = e["status"], timedelta(seconds=e["abschnitt_s"])
    leer_vorn, leer_hinten = len(status) - len(status.lstrip("-")), len(status) - len(status.rstrip("-"))
    return zeit(e["beginn"]) + leer_vorn * schritt, zeit(e["ende"]) - leer_hinten * schritt


def abend(e: dict):
    """Der Tag, zu dem die Nacht gehört: auch wer erst um 1 Uhr ins Bett geht, zählt zum Abend davor."""
    return (im_bett(e)[0] - timedelta(hours=12)).date()


def tag(datum) -> str:
    return f"{TAGE[datum.weekday()]}{NBSP}{datum:%d.%m.}"


def komma(wert, stellen=1) -> str:
    return "–" if wert is None else f"{wert:.{stellen}f}".replace(".", ",")


def stunden(minuten) -> str:
    minuten = round(minuten)
    return f"{minuten // 60}{NBSP}h{NBSP}{minuten % 60:02d}"


def rechteck(x, y, breite, hoehe, klasse, titel="") -> str:
    inhalt = f"<title>{titel}</title>" if titel else ""
    return f'<rect class="{klasse}" x="{x:.1f}" y="{y:.1f}" width="{max(breite, 0.6):.1f}" height="{hoehe:.1f}">{inhalt}</rect>'


FARBEN = """
:root{--grund:#fff;--tinte:#191919;--grau:#5f6368;--linie:#e3e5e8;--flaeche:#f5f6f8;
--ruhig:#a9cdf7;--unruhig:#e8642a;--traum:#6a4ce2;--atem:#1f6fca}
"""
DUNKEL = """
@media (prefers-color-scheme:dark){:root{--grund:#12161c;--tinte:#eef1f5;--grau:#a3abb6;--linie:#2b323c;--flaeche:#1a2029;
--ruhig:#35618f;--unruhig:#f08a54;--traum:#a594ff;--atem:#7fb6f5}}
"""
