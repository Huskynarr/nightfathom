"""Read sleep stages from a Samsung Health data export and compare them with the Kinect.

Export on the phone: Samsung Health > Settings > Download personal data. The result is a folder
samsunghealth_<name>_<time> with one CSV file per kind of data. Only com.samsung.health.sleep_stage is needed.
"""

from __future__ import annotations

import csv
import io
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from nightfathom.i18n import _

IMPORT_ERRORS = (OSError, ValueError, OverflowError, csv.Error, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError)
STAGES = {"40001": "awake", "40002": "light", "40003": "deep", "40004": "rem"}
PATTERN = "com.samsung.health.sleep_stage."


def _tables(path: Path):
    """Content of all sleep stage tables below path, also inside zip files."""
    if path.is_file() and path.suffix.lower() == ".zip":
        zips, csvs = [path], []
    elif path.is_file():
        zips, csvs = [], [path]
    else:
        zips, csvs = sorted(path.rglob("*samsunghealth*.zip")), sorted(path.rglob(PATTERN + "*csv"))
    for file in csvs:
        try:
            yield file.read_text(encoding="utf-8-sig")
        except IMPORT_ERRORS as error:
            if path.is_file():
                raise
            print(_("I cannot read the watch export ({error})", error=f"{type(error).__name__}: {file.name}"))
    for file in zips:
        try:
            with zipfile.ZipFile(file) as z:
                for name in z.namelist():
                    if PATTERN in name and name.lower().endswith(".csv"):
                        yield z.read(name).decode("utf-8-sig")
        except IMPORT_ERRORS as error:
            if path.is_file():
                raise
            print(_("I cannot read the watch export ({error})", error=f"{type(error).__name__}: {file.name}"))


def _timestamp(text: str) -> float:
    """Samsung writes times in UTC, for example 2026-03-01 22:15:00.000, or as milliseconds."""
    if text.isdigit():
        return int(text) / 1000
    pattern = "%Y-%m-%d %H:%M:%S.%f" if "." in text else "%Y-%m-%d %H:%M:%S"
    return datetime.strptime(text, pattern).replace(tzinfo=timezone.utc).timestamp()


def read_export(path: Path, start: float = 0, end: float = float("inf")) -> list[dict]:
    """Sleep stages between start and end: [{"stage": "rem", "start": timestamp, "end": timestamp}, ...]."""
    stages = {}
    invalid = None
    valid_rows = False
    for text in _tables(Path(path)):
        rows = list(csv.reader(io.StringIO(text)))
        # The first line usually names the kind of data, the column names follow (some with com.samsung... in front)
        head = next((i for i, row in enumerate(rows[:3]) if any(c.split(".")[-1] == "start_time" for c in row)), None)
        if head is None:
            continue
        column = {name.split(".")[-1]: i for i, name in enumerate(rows[head])}
        if not {"start_time", "end_time", "stage"} <= column.keys():
            continue
        for row in rows[head + 1:]:
            if len(row) <= max(column["start_time"], column["end_time"], column["stage"]):
                continue
            stage = STAGES.get(row[column["stage"]].strip())
            a, b = (row[column[name]].strip() for name in ("start_time", "end_time"))
            if stage and a and b:
                try:
                    a, b = _timestamp(a), _timestamp(b)
                except (ValueError, OverflowError) as error:
                    invalid = error
                    continue
                if b <= a:
                    continue
                valid_rows = True
                if b > start and a < end:
                    stages[a, b] = {"stage": stage, "start": a, "end": b}      # the same entry from several exports
    if invalid and not valid_rows:
        raise invalid
    return [stages[key] for key in sorted(stages)]


def compare(stages: list[dict], dreams: list[tuple], in_bed, t0: float, segment: int) -> dict:
    """How well do the likely dream phases match the REM phases of the watch?"""
    n = len(in_bed)
    stages = [p for p in stages if p["end"] > t0 and p["start"] < t0 + n * segment]
    time = t0 + (np.arange(n) + 0.5) * segment
    watch, measured = np.full(n, "", dtype="U5"), np.zeros(n, bool)
    for p in stages:
        watch[(time >= p["start"]) & (time < p["end"])] = p["stage"]
    for a, b in dreams:
        measured[a:b] = True
    valid = (watch != "") & in_bed
    minutes = {stage: round((watch == stage).sum() * segment / 60) for stage in STAGES.values()}
    rem, kappa = (watch == "rem")[valid], None
    if valid.any():
        agreement = (rem == measured[valid]).mean()
        chance = rem.mean() * measured[valid].mean() + (1 - rem.mean()) * (1 - measured[valid].mean())
        kappa = round(float((agreement - chance) / (1 - chance)), 2) if chance < 1 else None

    # Join REM phases that are interrupted for 15 min at most, then compare when they begin
    phases = []
    for p in stages:
        if p["stage"] == "rem":
            if phases and p["start"] - phases[-1][1] <= 15 * 60:
                phases[-1][1] = max(phases[-1][1], p["end"])
            else:
                phases.append([p["start"], p["end"]])
    offsets = []
    for start, end in phases:
        close = [t0 + a * segment - start for a, b in dreams if t0 + b * segment > start - 600 and t0 + a * segment < end]
        offsets.append(round(close[0] / 60) if close else None)
    began = datetime.fromtimestamp(t0).astimezone()
    text = lambda moment: (began + timedelta(seconds=moment - t0)).isoformat(timespec="seconds")
    return {"minutes": minutes, "rem": [{"start": text(a), "end": text(b)} for a, b in phases],
            "rem_phases": len(phases), "rem_found": sum(offset is not None for offset in offsets),
            "start_offset_min": offsets, "kappa_rem": kappa}
