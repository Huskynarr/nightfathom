"""doctor.html: printable summary of several nights for a doctor's appointment (print it as a PDF in the browser)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from nightfathom.analysis import analyzed_nights
from nightfathom.i18n import _, date, evening, language, number
from nightfathom.page import NBSP, bed_clock, evening_of, hours, in_bed, moment, nights, rectangle
from nightfathom.settings import Settings, target_folder
from nightfathom.themes import css

# Always light, because it is meant for paper
STYLE = f":root{{{css('light')}}}" + """
@page{size:A4;margin:16mm}
*{box-sizing:border-box}
body{margin:0 auto;max-width:180mm;padding:8mm 0;background:#fff;color:var(--ink);font:10.5pt/1.4 "Segoe UI",system-ui,sans-serif}
@media print{body{padding:0}}
h1{font-size:20pt;margin:0}h2{font-size:13pt;margin:7mm 0 2mm;break-after:avoid}p{margin:0 0 2mm}
.sub{color:var(--gray);margin-bottom:5mm}
table{border-collapse:collapse;width:100%}
.measurements{margin-bottom:3mm}
tr{break-inside:avoid}
@media screen{
  .measurements{overflow-x:auto}
  .measurements:focus-visible{outline:2px solid var(--ink);outline-offset:-2px}
  .form td:first-child{max-width:60vw}
}
@media print{.measurements{break-inside:avoid}}
th,td{border:.3mm solid #cfd3d8;padding:1.6mm 2.4mm;text-align:left;vertical-align:top}
th{background:#f3f4f6;font-weight:600}
.form td:first-child{width:62mm}.form td{height:9mm}
figure{margin:0 0 3mm;break-inside:avoid}figcaption{font-weight:600;margin-bottom:1mm}
svg{display:block;width:100%;height:auto}
svg text{font-size:11px;fill:var(--gray)}
.band{fill:#eceef1}.m{fill:#b9bec6}.w{fill:var(--dream)}.d{fill:#b7a9f2}.p{stroke:#c0392b;stroke-width:1.6}
.line{fill:none;stroke:var(--ink);stroke-width:1.6}
svg .pt{fill:#c0392b}
ul{margin:0;padding-left:5mm}li{margin-bottom:1mm}a{color:inherit}.small{font-size:9pt;color:var(--gray)}
"""


def _link(url, text) -> str:
    return f'<a href="{url}">{text}</a>'


def _range(low, high) -> str:
    return _("{low} to {high}", low=low, high=high)


def _course(r) -> str:
    """REM phases, breathing rate (median per 5 min), pauses and movement on a time axis, from lying down to getting up."""
    (start, end), began = in_bed(r), moment(r["start"])
    left, width = 66, 628
    x = lambda when: left + width * min(max((when - start) / (end - start), 0), 1)
    y = lambda rate: 96 - (min(max(rate, 10), 26) - 10) * 4.2
    five = lambda i: began + timedelta(seconds=10 * i * r["segment_s"])            # start of the i-th 5-minute value
    parts = [f'<text x="{left - 6}" y="{height:.0f}" text-anchor="end">{name}</text>'
             for name, height in (("REM", 15), ("20", y(20) + 4), ("12", y(12) + 4), (_("Movement"), 138))]
    parts.append(rectangle(left, y(20), width, y(12) - y(20), "band"))
    for kind, height, phases in (("d", 6, r["dreams"]), ("w", 13, (r["watch"] or {}).get("rem") or [])):
        parts += [rectangle(x(moment(p["start"])), height, x(moment(p["end"])) - x(moment(p["start"])), 5, kind) for p in phases]
    points = []
    for i, rate in enumerate([*r["breathing_5min"], None]):
        if rate is not None:
            points.append(f"{x(five(i + 0.5)):.1f},{y(rate):.1f}")
        elif points:
            parts.append(f'<polyline class="line" points="{" ".join(points)}"/>')
            points = []
    for i, seconds in enumerate(r["movement_5min"]):
        height = min(seconds, 120) * 0.22
        if seconds and x(five(i + 1)) - x(five(i)) > 1.5:
            parts.append(rectangle(x(five(i)) + 0.5, 138 - height, x(five(i + 1)) - x(five(i)) - 1, height, "m"))
    for p in r["pauses"]:
        middle = x(moment(p["time"]))
        offset, anchor = (-4, "end") if middle > left + width - 40 else (4, "start")
        parts.append(f'<line class="p" x1="{middle:.1f}" x2="{middle:.1f}" y1="24" y2="100"/>'
                     f'<text class="pt" x="{middle + offset:.1f}" y="32" text-anchor="{anchor}">{number(p["seconds"], 0)} s</text>')
    hour = start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while hour < end:
        parts.append(f'<text x="{min(x(hour), 684):.1f}" y="153" text-anchor="middle">{hour:%H:%M}</text>')
        hour += timedelta(hours=1)
    return f'<svg viewBox="0 0 700 156" role="img" aria-label="{_("Timeline of the night")}">{"".join(parts)}</svg>'


def page(results: list[dict]) -> str:
    """results: oldest first."""
    with_watch = any(r["watch"] for r in results)
    fixed = lambda text: text.replace(" ", NBSP)

    def pauses(r):
        lengths = ", ".join(f"{number(p['seconds'], 0)}{NBSP}s" for p in r["pauses"])
        return f"{len(r['pauses'])}" + (f"<br>({lengths})" if lengths else "")

    def twitches(r):
        minutes = r.get("likely_asleep_min", r["in_bed_min"])       # before version 0.13 only the time in bed was known
        return number(60 * r["twitches_in_series"] / minutes if minutes else None)

    def stages(r):
        names = (("deep", _("deep")), ("rem", "REM"), ("light", _("light")), ("awake", _("awake")))
        return "<br>".join(fixed(f"{name} {hours(r['watch']['minutes'][key], unit=False)}") for key, name in names) if r["watch"] else "–"

    rest = _link("https://www.lung.org/blog/respiratory-rate-vital-signs", _range(12, 20))
    asleep = _link("https://pmc.ncbi.nlm.nih.gov/articles/PMC8443549/", _range(number(11.8), number(19.2)))
    rows = [
        (_("Time in bed"), lambda r: f"{fixed(_range(*(f'{t:%H:%M}' for t in bed_clock(r))))}<br>{hours(r['in_bed_min'])}", ""),
        (_("Breaths per minute: median (middle 80% of the values)"),
         lambda r: f"{number(r['breathing']['median'])}<br>({fixed(_range(number(r['breathing']['p10']), number(r['breathing']['p90'])))})",
         _("At rest {rest}, asleep {asleep} (90% range in healthy people)", rest=rest, asleep=asleep)),
        (_("No visible breathing movement for 10 s or more"), pauses, _("Not an AHI, see limits")),
        (_("Larger movements per hour"), lambda r: number(r["movements_per_hour"], 0),
         _("Healthy people: {count} (different method)", count=_link("https://pmc.ncbi.nlm.nih.gov/articles/PMC11381566/", "11"))),
        (_("Short twitches in series per hour of likely sleep"), twitches,
         _("At least 4, 5 to 90 s apart. Considered abnormal: {rate} plus symptoms",
           rate=_link("https://www.ncbi.nlm.nih.gov/books/NBK560727/", _("more than 15 per hour")))),
    ]
    if with_watch:
        rows.append((_("Sleep stages according to the watch"), stages, _("Estimate of the watch, in hours and minutes")))
    def measurements(group):
        def cells(pick, tag="td"):
            return "".join(f"<{tag}>{pick(r)}</{tag}>" for r in group)

        headings = cells(lambda r: fixed(evening(evening_of(r))), "th")
        body = "".join(f"<tr><td>{name}</td>{cells(pick)}<td>{comparison}</td></tr>" for name, pick, comparison in rows)
        return (f'<div class="measurements" role="region" aria-label="{_("Measurements")}" tabindex="0">'
                f'<table><tr><th>{_("Evening")}</th>{headings}<th>{_("For comparison")}</th></tr>{body}</table></div>')

    first, last = evening_of(results[0]), evening_of(results[-1])
    period = date(first) if first == last else _range(date(first), date(last))
    fields = (_("Name, date of birth"), _("Symptoms, reason for the visit"), _("Medication, medical history"), _("Pet or partner in the bed"))
    legend = _("Line: breaths per minute, 12 to 20 shaded in gray. Red: moments without visible breathing movement. "
               "Violet: likely REM sleep, estimated from irregular breathing. Bars: movement per 5 minutes.")
    if with_watch:
        legend += " " + _("Dark violet: REM sleep according to the watch.")
    apnea = _("The measurement can neither confirm nor rule it out. During obstructive pauses the chest keeps moving ({source}), "
              "so the camera can miss them.", source=_link("https://pmc.ncbi.nlm.nih.gov/articles/PMC10071374", "Javaheri 2023"))
    limits = (
        (_("Not measured:"), _("air flow, oxygen saturation, brain waves, snoring.")),
        (_("Sleep apnea:"), apnea),
        (_("Likely sleep:"), _("estimated from movement. Times with a lot of it do not count, for example before falling asleep.")),
        (_("Breathing signal:"), _("visible for at least {percent}% of the time in bed.", percent=min(r["signal_percent"] for r in results))),
    )
    return f"""<!DOCTYPE html>
<html lang="{language()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{_("Sleep measurement at home")}</title><style>{STYLE}</style></head><body>
<h1>{_("Sleep measurement at home")}</h1>
<p class="sub">{nights(len(results))}, {period}. {_("Summary for a doctor's appointment")}</p>
<table class="form">{"".join(f"<tr><td>{field}</td><td></td></tr>" for field in fields)}</table>
<h2>{_("Measurements")}</h2>
{"".join(measurements(results[i:i + 3]) for i in range(0, len(results), 3))}
<h2>{_("Timeline of the night")}</h2>
<p class="small">{legend}</p>
{"".join(f"<figure><figcaption>{evening(evening_of(r))}</figcaption>{_course(r)}</figure>" for r in results)}
<h2>{_("Method and limits")}</h2>
<p>{_("A depth camera (Azure Kinect) measures the distance to the blanket five times per second. A regular rise counts as a breath, "
      "a jump of more than 15 mm as movement. The analysis (Nightfathom {version}) is free software and not a medical device.",
      version=results[-1]["version"])}</p>
<ul>{"".join(f"<li><b>{name}</b> {text}</li>" for name, text in limits)}</ul>
</body></html>"""


def write(s: Settings, count=3, say=print) -> Path | None:
    results = [r for _folder, r in analyzed_nights(s)[-count:]]
    if not results:
        return None
    file = target_folder(s, say) / "doctor.html"
    file.write_text(page(results), encoding="utf-8")
    return file
