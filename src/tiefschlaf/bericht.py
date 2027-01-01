"""Nachtbericht als Bild."""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from tiefschlaf.speicher import laeufe

TINTE, GRAU, GITTER, ACHSE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLAU, ORANGE, VIOLETT = "#257de0", "#f47230", "#6a4ce2"
STREIFEN = {"r": ("ruhig", "#84b9f3"), "u": ("unruhig", ORANGE), "-": ("leer oder keine Daten", "#e7e7e7")}


def dauer(minuten: float) -> str:
    minuten = int(round(minuten))
    return f"{minuten // 60} h {minuten % 60:02d} min" if minuten >= 60 else f"{minuten} min"


def komma(wert, stellen=1) -> str:
    return "-" if wert is None else f"{wert:.{stellen}f}".replace(".", ",")


def zeichne(datei, ergebnis, t0, status, bewegt_s, rate, schwankung, glatt, abstand, treffer, bereich, uhr_phasen=None):
    import matplotlib
    import matplotlib.dates as mdates
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch, Rectangle
    from matplotlib.ticker import MaxNLocator

    stil = {"font.family": "DejaVu Sans", "font.size": 10, "text.color": TINTE, "axes.labelcolor": GRAU,
            "xtick.color": GRAU, "ytick.color": GRAU, "axes.edgecolor": ACHSE}
    with matplotlib.rc_context(stil):
        n, schritt = len(status), ergebnis["abschnitt_s"]
        beginn = datetime.fromisoformat(ergebnis["beginn"]).replace(tzinfo=None)
        zeit = [beginn + timedelta(seconds=i * schritt) for i in range(n + 1)]
        als_x = lambda text: mdates.date2num(datetime.fromisoformat(text).replace(tzinfo=None))
        fig = Figure(figsize=(13, 9.4), dpi=130, facecolor="white")
        gitter = fig.add_gridspec(5, 2, width_ratios=[3.6, 1], height_ratios=[0.75, 0.28, 1, 1.25, 1.15],
                                  left=0.06, right=0.97, top=0.9, bottom=0.06, hspace=0.52, wspace=0.1)
        fig.text(0.06, 0.945, f"Nacht vom {zeit[0]:%d.%m.%Y}, {zeit[0]:%H:%M} bis {zeit[-1]:%H:%M} Uhr",
                 fontsize=17, weight="bold")
        pausen = ergebnis["pausen"]
        kennzahlen = [
            ("Im Bett", dauer(ergebnis["im_bett_min"])),
            ("Davon ruhig", f"{ergebnis['ruhig_prozent']} %"),
            ("Größere Bewegungen", str(ergebnis["bewegungen"])),
            ("Atemzüge pro Minute", komma(ergebnis["atem"]["median"])),
            ("Atempausen ab 10 s", f"{len(pausen)}" + (f" (bis {max(p['sekunden'] for p in pausen):.0f} s)" if pausen else "")),
        ]
        kopf = fig.add_subplot(gitter[0, :])
        kopf.set_axis_off()
        for links, (name, wert) in zip((0, 0.18, 0.36, 0.57, 0.79), kennzahlen):
            kopf.text(links, 0.85, name, color=GRAU, fontsize=10.5, transform=kopf.transAxes)
            kopf.text(links, 0.3, wert, fontsize=16, weight="bold", transform=kopf.transAxes)

        x = mdates.date2num(zeit)
        mitte, breite = (x[:-1] + x[1:]) / 2, np.diff(x)
        streifen = fig.add_subplot(gitter[1, 0])
        for art, (_, farbe) in STREIFEN.items():
            for a, b in laeufe(status == art):
                streifen.axvspan(x[a], x[b], color=farbe, lw=1 if art == "u" else 0, zorder=3 if art == "u" else 1)
        streifen.set_yticks([])
        streifen.legend(handles=[Patch(color=f, label=w) for w, f in STREIFEN.values()], ncols=3, frameon=False,
                        loc="lower left", bbox_to_anchor=(-0.008, 1.0), handlelength=1, handleheight=1, fontsize=9.5)

        achsen = [streifen]
        for zeile, titel in ((2, "Bewegung (Sekunden je 30 s)"),
                             (3, "Atemzüge pro Minute" + (", Dreiecke: Atempausen ab 10 s" if pausen else "")),
                             (4, "Schwankung der Atemabstände in %")):
            ax = fig.add_subplot(gitter[zeile, 0], sharex=streifen)
            ax.set_title(titel, loc="left", fontsize=11, color=TINTE)
            ax.grid(axis="y", color=GITTER, lw=0.8)
            ax.set_axisbelow(True)
            achsen.append(ax)
        achsen[1].bar(mitte, bewegt_s, width=breite, color=ORANGE, edgecolor=ORANGE, lw=0.6)
        achsen[1].set_ylim(0, 30)
        kurz = lambda y: np.array([np.nanmedian(y[max(0, i - 5):i + 6]) if np.isfinite(y[i]) else np.nan for i in range(n)])
        achsen[2].plot(mitte, rate, ".", ms=2.5, color="#b6d5f8")
        achsen[2].plot(mitte, kurz(rate), color=BLAU, lw=2, solid_capstyle="round")
        if np.isfinite(rate).any():
            unten, oben = np.nanpercentile(rate, [1, 99])
            achsen[2].set_ylim(max(0, unten - 3), oben + 3)
            achsen[2].plot([als_x(p["zeit"]) for p in pausen], [oben + 2] * len(pausen), "v", ms=8, color=TINTE)
        achsen[2].yaxis.set_major_locator(MaxNLocator(5, integer=True))
        for phase in ergebnis["traumphasen"]:
            achsen[3].axvspan(als_x(phase["von"]), als_x(phase["bis"]), color=VIOLETT, alpha=0.18, lw=0)
        handles = [Patch(color=VIOLETT, alpha=0.18, label="vermuteter Traumschlaf")]
        if uhr_phasen:
            for phase in uhr_phasen:
                if phase["art"] == "rem":
                    a, b = (mdates.date2num(beginn + timedelta(seconds=phase[q] - t0)) for q in ("von", "bis"))
                    achsen[3].plot([a, b], [48, 48], color=VIOLETT, lw=5, solid_capstyle="butt")
            handles.append(Patch(color=VIOLETT, label="Traumschlaf laut Uhr"))
        achsen[3].legend(handles=handles, ncols=2, frameon=False, loc="lower right", bbox_to_anchor=(1.005, 0.98),
                         handlelength=1, handleheight=1, fontsize=9.5)
        achsen[3].plot(mitte, schwankung, ".", ms=2.5, color="#b6d5f8")
        achsen[3].plot(mitte, glatt, color=BLAU, lw=2, solid_capstyle="round")
        achsen[3].set_ylim(0, 50)
        for ax in achsen:
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(length=0)
            ax.set_xlim(x[0], x[-1])
            ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=2, maxticks=12))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            ax.tick_params(labelbottom=ax is achsen[-1])
        streifen.spines["bottom"].set_visible(False)

        karte = fig.add_subplot(gitter[2:4, 1])
        karte.imshow(np.ma.masked_equal(abstand, 0), cmap=LinearSegmentedColormap.from_list("g", ["#d6d6d6", "#ffffff"]))
        blau = LinearSegmentedColormap.from_list("b", ["#cce3fd", BLAU, "#0e3d7e"])
        flaeche = karte.imshow(np.ma.masked_less(treffer * 100, 10), cmap=blau, vmin=0, vmax=100)
        karte.set_title("Wo die Atmung zu sehen war", loc="left", fontsize=11, color=TINTE)
        s0, z0, s1, z1 = bereich
        karte.add_patch(Rectangle((s0 - 0.5, z0 - 0.5), s1 - s0, z1 - z0, fill=False, ec=TINTE, lw=1.2, clip_on=False))
        karte.set_xlabel("Spalte (Rahmen = ausgewerteter Bereich)")
        karte.set_ylabel("Zeile")
        karte.spines[:].set_color(GITTER)
        karte.tick_params(length=0)
        leiste = fig.colorbar(flaeche, ax=karte, orientation="horizontal", fraction=0.04, pad=0.13)
        leiste.set_label("% der Abschnitte mit Atemsignal")
        leiste.outline.set_visible(False)
        leiste.ax.tick_params(length=0)
        fig.savefig(datei)
