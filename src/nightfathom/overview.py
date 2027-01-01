"""overview.html: all nights below each other on a common time axis."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path
from statistics import mean

from nightfathom.analysis import analyzed_nights
from nightfathom.i18n import _, evening, language, number, percent
from nightfathom.page import evening_of, hours, in_bed, moment, nights, rectangle
from nightfathom.settings import Settings, target_folder
from nightfathom.storage import runs
from nightfathom.themes import adaptive_css, chosen

STYLE = adaptive_css() + """
*{box-sizing:border-box}
body{margin:0;background:var(--background);color:var(--ink);font:16px/1.45 system-ui,"Segoe UI",sans-serif}
main{max-width:1240px;margin:0 auto;padding:40px 24px 64px}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px 24px}
h1{font-size:30px;margin:0}
nav{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;color:var(--gray);font-size:14px}
details{position:relative}
summary{color:var(--ink);background:var(--tile);border:1px solid var(--gray);border-radius:6px;padding:4px 12px;cursor:pointer}
.menu{position:absolute;right:0;z-index:1;margin-top:6px;padding:8px 0;min-width:270px;background:var(--tile);border:1px solid var(--gray);border-radius:8px}
.menu a{display:block;padding:7px 16px;text-decoration:none}.menu a:hover{text-decoration:underline}
select{font:inherit;color:var(--ink);background:var(--tile);border:1px solid var(--gray);border-radius:6px;padding:4px 8px;margin-left:6px}
:focus-visible{outline:3px solid var(--breath);outline-offset:2px}
.sub{color:var(--gray);margin:4px 0 32px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:40px}
.tile{background:var(--tile);border:1px solid var(--frame);border-radius:10px;padding:16px 18px}
.tile b{display:block;font-size:28px;line-height:1.2;margin:2px 0}
.tile span{color:var(--gray);font-size:14px}
.legend{display:flex;flex-wrap:wrap;gap:6px 20px;color:var(--gray);font-size:14px;margin-bottom:8px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px;forced-color-adjust:none}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:980px}
th{font-weight:500;color:var(--gray);font-size:14px;text-align:right;padding:6px 10px;white-space:nowrap;vertical-align:bottom}
td{text-align:right;padding:9px 10px;border-top:1px solid var(--line);white-space:nowrap;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;padding-left:0}
.strip{width:52%;padding:9px 6px}
svg{display:block;width:100%;height:34px;overflow:visible}
.axis{position:relative;height:18px}
.axis span{position:absolute;transform:translateX(-50%);font-size:13px}
a{color:inherit;text-decoration-color:var(--gray);text-underline-offset:3px}
.c{fill:var(--calm)}.r{fill:var(--restless)}.d{fill:var(--dream)}.p{fill:var(--ink)}.g{stroke:var(--line)}
.rate{display:inline-grid;grid-template-columns:90px 40px;align-items:center;gap:8px}
.rate svg{height:14px}.band{fill:var(--calm)}.dot{fill:var(--breath)}
footer{color:var(--gray);font-size:14px;margin-top:32px;max-width:72ch}
"""


# Remembers the choice in this browser. Without a choice the page follows the settings, or the system
SWITCH = """<script>
{const root = document.documentElement, look = document.getElementById("look"), key = "nightfathom-theme";
const show = name => { if (name) root.dataset.theme = name; else delete root.dataset.theme; look.value = name; };
let name = root.dataset.theme || "";
try { name = localStorage.getItem(key) ?? name; } catch {}
show(name);
look.onchange = () => { show(look.value); try { localStorage.setItem(key, look.value); } catch {} };}
</script>"""


def _noon(r):
    return datetime.combine(evening_of(r), time(12))


def _axis(results) -> tuple[int, int]:
    """Common period of all nights in full hours after noon of the evening they belong to."""
    hour = timedelta(hours=1)
    return (min((in_bed(r)[0] - _noon(r)) // hour for r in results),
            max(-((_noon(r) - in_bed(r)[1]) // hour) for r in results))


def _strip(r, first, last) -> str:
    """Blue: in bed. On top in orange: restless. Below: likely REM sleep. Above: breathing pauses."""
    x = lambda when: 1000 * ((when - _noon(r)).total_seconds() / 3600 - first) / (last - first)
    start, step = moment(r["start"]), timedelta(seconds=r["segment_s"])
    parts = [f'<line class="g" x1="{x(_noon(r) + timedelta(hours=h)):.1f}" x2="{x(_noon(r) + timedelta(hours=h)):.1f}" '
             'y1="0" y2="34" vector-effect="non-scaling-stroke"/>' for h in range(first, last + 1)]
    for kind, segments, width, title in (
            ("c", runs([s != "-" for s in r["status"]]), 0, _("in bed")),
            ("r", runs([s == "r" for s in r["status"]]), 2, _("restless"))):
        for a, b in segments:
            a, b = start + a * step, start + b * step
            parts.append(rectangle(x(a), 8, max(x(b) - x(a), width), 18, kind, f"{a:%H:%M}–{b:%H:%M}: {title}"))
    for dream in r["dreams"]:
        a, b = moment(dream["start"]), moment(dream["end"])
        parts.append(rectangle(x(a), 28, x(b) - x(a), 6, "d", f"{a:%H:%M}–{b:%H:%M}: {_('likely REM sleep')}"))
    for pause in r["pauses"]:
        when = moment(pause["time"])
        parts.append(rectangle(x(when) - 1.5, 0, 3, 7, "p", f"{when:%H:%M}: {_('breathing pause')}, {number(pause['seconds'], 0)} s"))
    return ('<svg viewBox="0 0 1000 34" preserveAspectRatio="none" shape-rendering="crispEdges" role="img" '
            f'aria-label="{_("Timeline of the night")}">{"".join(parts)}</svg>')


def _rate(b) -> str:
    if b["median"] is None:
        return "–"
    x = lambda value: max(0, min(90, (value - 8) * 90 / 20))               # scale from 8 to 28 per minute
    title = _("80% of the values lie between {low} and {high}", low=number(b["p10"]), high=number(b["p90"]))
    return (f'<span class="rate" title="{title}"><svg viewBox="0 0 90 14" aria-hidden="true">{rectangle(0, 6.5, 90, 1, "band")}'
            f'{rectangle(x(b["p10"]), 4, x(b["p90"]) - x(b["p10"]), 6, "band")}'
            f'<circle class="dot" cx="{x(b["median"]):.1f}" cy="7" r="4.5"/></svg>{number(b["median"])}</span>')


NAMES = {"pptx": "PowerPoint", "pdf": "PDF"}


def page(entries: list[tuple[str, dict, dict]], table="", sheet="") -> str:
    """entries: (link to the report, result, links to the presentation by kind), oldest first.
    table, sheet: links to the table of all nights and to the doctor's sheet, if there are any."""
    results = [r for _link, r, _files in entries]
    first, last = _axis(results)
    latest, earlier = results[-1], results[:-1][-14:]

    def average(pick, text):
        values = [pick(r) for r in earlier if pick(r) is not None]
        return _("previous average: {value}", value=text(mean(values))) if values else ""

    tiles = [
        (_("In bed"), hours(latest["in_bed_min"]), average(lambda r: r["in_bed_min"], hours)),
        (_("Calm"), percent(latest["calm_percent"]), average(lambda r: r["calm_percent"], percent)),
        (_("Breaths per minute"), number(latest["breathing"]["median"]), average(lambda r: r["breathing"]["median"], number)),
        (_("Breathing pauses (10 s+)"), str(len(latest["pauses"])), average(lambda r: len(r["pauses"]), number)),
    ]
    with_watch = any(r["watch"] for r in results)
    rows = []
    with_slides = any(files for _link, _r, files in entries)
    for link, r, files in reversed(entries):
        watch = r["watch"]
        found = _("{found} of {all}", found=watch["rem_found"], all=watch["rem_phases"]) if watch else "–"
        rows.append(
            f'<tr><td><a href="{link}">{evening(evening_of(r))}</a></td><td class="strip">{_strip(r, first, last)}</td>'
            f"<td>{hours(r['in_bed_min'], unit=False)}</td><td>{percent(r['calm_percent'])}</td><td>{_rate(r['breathing'])}</td>"
            f"<td>{len(r['pauses'])}</td><td>{number(r['movements_per_hour'], 0)}</td>"
            + (f"<td>{found}</td>" if with_watch else "")
            + (f"<td>{' · '.join(f'<a href={chr(34)}{file}{chr(34)}>{kind.upper()}</a>' for kind, file in files.items()) or '–'}</td>"
               if with_slides else "") + "</tr>")
    marks = "".join(f'<span style="left:{100 * i / (last - first):.2f}%">{(first + i + 12) % 24}</span>'
                    for i in range(0, last - first + 1, 2 if last - first > 9 else 1))
    legend = "".join(f'<span><i style="background:var(--{color}){extra}"></i>{name}</span>' for color, extra, name in (
        ("calm", "", _("calm")), ("restless", "", _("restless")), ("dream", "", _("likely REM sleep")),
        ("ink", ";width:3px", _("breathing pause (10 s or more)"))))
    looks = (("", _("automatic")), ("light", _("light theme")), ("dark", _("dark theme")),
             ("contrast-light", _("high contrast, light")), ("contrast-dark", _("high contrast, dark")))
    exports = [(file, _("Last night as {format}", format=NAMES[kind])) for kind, file in entries[-1][2].items()]
    exports += [(file, text) for file, text in ((table, _("All nights as a table (CSV)")), (sheet, _("Summary for your doctor"))) if file]
    menu = "".join(f'<a href="{file}">{text}</a>' for file, text in exports)
    menu = f'<details><summary>{_("Export")}</summary><div class="menu">{menu}</div></details>' if menu else ""
    options = "".join(f'<option value="{name}">{text}</option>' for name, text in looks)
    theme = "" if chosen() == "auto" else f' data-theme="{chosen()}"'
    return f"""<!DOCTYPE html>
<html lang="{language()}"{theme}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nightfathom</title><style>{STYLE}</style></head><body><main>
<header><h1>Nightfathom</h1><nav><label>{_("Appearance")}<select id="look">{options}</select></label>{menu}</nav></header>{SWITCH}
<p class="sub">{_("{nights}, most recent: {evening}", nights=nights(len(results)), evening=evening(evening_of(latest)))}</p>
<div class="tiles">{"".join(f'<div class="tile"><span>{name}</span><b>{value}</b><span>{note}</span></div>' for name, value, note in tiles)}</div>
<div class="legend">{legend}</div>
<div class="scroll"><table><thead><tr><th>{_("Evening")}</th><th class="strip"><div class="axis">{marks}</div></th><th>{_("In bed")}</th>
<th>{_("Calm")}</th><th>{_("Breaths/min")}</th><th>{_("Pauses")}</th><th>{_("Movements/h")}</th>
{f"<th>{_('Watch REM<br>found')}</th>" if with_watch else ""}{f"<th>{_('Slides')}</th>" if with_slides else ""}</tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
<footer>{_("Nightfathom is not a medical device. REM sleep is estimated from irregular breathing. Breathing pauses are moments "
           "without visible breathing movement. They can neither confirm nor rule out sleep apnea.")}</footer>
</main></body></html>"""


def write(s: Settings, say=print) -> Path | None:
    from nightfathom.export import write_table

    target = target_folder(s, say)
    found = analyzed_nights(s)
    if not found:
        return None
    link = lambda file: f"{file.parent.name}/{file.name}" if file.parent.parent == target else file.resolve().as_uri()
    entries = [(link(folder / "report.png"), r, {kind: link(folder / f"presentation.{kind}") for kind in NAMES
                                                 if (folder / f"presentation.{kind}").exists()}) for folder, r in found]
    table, sheet = target / "nights.csv", target / "doctor.html"
    try:
        write_table(s, say=say)
    except PermissionError:                              # Excel locks a file as long as it is open
        say(_("{file} is open in another program and keeps its old values for now", file=table))
    file = target / "overview.html"
    file.write_text(page(entries, table.name, sheet.name if sheet.exists() else ""), encoding="utf-8")
    return file
