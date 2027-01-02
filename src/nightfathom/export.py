"""Files to pass on: a presentation of a night, and a table of all nights."""

from __future__ import annotations

import csv
from importlib.util import find_spec
from pathlib import Path

from nightfathom import slides, themes
from nightfathom.analysis import analyzed_nights
from nightfathom.i18n import _, csv_delimiter, number
from nightfathom.page import bed_clock, evening_of
from nightfathom.settings import Settings, target_folder

PRESENTATIONS = ("pptx", "pdf", "png")


def powerpoint_possible() -> bool:
    return find_spec("pptx") is not None


def _keep_changed(file: Path, say):
    """A presentation that somebody has worked on gets another name instead of being overwritten."""
    if file.exists() and slides.changed_by_hand(file):
        i, other = 1, file.with_name(f"{file.stem}-changed.pptx")
        while other.exists():
            i += 1
            other = file.with_name(f"{file.stem}-changed-{i}.pptx")
        file.rename(other)
        say(_("You have changed {file}. I kept your version as {other}", file=file, other=other.name))


def write_presentation(folder: Path, r: dict, formats=("pptx", "pdf"), theme=None, target: Path | None = None, say=print) -> list[Path]:
    """Write the slides of a night, next to its report or into the folder target. Dark unless a theme was chosen."""
    color = themes.THEMES[theme or ("dark" if themes.chosen() == "auto" else themes.chosen())]
    deck = slides.slides_for(r)
    base = target / f"{folder.resolve().name} presentation" if target else folder / "presentation"
    base.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for kind in formats:
        file = base.with_name(f"{base.name}.{kind}")
        if kind == "png":
            files += slides.write_png(deck, file, color)
            continue
        if kind == "pptx":
            _keep_changed(file, say)
            slides.write_pptx(deck, file, color)
        else:
            slides.write_pdf(deck, file, color)
        files.append(file)
    return files


def write_table(s: Settings, target: Path | None = None, say=print) -> Path | None:
    """nights.csv: one line per night with all key figures, oldest first."""
    nights = analyzed_nights(s)
    if not nights:
        return None
    plain = lambda value: "" if value is None else str(value)
    decimal = lambda value: "" if value is None else number(value)
    columns = (
        (_("evening"), lambda r: f"{evening_of(r):%Y-%m-%d}"),
        (_("in bed from"), lambda r: f"{bed_clock(r)[0]:%H:%M}"),
        (_("in bed until"), lambda r: f"{bed_clock(r)[1]:%H:%M}"),
        (_("minutes in bed"), lambda r: plain(r["in_bed_min"])),
        (_("calm in %"), lambda r: plain(r["calm_percent"])),
        (_("larger movements"), lambda r: plain(r["movements"])),
        (_("movements per hour"), lambda r: decimal(r["movements_per_hour"])),
        (_("twitches in series"), lambda r: plain(r["twitches_in_series"])),
        (_("breaths per minute"), lambda r: decimal(r["breathing"]["median"])),
        (_("breaths per minute, 10th percentile"), lambda r: decimal(r["breathing"]["p10"])),
        (_("breaths per minute, 90th percentile"), lambda r: decimal(r["breathing"]["p90"])),
        (_("breathing pauses"), lambda r: plain(len(r["pauses"]))),
        (_("longest pause in s"), lambda r: decimal(max((p["seconds"] for p in r["pauses"]), default=None))),
        (_("likely REM phases"), lambda r: plain(len(r["dreams"]))),
        (_("REM phases of the watch"), lambda r: plain(r["watch"] and r["watch"]["rem_phases"])),
        (_("of these found"), lambda r: plain(r["watch"] and r["watch"]["rem_found"])),
        (_("breathing signal in %"), lambda r: plain(r["signal_percent"])),
        (_("recording coverage in %"), lambda r: number(r["coverage_percent"], 2) if "coverage_percent" in r else ""),
        (_("missing time in s"), lambda r: decimal(r.get("missing_s"))),
        (_("longest gap in s"), lambda r: decimal(r.get("longest_gap_s"))),
        (_("longest still stretch in s"), lambda r: plain(r.get("longest_still_s"))),
        (_("folder"), lambda r: r["recording"]),
    )
    file = (target or target_folder(s, say)) / "nights.csv"
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=csv_delimiter())
        writer.writerow([name for name, _pick in columns])
        writer.writerows([pick(r) for _name, pick in columns] for _folder, r in nights)
    return file
