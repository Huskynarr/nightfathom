"""Eine Nacht auswerten: verlauf.csv (alle 30 s), ergebnis.json (Kennzahlen) und bericht.png."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from tiefschlaf import __version__
from tiefschlaf.atmung import (BEWEGUNG_DM2, FENSTER, MIN_GUETE, SICHER_GUETE, atmung, bewegte_flaeche, kachelflaeche,
                               ruhigster_teil)
from tiefschlaf.automatik import erlaubte_kacheln
from tiefschlaf.bericht import zeichne
from tiefschlaf.einstellungen import Einstellungen, alle_naechte
from tiefschlaf.kamera import EINHEIT
from tiefschlaf.pausen import RUHIG_DM2, finde_pausen
from tiefschlaf.speicher import laeufe, lade_nacht

ABSCHNITT = 30           # Auswertung in 30-Sekunden-Abschnitten (wie im Schlaflabor)
GROSS_DM2 = 20           # ab dieser Fläche ist es eine größere Bewegung
UNRUHIG_S = 5            # so viele bewegte Sekunden machen einen Abschnitt unruhig
TRAUM_PROZENT = 11.5     # ab dieser geglätteten Schwankung der Atemabstände wird Traumschlaf vermutet

RUHIG, UNRUHIG, LEER = "r", "u", "-"


def atmung_je_abschnitt(D, fps, form, erlaubt, flaeche, n):
    """(Atemzüge/min, Schwankung in %, beteiligte Kacheln) je Abschnitt, NaN ohne glaubhaftes Atemsignal."""
    rate, guete, schwankung = np.full((3, n), np.nan)
    kacheln = np.zeros((n, D.shape[1]), bool)
    for i in range(n):
        a = max(0, i * ABSCHNITT - (FENSTER - ABSCHNITT) // 2)
        r0, r1 = ruhigster_teil(flaeche[a:a + FENSTER])  # nur der längste Teil ohne Bewegung zählt
        rate[i], guete[i], schwankung[i], kacheln[i] = atmung(D[(a + r0) * fps:(a + r1) * fps], fps, form, erlaubt)
    rate[guete < MIN_GUETE] = np.nan
    for a, b in laeufe(~np.isnan(rate)):
        if b - a < 3:                                    # einzelne schwache Treffer sind meist Zufall
            schwach = np.arange(a, b)[guete[a:b] < SICHER_GUETE]
            rate[schwach] = np.nan
    schwankung[np.isnan(rate)] = np.nan
    return rate, schwankung, kacheln


def _liegt_noch_da(D, fps, dm2, ruhig_atmend, a, b):
    """Kein Atem messbar, aber die Oberfläche ist dieselbe wie kurz davor oder danach, als jemand ruhig atmete:
    dann ist niemand aufgestanden. Wer das Bett verlässt, verändert eine viel größere Fläche."""
    hoehe = lambda von, bis: np.median(D[von * ABSCHNITT * fps:bis * ABSCHNITT * fps:fps], axis=0) * EINHEIT
    mitte = hoehe(a, b)
    davor, danach = np.flatnonzero(ruhig_atmend[max(0, a - 20):a]), np.flatnonzero(ruhig_atmend[b:b + 20])
    for i in (*(max(0, a - 20) + davor[-1:]), *(b + danach[:1])):
        vergleich = hoehe(i, i + 1)
        anders = (np.abs(mitte - vergleich) > 50) & (mitte > 0) & (vergleich > 0)
        if dm2[anders].sum() < GROSS_DM2:
            return True
    return False


def status_je_abschnitt(D, da, fps, dm2, atmet, bewegt_s):
    n = len(atmet)
    status = np.where(bewegt_s >= UNRUHIG_S, UNRUHIG, RUHIG).astype(object)
    for a, b in laeufe(~atmet & (bewegt_s == 0)):        # mindestens 1,5 min weder Atmung noch Bewegung
        if b - a >= 3 and not (b - a < 40 and _liegt_noch_da(D, fps, dm2, atmet & (bewegt_s == 0), a, b)):
            status[a:b] = LEER
    daten = da[:n * ABSCHNITT * fps].reshape(n, -1).mean(axis=1) > 0.5
    status[~daten] = LEER
    for a, b in laeufe(status != LEER):
        if not atmet[a:b].any():                         # nur Bewegung, nie Atmung: niemand liegt im Bett
            status[a:b] = LEER
    return status


def geglaettet(werte, k=8):
    return np.array([np.nanmedian(w) if np.isfinite(w := werte[max(0, i - k):i + k + 1]).sum() >= 3 else np.nan
                     for i in range(len(werte))])


def vermutete_traumphasen(schwankung, status):
    """Phasen mit anhaltend unregelmäßigem Atem als [(Abschnitt von, bis), ...]. Eine Schätzung, keine Messung."""
    im_bett = np.flatnonzero(status != LEER)
    if not len(im_bett):
        return []
    glatt = geglaettet(schwankung)
    phasen = []
    for a, b in laeufe((glatt >= TRAUM_PROZENT) & (status != LEER)):
        if b - a < 8 or a < im_bett[0] + 60:             # zu kurz, oder noch das Einschlafen in der ersten halben Stunde
            continue
        if phasen and a - phasen[-1][1] <= 20:           # bis 10 min Abstand gehört es zusammen
            phasen[-1] = (phasen[-1][0], b)
        else:
            phasen.append((a, b))
    return phasen


def zuckungen_in_reihen(flaeche):
    """Kurze kleine Bewegungen, von denen mindestens 4 im Abstand von 5 bis 90 s aufeinander folgen."""
    aktiv = np.convolve(flaeche >= RUHIG_DM2, np.ones(3), "same") > 0
    zeiten = [a for a, b in laeufe(aktiv) if b - a <= 12 and flaeche[a:b].max() < GROSS_DM2]
    reihen, reihe = [], []
    for t in zeiten:
        if reihe and not 5 <= t - reihe[-1] <= 90:
            reihen.append(reihe)
            reihe = []
        reihe.append(t)
    return sum(len(r) for r in [*reihen, reihe] if len(r) >= 4)


def werte_aus(ordner: Path, e: Einstellungen, uhr_phasen=None, melde=print) -> dict:
    """uhr_phasen: Schlafphasen einer Uhr für diese Zeit, siehe uhr.py."""
    from tiefschlaf.uhr import vergleiche

    ordner = Path(ordner)
    t0, D, da, info = lade_nacht(ordner, melde)
    fps, form = info["fps"], (info["zeilen"], info["spalten"])
    if len(D) < 90 * fps:
        raise SystemExit(f"{ordner} ist zu kurz, es braucht mindestens 90 Sekunden.")
    erlaubt = erlaubte_kacheln(e.bereich)
    abstand, dm2 = kachelflaeche(D, fps, form, info["sichtfeld_grad"])
    flaeche = bewegte_flaeche(D, fps, dm2 * erlaubt, form)
    n = len(flaeche) // ABSCHNITT
    bewegt_s = (flaeche[:n * ABSCHNITT].reshape(n, -1) >= BEWEGUNG_DM2).sum(axis=1)
    rate, schwankung, kacheln = atmung_je_abschnitt(D, fps, form, erlaubt, flaeche, n)
    atmet = ~np.isnan(rate)
    status = status_je_abschnitt(D, da, fps, dm2 * erlaubt, atmet, bewegt_s)
    im_bett = status != LEER
    stunden = im_bett.sum() * ABSCHNITT / 3600

    aktiv = np.convolve(flaeche >= BEWEGUNG_DM2, np.ones(5), "same") > 0    # Pausen bis 5 s gehören zur selben Bewegung
    grosse = sum(flaeche[a:b].max() >= GROSS_DM2 for a, b in laeufe(aktiv))
    pausen = [(s, dauer) for s, dauer in finde_pausen(D, fps, form, erlaubt, flaeche)
              if s // ABSCHNITT < n and im_bett[int(s // ABSCHNITT)]]
    traum = vermutete_traumphasen(schwankung, status)
    beginn = datetime.fromtimestamp(t0).astimezone()     # ab hier wird gezählt: kein Sprung bei der Zeitumstellung
    text = lambda sekunden: (beginn + timedelta(seconds=sekunden)).isoformat(timespec="seconds")
    runde = lambda wert, stellen=1: None if not np.isfinite(wert) else round(float(wert), stellen)
    quantil = lambda q: runde(np.nanpercentile(rate, q)) if atmet.any() else None
    fuenf = range(0, n, 10)                              # Verlauf für Übersicht und Arztblatt: je 5 Minuten ein Wert

    ergebnis = {
        "version": __version__, "aufnahme": ordner.name, "abschnitt_s": ABSCHNITT,
        "beginn": text(0), "ende": text(n * ABSCHNITT),
        "im_bett_min": round(stunden * 60), "ruhig_min": round((status == RUHIG).sum() * ABSCHNITT / 60),
        "ruhig_prozent": round(100 * (status == RUHIG).sum() / max(im_bett.sum(), 1)),
        "bewegungen": int(grosse), "bewegungen_pro_stunde": runde(grosse / stunden) if stunden else None,
        "zuckungen_in_reihen": zuckungen_in_reihen(flaeche),
        "atem": {"median": quantil(50), "p10": quantil(10), "p90": quantil(90)},
        "pausen": [{"zeit": text(s), "sekunden": round(dauer, 1)} for s, dauer in pausen],
        "traumphasen": [{"von": text(a * ABSCHNITT), "bis": text(b * ABSCHNITT)} for a, b in traum],
        "signal_prozent": round(100 * atmet[im_bett].mean()) if im_bett.any() else 0,
        "status": "".join(status),
        "atem_5min": [runde(np.nanmedian(rate[i:i + 10])) if atmet[i:i + 10].sum() >= 3 else None for i in fuenf],
        "bewegung_5min": [int(bewegt_s[i:i + 10].sum()) for i in fuenf],
        "uhr": vergleiche(uhr_phasen, traum, im_bett, t0, ABSCHNITT) if uhr_phasen else None,
    }
    (ordner / "ergebnis.json").write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")

    komma = lambda wert, stellen=1: f"{wert:.{stellen}f}".replace(".", ",") if np.isfinite(wert) else ""
    woerter = {RUHIG: "ruhig", UNRUHIG: "unruhig", LEER: "leer oder keine Daten"}
    with open(ordner / "verlauf.csv", "w", newline="", encoding="utf-8-sig") as f:
        schreiber = csv.writer(f, delimiter=";")         # Semikolon und Komma: passt zu deutschem Excel
        schreiber.writerow(["zeit", "status", "atemzuege_pro_min", "atemschwankung_prozent", "bewegte_sekunden"])
        for i in range(n):
            schreiber.writerow([f"{beginn + timedelta(seconds=i * ABSCHNITT):%d.%m.%Y %H:%M:%S}", woerter[status[i]],
                                komma(rate[i]), komma(schwankung[i], 0), bewegt_s[i]])

    treffer = kacheln[atmet].mean(axis=0) if atmet.any() else np.zeros(D.shape[1])
    zeichne(ordner / "bericht.png", ergebnis, t0, status, bewegt_s, rate, schwankung, geglaettet(schwankung),
            abstand.reshape(form), treffer.reshape(form), e.bereich, uhr_phasen)
    return ergebnis


def lade_ergebnis(ordner: Path) -> dict | None:
    datei = Path(ordner) / "ergebnis.json"
    return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else None


def ausgewertete_naechte(e: Einstellungen) -> list[tuple[Path, dict]]:
    """(Ordner, Ergebnis) aller ausgewerteten Nächte mit mindestens einer Stunde im Bett, älteste zuerst."""
    return [(ordner, r) for ordner in alle_naechte(e) if (r := lade_ergebnis(ordner)) and r["im_bett_min"] >= 60]
