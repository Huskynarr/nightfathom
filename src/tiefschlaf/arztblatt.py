"""arztblatt.html: druckfertige Zusammenfassung mehrerer Nächte für ein Arztgespräch (im Browser als PDF drucken)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from tiefschlaf.auswertung import ausgewertete_naechte
from tiefschlaf.einstellungen import Einstellungen, zielordner
from tiefschlaf.seiten import FARBEN, NBSP, abend, im_bett, komma, rechteck, stunden, tag, zeit

STIL = FARBEN + """
@page{size:A4;margin:16mm}
*{box-sizing:border-box}
body{margin:0 auto;max-width:180mm;padding:8mm 0;background:#fff;color:var(--tinte);font:10.5pt/1.4 "Segoe UI",system-ui,sans-serif}
@media print{body{padding:0}}
h1{font-size:20pt;margin:0}h2{font-size:13pt;margin:7mm 0 2mm;break-after:avoid}p{margin:0 0 2mm}
.unter{color:var(--grau);margin-bottom:5mm}
table{border-collapse:collapse;width:100%}
th,td{border:.3mm solid #cfd3d8;padding:1.6mm 2.4mm;text-align:left;vertical-align:top}
th{background:#f3f4f6;font-weight:600}
.formular td:first-child{width:62mm}.formular td{height:9mm}
figure{margin:0 0 3mm;break-inside:avoid}figcaption{font-weight:600;margin-bottom:1mm}
svg{display:block;width:100%;height:auto}
svg text{font-size:11px;fill:var(--grau)}
.band{fill:#eceef1}.b{fill:#b9bec6}.t{fill:var(--traum)}.m{fill:#b7a9f2}.linie{fill:none;stroke:var(--tinte);stroke-width:1.6}.p{stroke:#c0392b;stroke-width:1.6}
svg .pt{fill:#c0392b}
ul{margin:0;padding-left:5mm}li{margin-bottom:1mm}a{color:inherit}.klein{font-size:9pt;color:var(--grau)}
"""
RUHE = '<a href="https://www.lung.org/blog/respiratory-rate-vital-signs">12 bis 20</a>'
SCHLAF = '<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC8443549/">11,8 bis 19,2</a>'
BEWEGUNG = '<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC11381566/">11</a>'
BEINE = '<a href="https://www.ncbi.nlm.nih.gov/books/NBK560727/">mehr als 15 pro Stunde</a>'


def _verlauf(e) -> str:
    """Traumphasen, Atemfrequenz (Median je 5 min), Pausen und Bewegung auf einer Zeitachse, vom Hinlegen bis zum Aufstehen."""
    (von, bis), beginn = im_bett(e), zeit(e["beginn"])
    links, breite = 66, 628
    x = lambda wann: links + breite * min(max((wann - von) / (bis - von), 0), 1)
    y = lambda rate: 96 - (min(max(rate, 10), 26) - 10) * 4.2
    fuenf = lambda i: beginn + timedelta(seconds=10 * i * e["abschnitt_s"])        # Beginn des i-ten 5-Minuten-Werts
    teile = [f'<text x="{links - 6}" y="{hoehe:.0f}" text-anchor="end">{name}</text>'
             for name, hoehe in (("Traum", 15), ("20", y(20) + 4), ("12", y(12) + 4), ("Bewegung", 138))]
    teile.append(rechteck(links, y(20), breite, y(12) - y(20), "band"))
    rem = (e["uhr"] or {}).get("rem") or []
    for klasse, hoehe, phasen in (("m", 6, e["traumphasen"]), ("t", 13, rem)):
        teile += [rechteck(x(zeit(p["von"])), hoehe, x(zeit(p["bis"])) - x(zeit(p["von"])), 5, klasse) for p in phasen]
    punkte = []
    for i, rate in enumerate([*e["atem_5min"], None]):
        if rate is not None:
            punkte.append(f"{x(fuenf(i + 0.5)):.1f},{y(rate):.1f}")
        elif punkte:
            teile.append(f'<polyline class="linie" points="{" ".join(punkte)}"/>')
            punkte = []
    for i, sekunden in enumerate(e["bewegung_5min"]):
        hoehe = min(sekunden, 120) * 0.22
        if sekunden and x(fuenf(i + 1)) - x(fuenf(i)) > 1.5:
            teile.append(rechteck(x(fuenf(i)) + 0.5, 138 - hoehe, x(fuenf(i + 1)) - x(fuenf(i)) - 1, hoehe, "b"))
    for p in e["pausen"]:
        mitte = x(zeit(p["zeit"]))
        versatz, anker = (-4, "end") if mitte > links + breite - 40 else (4, "start")
        teile.append(f'<line class="p" x1="{mitte:.1f}" x2="{mitte:.1f}" y1="24" y2="100"/>'
                     f'<text class="pt" x="{mitte + versatz:.1f}" y="32" text-anchor="{anker}">{p["sekunden"]:.0f} s</text>')
    stunde = von.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while stunde < bis:
        teile.append(f'<text x="{min(x(stunde), 684):.1f}" y="153" text-anchor="middle">{stunde:%H:%M}</text>')
        stunde += timedelta(hours=1)
    return f'<svg viewBox="0 0 700 156" role="img" aria-label="Verlauf der Nacht vom {tag(abend(e))}">{"".join(teile)}</svg>'


def seite(naechte: list[dict]) -> str:
    """naechte: Ergebnisse, älteste zuerst."""
    zelle = lambda hole: "".join(f"<td>{hole(e)}</td>" for e in naechte)
    laengen = lambda e: ", ".join(f"{p['sekunden']:.0f}{NBSP}s" for p in e["pausen"])
    pausen = lambda e: f"{len(e['pausen'])}" + (f"<br>({laengen(e)})" if e["pausen"] else "")
    uhrzeiten = lambda e: f"{im_bett(e)[0]:%H:%M} bis {im_bett(e)[1]:%H:%M}".replace(" ", NBSP)
    mit_uhr = any(e["uhr"] for e in naechte)
    zeilen = [
        ("Zeit im Bett", lambda e: f"{uhrzeiten(e)}<br>{stunden(e['im_bett_min'])}{NBSP}min", ""),
        ("Atemzüge pro Minute: Median (mittlere 80 % der Werte)",
         lambda e: f"{komma(e['atem']['median'])}<br>({komma(e['atem']['p10'])} bis {komma(e['atem']['p90'])})".replace(" ", NBSP),
         f"In Ruhe {RUHE}, im Schlaf {SCHLAF} (90 % der Werte Gesunder)"),
        ("Keine Atembewegung sichtbar, ab 10 s", pausen, "Kein AHI, siehe Grenzen"),
        ("Größere Bewegungen pro Stunde", lambda e: komma(e["bewegungen_pro_stunde"], 0), f"Gesunde {BEWEGUNG} (andere Methode)"),
        ("Kurze Zuckungen in Reihen", lambda e: str(e["zuckungen_in_reihen"]),
         f"Mindestens 4 im Abstand von 5 bis 90 s. Auffällig: {BEINE} plus Beschwerden"),
    ]
    if mit_uhr:
        phasen = (("tief", "tief"), ("REM", "rem"), ("leicht", "leicht"), ("wach", "wach"))
        zeilen.append(("Schlafphasen laut Uhr", lambda e: "<br>".join(f"{name} {stunden(e['uhr']['minuten'][art])}" for name, art in phasen)
                       if e["uhr"] else "–", "Schätzung der Uhr, in Stunden und Minuten"))
    erste, letzte = abend(naechte[0]), abend(naechte[-1])
    zeitraum = f"{erste:%d.%m.%Y}" if erste == letzte else f"{erste:%d.%m.%Y} bis {letzte:%d.%m.%Y}"
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Schlafmessung zu Hause</title><style>{STIL}</style></head><body>
<h1>Schlafmessung zu Hause</h1>
<p class="unter">{len(naechte)} {"Nacht" if len(naechte) == 1 else "Nächte"}, {zeitraum}. Zusammenfassung für das Arztgespräch</p>
<table class="formular">{"".join(f"<tr><td>{f}</td><td></td></tr>" for f in
    ("Name, Geburtsdatum", "Beschwerden, Anlass", "Medikamente, Vorerkrankungen", "Haustier oder Partner im Bett"))}</table>
<h2>Messwerte</h2>
<table><tr><th>Abend</th>{zelle(lambda e: tag(abend(e))).replace("td>", "th>")}<th>Zum Vergleich</th></tr>
{"".join(f"<tr><td>{name}</td>{zelle(hole)}<td>{vergleich}</td></tr>" for name, hole, vergleich in zeilen)}</table>
<h2>Verlauf</h2>
<p class="klein">Linie: Atemzüge pro Minute, grau hinterlegt 12 bis 20. Rot: Stellen ohne sichtbare Atembewegung. Violett: Traumschlaf,
hell aus dem unregelmäßigen Atem geschätzt{", dunkel laut Uhr" if mit_uhr else ""}. Balken: Bewegung je 5 Minuten.</p>
{"".join(f"<figure><figcaption>{tag(abend(e))}</figcaption>{_verlauf(e)}</figure>" for e in naechte)}
<h2>Messmethode und Grenzen</h2>
<p>Eine Tiefenkamera (Azure Kinect) misst fünfmal pro Sekunde den Abstand zur Bettdecke. Regelmäßiges Heben zählt als Atemzug,
ein Sprung über 15 mm als Bewegung. Die Auswertung (Tiefschlaf {naechte[-1]["version"]}) ist freie Software und kein Medizinprodukt.</p>
<ul><li><b>Nicht gemessen:</b> Luftstrom, Sauerstoffsättigung, Hirnströme, Schnarchen.</li>
<li><b>Schlafapnoe:</b> Die Messung kann sie weder feststellen noch ausschließen. Bei obstruktiven Pausen bewegt sich der Brustkorb
weiter (<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC10071374">Javaheri 2023</a>), solche Pausen kann die Kamera übersehen.</li>
<li><b>Atemsignal:</b> erkennbar in {min(e["signal_prozent"] for e in naechte)} % oder mehr der Zeit im Bett.</li></ul>
</body></html>"""


def schreibe(e: Einstellungen, anzahl=3, melde=print) -> Path | None:
    naechte = [r for _, r in ausgewertete_naechte(e)[-anzahl:]]
    if not naechte:
        return None
    datei = zielordner(e, melde) / "arztblatt.html"
    datei.write_text(seite(naechte), encoding="utf-8")
    return datei
