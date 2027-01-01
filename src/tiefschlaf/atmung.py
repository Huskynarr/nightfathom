"""Atmung und Bewegung im Abstandsraster finden."""

from __future__ import annotations

import numpy as np

from tiefschlaf.kamera import EINHEIT
from tiefschlaf.speicher import laeufe

FENSTER = 60             # Fensterlänge für die Atemfrequenz in Sekunden
BEWEGUNG_MM = 15         # so viel Abstandsänderung in 1 s gilt als Bewegung
BEWEGUNG_DM2 = 3         # ab dieser bewegten Fläche zählt eine Sekunde als bewegt
SPRUNG_MM = 40           # Kacheln mit größeren Sprüngen zählen nicht zur Atmung
MIN_GUETE = 0.35         # Mindestgüte des Atemsignals (0-1)
SICHER_GUETE = 0.6       # ab hier zählt ein Atemsignal auch allein
MIN_RUHE = 20            # so viele Sekunden ohne Bewegung braucht eine Atemmessung mindestens


def nachbarn(maske, form):
    """Wie viele der 8 Nachbarkacheln sind ebenfalls True? (maske: ... x Kachel)"""
    m = np.pad(maske.reshape(-1, *form).astype(np.int8), ((0, 0), (1, 1), (1, 1)))
    summe = sum(np.roll(m, (dz, ds), (1, 2)) for dz in (-1, 0, 1) for ds in (-1, 0, 1)) - m
    return summe[:, 1:-1, 1:-1].reshape(maske.shape)


def kachelflaeche(D, fps, form, sichtfeld):
    """(mittlerer Abstand in mm, abgedeckte Fläche in dm²) je Kachel."""
    abstand = np.array([np.median(k[k > 0]) if (k > 0).any() else 0 for k in D[::fps * 60].T]) * EINHEIT
    breite, hoehe = (2 * np.tan(np.radians(winkel / 2)) for winkel in sichtfeld)
    return abstand, (abstand / 100) ** 2 * (breite / form[1]) * (hoehe / form[0])


def bewegte_flaeche(D, fps, dm2, form):
    """Bewegte Fläche in dm² für jede Sekunde (nur zusammenhängende Bewegung zählt)."""
    sekunden = len(D) // fps
    B = np.zeros((sekunden, D.shape[1]), bool)
    for a in range(1, sekunden, 600):
        b = min(a + 600, sekunden)
        x = D[(a - 1) * fps:b * fps].astype(np.int32)
        neu, alt = x[fps:], x[:-fps]
        sprung = (np.abs(neu - alt) > BEWEGUNG_MM / EINHEIT) & (neu > 0) & (alt > 0)
        B[a:b] = sprung.reshape(b - a, fps, -1).any(axis=1)
    if sekunden > 600:
        B[:, B.mean(axis=0) > 0.3] = False               # dauernd flackernde Kanten ignorieren
    teile = (B[i:i + 600] for i in range(0, sekunden, 600))
    return np.concatenate([(b & (nachbarn(b, form) >= 3)) @ dm2 for b in teile])


def gemeinsamer_verlauf(G, kacheln):
    """Erste Hauptkomponente der Spektren und der (komplexe) Anteil jeder Kachel daran."""
    u = np.linalg.svd(G[:, kacheln], full_matrices=False)[0][:, 0]
    return u, u.conj() @ G


def atmung(x, fps, form, erlaubt=True):
    """Gemeinsames Atemsignal in einem Fenster (Zeit x Kachel) suchen, nur in erlaubten Kacheln.

    Liefert (Atemzüge/min, Güte 0-1, Schwankung der Atemabstände in %, beteiligte Kacheln).
    """
    n = len(x)
    beteiligt = np.zeros(x.shape[1], bool)
    nichts = (np.nan, 0.0, np.nan, beteiligt)
    if n < MIN_RUHE * fps:
        return nichts
    gueltig = (x > 0).mean(axis=0) > 0.95
    if gueltig.sum() < 9:
        return nichts
    x = x.astype(np.float32) * EINHEIT
    x = np.where(x > 0, x, np.median(x, axis=0))
    t = np.linspace(-1, 1, n, dtype=np.float32)[:, None]
    x -= x.mean(axis=0)
    x -= t * (t * x).sum(axis=0) / (t * t).sum()         # langsame Drift entfernen

    # Spektrum jeder Kachel im Atembereich, bezogen auf ihr eigenes schnelles Rauschen
    f = np.fft.rfftfreq(n, 1 / fps)
    F = np.fft.rfft(x * np.hanning(n)[:, None], axis=0)
    rauschen = np.sqrt((np.abs(F[f >= 1.2]) ** 2).mean(axis=0)) + 1e-6
    G = F[(f >= 0.1) & (f <= 0.55)] / rauschen
    staerke = (np.abs(G) ** 2).max(axis=0)
    dabei = gueltig & erlaubt & (np.ptp(x, axis=0) < SPRUNG_MM) & (staerke > 12)    # Sprung = Kante, Bewegung
    if dabei.sum() < 4:
        return nichts

    # Atmende Kacheln schwingen viel stärker als die übrigen. Zieht eine große Decke das halbe Bild
    # mit, fehlt dieser Vergleich; dann zählt, was nach Abzug des gemeinsamen Verlaufs übrig bleibt
    u, anteil = gemeinsamer_verlauf(G, dabei)
    rest = (np.abs(G - np.outer(u, anteil)) ** 2).max(axis=0)
    folgt = np.abs(anteil) ** 2 * (np.abs(u) ** 2).max() > 8 * np.median(rest[gueltig])
    if (dabei & folgt).sum() > 0.25 * gueltig.sum():
        dabei &= folgt
    else:
        dabei &= staerke > 8 * np.median(staerke[gueltig])
    dabei &= nachbarn(dabei, form) >= 3                  # keine Einzelgänger
    if dabei.sum() < 4:
        return nichts
    anteil = gemeinsamer_verlauf(G, dabei)[1]
    signal = np.fft.irfft(np.fft.rfft(x[:, dabei] / rauschen[dabei], axis=0) @ anteil[dabei].conj(), n)

    fein = np.fft.rfftfreq(4096, 1 / fps)
    P = np.abs(np.fft.rfft(signal * np.hanning(n), 4096)) ** 2
    im_band = np.flatnonzero((fein >= 0.1) & (fein <= 0.55))
    i = im_band[np.argmax(P[im_band])]
    if i in (im_band[0], im_band[-1]):                   # nur Drift, kein echter Gipfel
        return nichts
    f0 = fein[i]
    breite = 2.1 * fps / n                               # so breit ist ein Gipfel bei dieser Fensterlänge
    nah = (np.abs(fein - f0) < breite) | (np.abs(fein - 2 * f0) < breite)
    guete = P[nah].sum() / P[(fein > 0.07) & (fein < 1.2)].sum()

    # Einzelne Atemzüge zählen: Maxima des um f0 gefilterten, 4-fach feiner abgetasteten Signals
    S = np.fft.rfft(signal)
    S[(f < 0.5 * f0) | (f > 1.7 * f0)] = 0
    y = np.fft.irfft(S, 4 * n)
    gipfel = np.flatnonzero((y[1:-1] > y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > 0.3 * y.std())) + 1
    abstaende = np.diff(gipfel) / (4 * fps)
    if len(abstaende) < 3:
        return nichts
    beteiligt[dabei] = True
    return 60 / abstaende.mean(), guete, 100 * abstaende.std() / abstaende.mean(), beteiligt


def ruhigster_teil(flaeche):
    """Längste Strecke (Anfang, Ende in Sekunden) mit 1 s Abstand zu jeder Bewegung."""
    still = np.convolve(flaeche >= BEWEGUNG_DM2, np.ones(3), "same") == 0
    return max(laeufe(still), key=lambda r: r[1] - r[0], default=(0, 0))


def atemguete(x, fps, form, sichtfeld, erlaubt=True):
    """Wie deutlich atmet in diesem Fenster jemand? 0 = gar nicht, ab MIN_GUETE glaubhaft."""
    flaeche = bewegte_flaeche(x, fps, kachelflaeche(x, fps, form, sichtfeld)[1] * erlaubt, form)
    a, b = ruhigster_teil(flaeche)
    return atmung(x[a * fps:b * fps], fps, form, erlaubt)[1]
