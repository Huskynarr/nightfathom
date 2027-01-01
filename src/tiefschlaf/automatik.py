"""Die automatische Nacht: warten, bis jemand im Bett liegt, aufnehmen, nach dem Aufstehen aufhören."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from tiefschlaf.atmung import FENSTER, MIN_GUETE, SICHER_GUETE, atemguete
from tiefschlaf.einstellungen import Einstellungen, zielordner
from tiefschlaf.kamera import FORM, FPS, SICHTFELD, KameraFehler, Kinect
from tiefschlaf.speicher import Schreiber

PRUEFE_S = 30            # so oft wird nachgesehen, ob jemand atmet
VORLAUF_S = 15 * 60      # so viel von der Zeit davor wird bei Beginn mitgespeichert (Hinlegen, erste Unruhe)
STOPP = Path.home() / ".tiefschlaf-stopp"                 # taucht diese Datei auf, endet die laufende Nacht


def naechster(zeit: float, uhrzeit) -> float:
    """Zeitstempel, an dem es nach zeit das nächste Mal uhrzeit ist."""
    jetzt = datetime.fromtimestamp(zeit)
    ziel = datetime.combine(jetzt.date(), uhrzeit)
    return (ziel if ziel > jetzt else ziel + timedelta(days=1)).timestamp()


def erlaubte_kacheln(bereich) -> np.ndarray:
    s0, z0, s1, z1 = bereich
    maske = np.zeros(FORM, bool)
    maske[z0:z1, s0:s1] = True
    return maske.ravel()


class Nachtwache:
    """Entscheidet aus dem laufenden Raster, ob jemand im Bett liegt. Kennt weder Kamera noch Dateien.

    Zustände: "warten" (nur der Vorlauf liegt im Speicher) und "aufnehmen".
    """

    def __init__(self, e: Einstellungen, start: float):
        self.zustand = "warten"
        self.vorlauf = deque(maxlen=VORLAUF_S * FPS)
        self.ende_spaetestens = naechster(start, e.spaetestes_ende)
        spanne = (e.spaetestes_ende.hour - e.fruehestes_ende.hour) * 60 + e.spaetestes_ende.minute - e.fruehestes_ende.minute
        self.ende_fruehestens = self.ende_spaetestens - (spanne % (24 * 60)) * 60
        self._leer_s = e.leer_minuten * 60
        self._erlaubt = erlaubte_kacheln(e.bereich)
        self._fenster = deque(maxlen=FENSTER * FPS)
        self._gueten = deque(maxlen=5)
        self._zuletzt_da = self._naechste_pruefung = start

    def bild(self, zeit: float, raster: np.ndarray) -> str | None:
        """Nimmt ein Raster an. Meldet "beginnen", "pause" (Bett leer, Nacht noch nicht vorbei), "fertig" oder nichts."""
        if zeit >= self.ende_spaetestens:
            return "fertig"
        self._fenster.append(raster)
        if self.zustand == "warten":
            self.vorlauf.append((zeit, raster))
        if zeit < self._naechste_pruefung or len(self._fenster) < self._fenster.maxlen:
            return None
        self._naechste_pruefung = zeit + PRUEFE_S

        x = np.stack(self._fenster).reshape(len(self._fenster), -1)
        self._gueten.append(atemguete(x, FPS, FORM, SICHTFELD, self._erlaubt))
        treffer = sum(guete >= MIN_GUETE for guete in self._gueten)
        if self.zustand == "warten":
            if treffer >= 3:                             # einzelne Treffer können Zufall sein
                self.zustand, self._zuletzt_da = "aufnehmen", zeit
                return "beginnen"
        elif self._gueten[-1] >= SICHER_GUETE or treffer >= 2:
            self._zuletzt_da = zeit
        elif zeit - self._zuletzt_da >= self._leer_s:
            if zeit >= self.ende_fruehestens:
                return "fertig"
            self.zustand = "warten"
            self.vorlauf.clear()
            self._gueten.clear()
            return "pause"
        return None


def soll_enden() -> bool:
    """Wurde in einem anderen Fenster "tiefschlaf stopp" aufgerufen, oder hier Q gedrückt (nur unter Windows)?"""
    if STOPP.exists():
        STOPP.unlink()
        return True
    try:
        import msvcrt
    except ImportError:
        return False
    treffer = False
    while msvcrt.kbhit():
        treffer |= msvcrt.getwch().lower() == "q"
    return treffer


def nimm_auf(e: Einstellungen, kamera=None, melde=print, sofort=False, minuten=None):
    """Eine Nacht aufnehmen. Liefert den Aufnahmeordner, oder None, wenn niemand im Bett war.

    sofort: nicht auf Atmung warten, sondern gleich aufnehmen (bis Q, stopp, minuten oder spaetestes_ende).
    """
    kamera = kamera or Kinect()
    start = kamera.jetzt()
    wache = Nachtwache(e, start)
    schluss = min(wache.ende_spaetestens, start + minuten * 60) if minuten else wache.ende_spaetestens
    schreiber, offen, letzter_fehler = None, False, None
    if STOPP.exists():                                   # von gestern übrig
        STOPP.unlink()
    try:
        while kamera.jetzt() < schluss:
            if soll_enden():
                melde("Von Hand beendet")
                break
            try:
                if not offen:
                    kamera.oeffne()
                    offen, letzter_fehler = True, None
                    melde("Kinect verbunden" + (", ich warte auf Atmung im Bett" if wache.zustand == "warten" and not sofort else ""))
                raster = kamera.lies()
            except KameraFehler as fehler:               # nicht angesteckt, USB-Aussetzer: weiter versuchen
                if str(fehler) != letzter_fehler:
                    melde(str(fehler))
                    letzter_fehler = str(fehler)
                kamera.schliesse()
                offen = False
                kamera.schlafe(5 if schreiber else 60)
                continue
            if raster is None:
                continue
            zeit = kamera.jetzt()
            if sofort:
                schreiber = schreiber or Schreiber(zielordner(e, melde), e.ersatz, zeit, melde)
                schreiber.dazu(zeit, raster)
                continue
            ereignis = wache.bild(zeit, raster)
            if ereignis == "beginnen":
                beginn = wache.vorlauf[0][0]
                schreiber = schreiber or Schreiber(zielordner(e, melde), e.ersatz, beginn, melde)
                for paar in wache.vorlauf:
                    schreiber.dazu(*paar)
                wache.vorlauf.clear()
                melde(f"Jemand liegt im Bett, Aufnahme ab {datetime.fromtimestamp(beginn):%H:%M} Uhr: {schreiber.ordner}")
            elif wache.zustand == "aufnehmen" and schreiber:
                schreiber.dazu(zeit, raster)
            if ereignis == "pause":
                schreiber.sichern()
                melde(f"Das Bett ist seit {e.leer_minuten} Minuten leer, ich warte weiter")
            elif ereignis == "fertig":
                break
    except KeyboardInterrupt:
        melde("Von Hand beendet")
    finally:
        kamera.schliesse()
        ordner = schreiber.abschliessen(kamera.schlafe) if schreiber else None
    melde(f"Aufnahme beendet: {ordner}" if ordner else "Niemand hat im Bett gelegen, es gibt keine Aufnahme")
    return ordner
