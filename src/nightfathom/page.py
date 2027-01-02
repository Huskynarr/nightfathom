"""Shared building blocks of the HTML pages (overview and doctor's sheet). One file each, no internet needed."""

from __future__ import annotations

from datetime import datetime, timedelta

from nightfathom.i18n import _

NBSP = "\u00a0"          # no-break space: keeps number and unit on one line


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=None)


def in_bed(r: dict) -> tuple[datetime, datetime]:
    """From the first to the last segment with someone in bed."""
    status, step = r["status"], timedelta(seconds=r["segment_s"])
    before, after = len(status) - len(status.lstrip("-")), len(status) - len(status.rstrip("-"))
    return moment(r["start"]) + before * step, moment(r["end"]) - after * step


def bed_clock(r: dict) -> tuple[datetime, datetime]:
    """Local times for comparisons. Plots use in_bed for continuous elapsed time."""
    if "local_bed_times" in r:
        start, end = r["local_bed_times"]
        return moment(start), moment(end)
    return in_bed(r)


def evening_of(r: dict):
    """The day a night belongs to: going to bed at 1 a.m. still counts for the evening before."""
    return (in_bed(r)[0] - timedelta(hours=12)).date()


def hours(minutes, unit=True) -> str:
    minutes = round(minutes)
    text = _("{h} h {m:02d} min", h=minutes // 60, m=minutes % 60) if unit else f"{minutes // 60} h {minutes % 60:02d}"
    return text.replace(" ", NBSP)


def nights(count) -> str:
    return _("1 night") if count == 1 else _("{count} nights", count=count)


def rectangle(x, y, width, height, kind, title="") -> str:
    inside = f"<title>{title}</title>" if title else ""
    return f'<rect class="{kind}" x="{x:.1f}" y="{y:.1f}" width="{max(width, 0.6):.1f}" height="{height:.1f}">{inside}</rect>'

