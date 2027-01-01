"""Befehle: tiefschlaf einrichten | vorschau | planen | nacht | stopp | aufnahme | auswertung | uebersicht | uhr | arzt | demo"""

from __future__ import annotations

import argparse
import sys
import traceback
import webbrowser
from dataclasses import replace
from datetime import datetime, time, timedelta
from pathlib import Path

from tiefschlaf import __version__, arztblatt, automatik, planen, uebersicht
from tiefschlaf.automatik import naechster, nimm_auf
from tiefschlaf.auswertung import werte_aus
from tiefschlaf.einstellungen import alle_naechte, bereich, ini_datei, lade, schreibe, uhrzeit, zielordner
from tiefschlaf.speicher import wach_halten
from tiefschlaf.uhr import lies_export

UTF8 = [s.reconfigure(encoding="utf-8", errors="replace") for s in (sys.stdout, sys.stderr) if hasattr(s, "reconfigure")]


def protokollant(e, jetzt=datetime.now):
    """Meldungen auf die Konsole und in tiefschlaf.log: die geplante Nacht läuft ohne Fenster."""
    def melde(text):
        zeile = f"{jetzt():%d.%m.%Y %H:%M:%S}  {text}"
        print(zeile, flush=True)
        try:
            with open(zielordner(e, lambda _: None) / "tiefschlaf.log", "a", encoding="utf-8") as f:
                f.write(zeile + "\n")
        except OSError:
            pass
    return melde


def _beginn(ordner) -> float:
    return datetime.strptime(ordner.name[:19], "%Y-%m-%d_%H-%M-%S").timestamp()


def _auswerten(ordner, e, melde):
    phasen = None
    if e.uhr_export and e.uhr_export.exists():
        try:
            phasen = lies_export(e.uhr_export, _beginn(ordner), _beginn(ordner) + 24 * 3600)
        except Exception as fehler:                      # unbekanntes Format: die Nacht trotzdem auswerten
            melde(f"Den Uhr-Export kann ich nicht lesen ({type(fehler).__name__}: {fehler})")
    r = werte_aus(ordner, e, phasen or None, melde)
    zahl = str(r["atem"]["median"]).replace(".", ",")
    text = (f"{ordner.name}: {r['im_bett_min'] // 60} h {r['im_bett_min'] % 60:02d} min im Bett, {r['ruhig_prozent']} % ruhig, "
            f"{zahl} Atemzüge pro Minute, {len(r['pausen'])} Atempause{'n' * (len(r['pausen']) != 1)} ab 10 s")
    melde(text + (f", Uhr: {r['uhr']['davon_gefunden']} von {r['uhr']['rem_phasen']} REM-Phasen gefunden" if r["uhr"] else ""))
    return r


def _oeffnen(datei):
    if datei:
        webbrowser.open(Path(datei).resolve().as_uri())


def nacht(e, geplant=False, kamera=None, jetzt=datetime.now, sofort=False, minuten=None):
    """Die ganze Kette: aufnehmen, auswerten, Übersicht erneuern."""
    melde = protokollant(e, jetzt)
    start = jetzt()
    if geplant:                                          # PC war abends aus: nicht erst am Vormittag nachholen
        morgens = datetime.combine(start.date(), e.fruehestes_ende)
        if morgens <= start < morgens + timedelta(hours=12):
            melde("Der geplante Start ist verpasst, heute gibt es keine Aufnahme")
            return None
    wach_halten(True)
    try:
        ordner = nimm_auf(e, kamera, melde, sofort, minuten)
        if ordner:
            _auswerten(ordner, e, melde)
            seite = uebersicht.schreibe(e, melde)
            if seite:
                melde(f"Übersicht: {seite}")
        return ordner
    except SystemExit as ende:
        melde(str(ende))
        raise SystemExit(1)
    except Exception:                                    # ohne Fenster sieht das sonst niemand
        melde("Unerwarteter Fehler:\n" + traceback.format_exc())
        raise SystemExit(1)
    finally:
        wach_halten(False)


def demo(ziel: Path, naechte: int):
    """Simulierte Nächte durch dieselbe Kette schicken wie echte."""
    from tiefschlaf.einstellungen import Einstellungen
    from tiefschlaf.simulation import SimKinect

    e = Einstellungen(ordner=ziel, ersatz=ziel)
    for i in range(naechte):
        abend = datetime.combine(datetime.now().date() - timedelta(days=naechte - i), time(22, 30))
        kamera = SimKinect(abend.timestamp(), im_bett=((20 + 17 * i % 50, 230), (236, 470 + 23 * i % 60)),
                           pausen=((200, 13), (385 + i, 16))[:i % 3], wechsel_alle=(2, 16), hub=3.5 + i % 2,
                           rate=14.5 + 0.7 * (i % 3), saat=i + 1)
        nacht(e, kamera=kamera, jetzt=lambda k=kamera: datetime.fromtimestamp(k.jetzt()))
    return uebersicht.schreibe(e), arztblatt.schreibe(e, naechte)


def main(argumente=None):
    try:
        _main(argumente)
    except KeyboardInterrupt:
        raise SystemExit("Abgebrochen")


def _main(argumente):
    p = argparse.ArgumentParser(prog="tiefschlaf", description="Schlaf mit einer Tiefenkamera messen, ohne Bilder zu speichern.")
    p.add_argument("--version", action="version", version=f"Tiefschlaf {__version__}")
    befehle = p.add_subparsers(dest="befehl", metavar="BEFEHL")
    b = befehle.add_parser("einrichten", help=f"Einstellungen anlegen oder ändern ({ini_datei()})")
    b.add_argument("--ordner", type=Path, help="wohin die Nächte sollen, z. B. D:/Schlafaufnahmen")
    b.add_argument("--bereich", type=int, nargs=4, metavar=("SPALTE1", "ZEILE1", "SPALTE2", "ZEILE2"),
                   help="nur diesen Ausschnitt auswerten, siehe Karte im Nachtbericht (ganzes Bild: 0 0 40 36)")
    b.add_argument("--uhr", type=Path, help="Ordner mit den Datenexporten von Samsung Health")
    b = befehle.add_parser("vorschau", help="Kamera ausrichten, Testbild machen")
    b.add_argument("sekunden", type=int, nargs="?", default=0, help="Testbild erst nach so vielen Sekunden (Zeit zum Hinlegen)")
    b = befehle.add_parser("nacht", help="warten, bis jemand im Bett liegt, aufnehmen, morgens auswerten")
    b.add_argument("--geplant", action="store_true", help=argparse.SUPPRESS)
    befehle.add_parser("stopp", help="die laufende Nacht jetzt beenden und auswerten")
    b = befehle.add_parser("aufnahme", help="sofort aufnehmen, bis Q gedrückt wird")
    b.add_argument("--minuten", type=float, help="nach dieser Zeit von selbst aufhören")
    b = befehle.add_parser("auswertung", help="Nächte neu auswerten (ohne Angabe die letzte)")
    b.add_argument("ordner", type=Path, nargs="*")
    b.add_argument("--alle", action="store_true", help="alle vorhandenen Nächte")
    befehle.add_parser("uebersicht", help="Seite mit allen Nächten erneuern und öffnen")
    b = befehle.add_parser("uhr", help="Schlafphasen aus einem Samsung-Health-Export übernehmen")
    b.add_argument("pfad", type=Path, nargs="?", help="Ordner oder Zip (Standard: der eingerichtete Ordner)")
    b = befehle.add_parser("arzt", help="druckfertiges Arztblatt der letzten Nächte")
    b.add_argument("--naechte", type=int, default=3)
    b = befehle.add_parser("planen", help="jeden Abend automatisch starten (Windows)")
    b.add_argument("uhrzeit", type=uhrzeit, nargs="?", default=time(21, 30), metavar="HH:MM")
    b.add_argument("--aus", action="store_true", help="den automatischen Start wieder abschalten")
    b = befehle.add_parser("demo", help="ohne Kamera ausprobieren: simulierte Nächte")
    b.add_argument("--naechte", type=int, default=3)
    b.add_argument("--ordner", type=Path, default=Path("tiefschlaf-demo"))
    a = p.parse_args(argumente)

    if not a.befehl:
        return p.print_help()
    if a.befehl == "demo":
        seiten = demo(a.ordner.resolve(), max(1, a.naechte))
        print("\n".join(map(str, seiten)))
        return _oeffnen(seiten[0])
    e = lade()
    if a.befehl == "einrichten":
        neu = {"ordner": a.ordner, "bereich": bereich(" ".join(map(str, a.bereich))) if a.bereich else None, "uhr_export": a.uhr}
        print(f"Einstellungen: {schreibe(replace(e, **{k: w for k, w in neu.items() if w is not None}))}")
    elif a.befehl == "vorschau":
        from tiefschlaf.vorschau import vorschau
        vorschau(e, a.sekunden)
    elif a.befehl == "nacht":
        nacht(e, a.geplant)
    elif a.befehl == "stopp":
        automatik.STOPP.write_text("")
        print("Die laufende Nacht endet jetzt, Bericht und Übersicht sind in ein bis zwei Minuten fertig.")
    elif a.befehl == "aufnahme":
        nacht(e, sofort=True, minuten=a.minuten)
    elif a.befehl in ("auswertung", "uhr"):
        if a.befehl == "uhr":
            e = replace(e, uhr_export=a.pfad or e.uhr_export)
            if not e.uhr_export or not e.uhr_export.exists():
                raise SystemExit("Wo liegt der Export? Zum Beispiel: tiefschlaf uhr C:/Users/du/Downloads/samsunghealth_...")
            phasen = lies_export(e.uhr_export)
            if not phasen:
                raise SystemExit(f"In {e.uhr_export} stehen keine Schlafphasen (Datei com.samsung.health.sleep_stage...csv).")
            naechte = [o for o in alle_naechte(e) if any(
                ph["bis"] > _beginn(o) and ph["von"] < naechster(_beginn(o), e.spaetestes_ende) for ph in phasen)]
        else:
            naechte = alle_naechte(e) if a.alle else a.ordner or alle_naechte(e)[-1:]
        if not naechte:
            raise SystemExit("Es gibt noch keine passende Nacht.")
        for ordner in naechte:
            _auswerten(ordner, e, print)
        _oeffnen(uebersicht.schreibe(e))
    elif a.befehl == "uebersicht":
        datei = uebersicht.schreibe(e)
        if not datei:
            raise SystemExit("Es gibt noch keine ausgewertete Nacht.")
        print(datei)
        _oeffnen(datei)
    elif a.befehl == "arzt":
        datei = arztblatt.schreibe(e, a.naechte)
        if not datei:
            raise SystemExit("Es gibt noch keine ausgewertete Nacht.")
        print(f"{datei}\nIm Browser mit Strg+P drucken oder als PDF speichern.")
        _oeffnen(datei)
    elif a.befehl == "planen":
        if a.aus:
            planen.aufheben()
            print("Der automatische Start ist abgeschaltet.")
        else:
            planen.planen(a.uhrzeit)
            print(f"Ab jetzt startet Tiefschlaf jeden Tag um {a.uhrzeit:%H:%M} Uhr von selbst.")
