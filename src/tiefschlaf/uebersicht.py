"""uebersicht.html: alle Nächte untereinander, mit gemeinsamer Zeitachse."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path
from statistics import mean

from tiefschlaf.auswertung import ausgewertete_naechte
from tiefschlaf.einstellungen import Einstellungen, zielordner
from tiefschlaf.seiten import DUNKEL, FARBEN, NBSP, abend, im_bett, komma, rechteck, stunden, tag, zeit
from tiefschlaf.speicher import laeufe

STIL = FARBEN + DUNKEL + """
*{box-sizing:border-box}
body{margin:0;background:var(--grund);color:var(--tinte);font:16px/1.45 system-ui,"Segoe UI",sans-serif}
main{max-width:1240px;margin:0 auto;padding:40px 24px 64px}
h1{font-size:30px;margin:0}
.unter{color:var(--grau);margin:4px 0 32px}
.kacheln{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:40px}
.kachel{background:var(--flaeche);border-radius:10px;padding:16px 18px}
.kachel b{display:block;font-size:28px;line-height:1.2;margin:2px 0}
.kachel span{color:var(--grau);font-size:14px}
.legende{display:flex;flex-wrap:wrap;gap:6px 20px;color:var(--grau);font-size:14px;margin-bottom:8px}
.legende i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.rahmen{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:980px}
th{font-weight:500;color:var(--grau);font-size:14px;text-align:right;padding:6px 10px;white-space:nowrap;vertical-align:bottom}
td{text-align:right;padding:9px 10px;border-top:1px solid var(--linie);white-space:nowrap;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;padding-left:0}
.streifen{width:52%;padding:9px 6px}
svg{display:block;width:100%;height:34px;overflow:visible}
.achse{position:relative;height:18px}
.achse span{position:absolute;transform:translateX(-50%);font-size:13px}
a{color:inherit;text-decoration-color:var(--grau);text-underline-offset:3px}
.r{fill:var(--ruhig)}.u{fill:var(--unruhig)}.t{fill:var(--traum)}.p{fill:var(--tinte)}.g{stroke:var(--linie)}
.atem{display:inline-grid;grid-template-columns:90px 40px;align-items:center;gap:8px}
.atem svg{height:14px}.band{fill:var(--ruhig)}.punkt{fill:var(--atem)}
footer{color:var(--grau);font-size:14px;margin-top:32px;max-width:72ch}
"""


def _mittag(e):
    return datetime.combine(abend(e), time(12))


def _achse(naechte) -> tuple[int, int]:
    """Gemeinsamer Zeitraum aller Nächte in vollen Stunden nach 12 Uhr mittags des jeweiligen Abends."""
    stunde = timedelta(hours=1)
    return (min((im_bett(e)[0] - _mittag(e)) // stunde for e in naechte),
            max(-((_mittag(e) - im_bett(e)[1]) // stunde) for e in naechte))


def _streifen(e, von, bis) -> str:
    """Blau: im Bett. Darauf orange: unruhig. Darunter: vermuteter Traumschlaf. Darüber: Atempausen."""
    x = lambda wann: 1000 * ((wann - _mittag(e)).total_seconds() / 3600 - von) / (bis - von)
    beginn, schritt = zeit(e["beginn"]), timedelta(seconds=e["abschnitt_s"])
    teile = [f'<line class="g" x1="{x(_mittag(e) + timedelta(hours=h)):.1f}" x2="{x(_mittag(e) + timedelta(hours=h)):.1f}" '
             'y1="0" y2="34" vector-effect="non-scaling-stroke"/>' for h in range(von, bis + 1)]
    for klasse, abschnitte, breite, titel in (
            ("r", laeufe([s != "-" for s in e["status"]]), 0, "im Bett"),
            ("u", laeufe([s == "u" for s in e["status"]]), 2, "unruhig")):
        for a, b in abschnitte:
            a, b = beginn + a * schritt, beginn + b * schritt
            teile.append(rechteck(x(a), 8, max(x(b) - x(a), breite), 18, klasse, f"{a:%H:%M} bis {b:%H:%M} Uhr: {titel}"))
    for p in e["traumphasen"]:
        a, b = zeit(p["von"]), zeit(p["bis"])
        teile.append(rechteck(x(a), 28, x(b) - x(a), 6, "t", f"{a:%H:%M} bis {b:%H:%M} Uhr: vermuteter Traumschlaf"))
    for p in e["pausen"]:
        teile.append(rechteck(x(zeit(p["zeit"])) - 1.5, 0, 3, 7, "p",
                              f"{zeit(p['zeit']):%H:%M} Uhr: Atempause, {p['sekunden']:.0f} s"))
    return ('<svg viewBox="0 0 1000 34" preserveAspectRatio="none" shape-rendering="crispEdges" role="img" '
            f'aria-label="Verlauf der Nacht">{"".join(teile)}</svg>')


def _atem(a):
    if a["median"] is None:
        return "–"
    x = lambda wert: max(0, min(90, (wert - 8) * 90 / 20))                 # Skala von 8 bis 28 pro Minute
    return (f'<span class="atem" title="80 % der Werte zwischen {komma(a["p10"])} und {komma(a["p90"])}">'
            f'<svg viewBox="0 0 90 14" aria-hidden="true">{rechteck(0, 6.5, 90, 1, "band")}'
            f'{rechteck(x(a["p10"]), 4, x(a["p90"]) - x(a["p10"]), 6, "band")}'
            f'<circle class="punkt" cx="{x(a["median"]):.1f}" cy="7" r="4.5"/></svg>{komma(a["median"])}</span>')


def seite(naechte: list[tuple[str, dict]]) -> str:
    """naechte: (Verweis auf den Bericht, Ergebnis), älteste zuerst."""
    alle = [e for _, e in naechte]
    von, bis = _achse(alle)
    letzte, davor = alle[-1], alle[:-1][-14:]


    def schnitt(hole, text):
        werte = [hole(e) for e in davor if hole(e) is not None]
        return f"Schnitt davor {text(mean(werte))}" if werte else ""

    kacheln = [
        ("Im Bett", f"{stunden(letzte['im_bett_min'])} min", schnitt(lambda e: e["im_bett_min"], lambda w: f"{stunden(w)} min")),
        ("Davon ruhig", f"{letzte['ruhig_prozent']}{NBSP}%", schnitt(lambda e: e["ruhig_prozent"], lambda w: f"{w:.0f}{NBSP}%")),
        ("Atemzüge pro Minute", komma(letzte["atem"]["median"]), schnitt(lambda e: e["atem"]["median"], komma)),
        ("Atempausen ab 10 s", str(len(letzte["pausen"])), schnitt(lambda e: len(e["pausen"]), komma)),
    ]
    mit_uhr = any(e["uhr"] for e in alle)
    zeilen = []
    for verweis, e in reversed(naechte):
        uhr = e["uhr"]
        zeilen.append(
            f'<tr><td><a href="{verweis}">{tag(abend(e))}</a></td><td class="streifen">{_streifen(e, von, bis)}</td>'
            f"<td>{stunden(e['im_bett_min'])}</td><td>{e['ruhig_prozent']} %</td><td>{_atem(e['atem'])}</td>"
            f"<td>{len(e['pausen'])}</td><td>{komma(e['bewegungen_pro_stunde'], 0)}</td>"
            + (f"<td>{uhr['davon_gefunden']} von {uhr['rem_phasen']}</td>" if uhr else "<td>–</td>" if mit_uhr else "") + "</tr>")
    marken = "".join(f'<span style="left:{100 * i / (bis - von):.2f}%">{(von + i + 12) % 24}</span>'
                     for i in range(0, bis - von + 1, 2 if bis - von > 9 else 1))
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tiefschlaf: alle Nächte</title><style>{STIL}</style></head><body><main>
<h1>Tiefschlaf</h1><p class="unter">{len(alle)} {"Nacht" if len(alle) == 1 else "Nächte"}, die letzte vom {tag(abend(letzte))}</p>
<div class="kacheln">{"".join(f'<div class="kachel"><span>{n}</span><b>{w}</b><span>{s}</span></div>' for n, w, s in kacheln)}</div>
<div class="legende"><span><i style="background:var(--ruhig)"></i>ruhig</span><span><i style="background:var(--unruhig)"></i>unruhig</span>
<span><i style="background:var(--traum)"></i>vermuteter Traumschlaf</span><span><i style="background:var(--tinte);width:3px"></i>Atempause ab 10 s</span></div>
<div class="rahmen"><table><thead><tr><th>Abend</th><th class="streifen"><div class="achse">{marken}</div></th><th>Im Bett</th><th>Ruhig</th>
<th>Atemzüge/min</th><th>Pausen</th><th>Bewegungen/h</th>{"<th>REM der Uhr<br>gefunden</th>" if mit_uhr else ""}</tr></thead>
<tbody>{"".join(zeilen)}</tbody></table></div>
<footer>Tiefschlaf ist kein Medizinprodukt. Traumschlaf ist aus dem unregelmäßigen Atem geschätzt. Atempausen sind Stellen ohne
sichtbare Atembewegung; eine Schlafapnoe lässt sich damit weder feststellen noch ausschließen.</footer>
</main></body></html>"""


def schreibe(e: Einstellungen, melde=print) -> Path | None:
    ziel = zielordner(e, melde)
    naechte = ausgewertete_naechte(e)
    if not naechte:
        return None
    verweis = lambda o: f"{o.name}/bericht.png" if o.parent == ziel else (o / "bericht.png").resolve().as_uri()
    datei = ziel / "uebersicht.html"
    datei.write_text(seite([(verweis(o), r) for o, r in naechte]), encoding="utf-8")
    return datei
