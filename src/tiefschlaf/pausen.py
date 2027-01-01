"""Atempausen: Stellen, an denen sich die Decke mitten im ruhigen Schlaf nicht mehr hebt.

Für jede Stelle werden die atmenden Kacheln aus den rund 30 Sekunden davor festgehalten und dann unverändert
weiterverfolgt. So täuscht ein Lagewechsel keine Pause vor, und eine Pause verändert nicht ihre eigene Messlatte.
Gemessen wird nur die Bewegung der Decke, nicht der Luftstrom. Flachere Atemzüge werden bewusst nicht gezählt:
Ihre Zahl hängt zu stark davon ab, wo man die Grenze zieht.
"""

from __future__ import annotations

import numpy as np

from tiefschlaf.atmung import MIN_GUETE, atmung
from tiefschlaf.kamera import EINHEIT
from tiefschlaf.speicher import laeufe

PAUSE_S = 10             # ab dieser Länge zählt eine Pause
SCHRITT, DAVOR, DANACH = 10, 28, 32                      # Sekunden
STILL = 0.2              # höchstens dieser Anteil des üblichen Hubs gilt als still
RUHIG_DM2 = 1.5          # strenger als bei der Nachtstatistik: schon kleine Zuckungen stören hier


def _glatt(y):
    return np.convolve(np.pad(y, 2, "edge"), np.ones(5) / 5, "valid")


def _spanne(y, breite):
    """Größter minus kleinster Wert in jedem Fenster dieser Breite."""
    fenster = np.lib.stride_tricks.sliding_window_view(y, breite)
    return fenster.max(axis=-1) - fenster.min(axis=-1)


def _atemzuege(y, hoehe):
    """Gipfel, vor und nach denen das Signal um mindestens hoehe fällt."""
    gipfel, steigt, tief, hoch, wo = [], False, y[0], y[0], 0
    for i, wert in enumerate(y):
        if steigt:
            if wert > hoch:
                hoch, wo = wert, i
            elif wert < hoch - hoehe:
                gipfel.append(wo)
                steigt, tief = False, wert
        elif wert < tief:
            tief = wert
        elif wert > tief + hoehe:
            steigt, hoch, wo = True, wert, i
    return np.array(gipfel, int)


def _verfolge(D, fps, form, erlaubt, a, t, b):
    """Atemkurve (mm, Decke hebt sich = positiv) ab der Zeit vor t, mit festen Kacheln. None ohne klare Atmung."""
    r0 = max(a, t - DAVOR)
    _, guete, _, kacheln = atmung(D[r0 * fps:t * fps], fps, form, erlaubt)
    if guete < MIN_GUETE:
        return None
    X = D[r0 * fps:min(b, t + DANACH) * fps][:, kacheln].astype(np.float32) * EINHEIT
    X = X[:, (X > 0).all(axis=0)]
    if X.shape[1] < 4:
        return None
    n0 = (t - r0) * fps
    X -= np.median(X[:n0], axis=0)
    hub = np.percentile(X[:n0], 90, axis=0) - np.percentile(X[:n0], 10, axis=0)
    X = X[:, np.argsort(hub)[-16:]]                      # nur die deutlichsten Kacheln
    gewicht = np.linalg.svd(X[:n0] - X[:n0].mean(axis=0), full_matrices=False)[2][0]
    gewicht *= np.sign(gewicht.sum())
    return r0, n0, _glatt(-(X @ gewicht) / np.abs(gewicht).sum())


def _stille(y, n0, fps, am_rand):
    """Stille Stellen in einer Atemkurve: (Anfang in s, Dauer in s)."""
    hub = np.median(_spanne(y[:n0], 5 * fps))
    if hub < 0.5:
        return
    for i, letzte in laeufe(_spanne(y, 3 * fps) < 0.25 * hub):
        ende = letzte + 3 * fps
        vorher, nachher = y[max(0, i - 16 * fps):i], y[ende:ende + 16 * fps]
        if len(vorher) < 10 * fps:
            continue
        hub_vorher = np.median(_spanne(vorher, 5 * fps))
        innen = np.median(_spanne(y[i:ende], 3 * fps))
        if innen > STILL * hub_vorher or len(_atemzuege(vorher, 0.4 * hub_vorher)) < 3:
            continue                                     # kein Atem davor: nur das Ausklingen einer Bewegung
        if len(nachher) >= 8 * fps:
            if innen > 1.5 * STILL * np.median(_spanne(nachher, 5 * fps)):
                continue                                 # danach genauso klein: flacher Atem, keine Pause
        elif not (am_rand and ende >= len(y) - 2 * fps):
            continue                                     # Ende nicht zu sehen, das nächste Fenster entscheidet
        yield i / fps, (ende - i) / fps


def finde_pausen(D, fps, form, erlaubt, flaeche, mindestens=PAUSE_S):
    """Pausen als [(Beginn in Sekunden, Dauer in Sekunden), ...]. flaeche: bewegte Fläche je Sekunde in dm²."""
    funde = []
    still = np.convolve(flaeche >= RUHIG_DM2, np.ones(3), "same") == 0
    for a, b in laeufe(still):
        for t in sorted({*range(a + 20, b, SCHRITT), b} if b - a >= 24 else ()):
            kurve = _verfolge(D, fps, form, erlaubt, a, t, b)
            if kurve:
                r0, n0, y = kurve
                funde += [(r0 + anfang, dauer)
                          for anfang, dauer in _stille(y, n0, fps, am_rand=r0 + len(y) // fps >= b)]
    pausen = []                                          # dieselbe Stelle taucht in mehreren Fenstern auf
    for anfang, dauer in sorted(funde):
        if pausen and anfang < pausen[-1][0] + pausen[-1][1]:
            if dauer > pausen[-1][1]:
                pausen[-1] = (anfang, dauer)
        else:
            pausen.append((anfang, dauer))
    return [(float(anfang), float(dauer)) for anfang, dauer in pausen if dauer >= mindestens]
