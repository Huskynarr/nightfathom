"""Simulierte Kinect über einem Bett: zum Ausprobieren ohne Kamera und für die Tests.

Spielt ein Drehbuch im Zeitraffer ab: Hinlegen, Atmen mit wechselndem Takt, Traumphasen mit unregelmäßigem Atem,
Atempausen, Lagewechsel, Zuckungen, Aufstehen. Zeiten im Drehbuch sind Minuten ab dem Start der Kamera.
"""

from __future__ import annotations

import numpy as np

from tiefschlaf.kamera import EINHEIT, FORM, FPS, KameraFehler

ZEILE, SPALTE = np.mgrid[0:FORM[0], 0:FORM[1]].astype(float) * 8 + 4
ECKEN = ((SPALTE - 160) / 175) ** 2 + ((ZEILE - 144) / 165) ** 2 > 1
BLOCK = 60 * FPS


class SimKinect:
    def __init__(self, beginn: float, im_bett=((15, 475),), traum=((105, 120), (195, 215), (285, 310), (375, 405)),
                 pausen=(), ausfaelle=(), wechsel_alle=(20, 60), hub=4.0, rate=15.0, saat=1):
        self.beginn, self.im_bett, self.ausfaelle, self.hub = beginn, im_bett, ausfaelle, hub
        self.pausen = [(60 * minute, dauer) for minute, dauer in pausen]
        self._zufall = np.random.default_rng(saat)
        self._t, self._offen, self._block = 0.0, False, (-1, None)
        self._atemzuege(traum, rate)
        self._bewegungen(*wechsel_alle)

    # ------------------------------------------------------------- Kamera
    def jetzt(self):
        return self.beginn + self._t

    def schlafe(self, sekunden):
        self._t += sekunden

    def _gestoert(self):
        return any(60 * von <= self._t < 60 * bis for von, bis in self.ausfaelle)

    def oeffne(self):
        if self._gestoert():
            raise KameraFehler("Kinect lässt sich nicht starten (simuliert)")
        self._offen = True

    def lies(self):
        assert self._offen, "Kamera ist nicht geöffnet"
        self._t += 1 / FPS
        if self._gestoert():
            raise KameraFehler("Verbindung zur Kinect verloren (simuliert)")
        nummer = int(round(self._t * FPS))
        if nummer // BLOCK != self._block[0]:
            self._block = (nummer // BLOCK, self._bilder(nummer // BLOCK * BLOCK))
        return self._block[1][nummer % BLOCK]

    def schliesse(self):
        self._offen = False

    # ------------------------------------------------------------ Drehbuch
    def _atemzuege(self, traum, rate):
        """Atemzüge mit Beginn, Länge und Tiefe; eine Pause ist ein langer Atemzug der Tiefe 0."""
        ende = 60 * max(bis for _, bis in self.im_bett) + 600
        offen = sorted(self.pausen)
        t, zuege = 0.0, []
        while t < ende:
            if offen and t >= offen[0][0]:
                zuege.append((t, offen.pop(0)[1], 0.0))
            else:
                unruhig = any(60 * von <= t < 60 * bis for von, bis in traum)
                takt = rate + 1.5 * np.sin(2 * np.pi * t / 5400)
                streuung = (0.22 if unruhig else 0.05) * self._zufall.standard_normal()
                zuege.append((t, 60 / takt * max(0.45, 1 + streuung), 1 + 0.1 * self._zufall.standard_normal()))
            t += zuege[-1][1]
        self._anfang, self._laenge, self._tiefe = np.array(zuege).T
        self.echte_atemzuege = self._anfang[self._tiefe > 0]

    def _atem(self, t):
        i = np.clip(np.searchsorted(self._anfang, t, side="right") - 1, 0, None)
        phase = 2 * np.pi * (t - self._anfang[i]) / self._laenge[i]
        return self._tiefe[i] * (0.5 * (1 - np.cos(phase)) + 0.12 * np.sin(2 * phase))

    def _bewegungen(self, mindestens, hoechstens):
        """Lagewechsel (Abstände in Minuten), Zuckungen dazwischen, dazu Hinlegen und Aufstehen."""
        z, self.wechsel, self.zuckungen = self._zufall, [], []
        for von, bis in self.im_bett:
            t = 60 * von
            self.wechsel.append((t, 12.0))
            while True:
                t += 60 * z.uniform(mindestens, hoechstens)
                if t > 60 * bis - 300:
                    break
                if not any(p - 90 < t < p + 90 for p, _ in self.pausen):
                    self.wechsel.append((t, z.uniform(5, 12)))
            self.wechsel.append((60 * bis, 10.0))
            self.zuckungen += [t for t in z.uniform(60 * von + 120, 60 * bis - 120, int((bis - von) / 12))
                               if not any(p - 90 < t < p + 90 for p, _ in self.pausen)]
        self._lagen = [self._lage(60 * von <= t < 60 * bis - 5) for t, _ in self.wechsel for von, bis in [self._liegt(t)]]
        self._leer = self._lage(False)

    def _liegt(self, t):
        return next(((von, bis) for von, bis in self.im_bett if 60 * von <= t <= 60 * bis), (0, 0))

    def _lage(self, belegt):
        """(Höhe der Oberfläche über der Matratze in mm, Anteil am Atemhub) je Kachel."""
        z = self._zufall
        falten = sum(z.uniform(3, 10) * np.sin(SPALTE * z.uniform(-.1, .1) + ZEILE * z.uniform(-.1, .1) + z.uniform(0, 6))
                     for _ in range(4))
        if not belegt:
            return 15 + 0.5 * falten, np.zeros(FORM)
        cx, cy, winkel = 160 + z.uniform(-20, 20), 150 + z.uniform(-8, 8), z.uniform(-.25, .25)
        c, s = np.cos(winkel), np.sin(winkel)
        u, v = (SPALTE - cx) * c + (ZEILE - cy) * s, -(SPALTE - cx) * s + (ZEILE - cy) * c
        buckel = lambda v0, a, b: np.exp(-((u / a) ** 2 + ((v - v0) / b) ** 2) ** 2)
        hoehe = np.maximum(np.maximum(210 * buckel(-20, 34, 46), 130 * buckel(55, 28, 62)), 190 * buckel(-88, 16, 19))
        atmet = np.exp(-((u / 32) ** 2 + ((v + 25) / 34) ** 2)) + 0.6 * np.exp(-((u / 30) ** 2 + ((v - 12) / 28) ** 2))
        return 0.8 * hoehe + 20 + falten, np.minimum(atmet, 1)

    # -------------------------------------------------------------- Bilder
    def _bilder(self, erstes):
        z, t = self._zufall, (erstes + np.arange(BLOCK)) / FPS
        hoehe, anteil = np.empty((BLOCK, *FORM)), np.empty((BLOCK, *FORM))
        beginne = np.array([w[0] for w in self.wechsel])
        for lage in np.unique(nr := np.searchsorted(beginne, t, side="right") - 1):
            hoehe[nr == lage], anteil[nr == lage] = self._lagen[lage] if lage >= 0 else self._leer
        for i, (ab, dauer) in enumerate(self.wechsel):   # während des Wechsels zwischen alter und neuer Lage überblenden
            for j in np.flatnonzero((t >= ab) & (t < ab + dauer)):
                alt, neu, f = self._lagen[i - 1] if i else self._leer, self._lagen[i], (t[j] - ab) / dauer
                wackeln = 30 * np.sin(7 * t[j]) * (np.maximum(alt[0], neu[0]) > 60)
                hoehe[j] = (1 - f) * alt[0] + f * neu[0] + wackeln
                anteil[j] = (1 - f) * alt[1] + f * neu[1]
        for ab in self.zuckungen:
            for j in np.flatnonzero((t >= ab) & (t < ab + 2)):
                hoehe[j] += 60 * np.sin(np.pi * (t[j] - ab) / 2) * np.exp(-((SPALTE - 190) / 20) ** 2 - ((ZEILE - 215) / 20) ** 2)
        abstand = 2000 + 1.1 * (ZEILE - 144) - hoehe - self.hub * anteil * self._atem(t)[:, None, None]
        abstand += 4 * np.exp(-t / 1500)[:, None, None]  # die Kamera wird warm
        abstand += 0.25 * z.standard_normal(abstand.shape)
        werte = np.rint(abstand / EINHEIT).astype(np.uint16)
        werte[:, ECKEN] = 0
        return werte
