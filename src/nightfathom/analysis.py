"""Analyze a night: timeline.csv (every 30 s), result.json (key figures) and report.png."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from nightfathom import __version__
from nightfathom.breathing import (MIN_QUALITY, MOVE_DM2, SURE_QUALITY, WINDOW, breathing, moving_area, quietest_part,
                                  tile_area)
from nightfathom.camera import UNIT_MM
from nightfathom.i18n import _, csv_delimiter, number
from nightfathom.night import allowed_tiles
from nightfathom.pauses import CALM_DM2, find_pauses
from nightfathom.report import draw
from nightfathom.settings import Settings, all_nights
from nightfathom.storage import load_night, runs

SEGMENT = 30             # analysis in segments of 30 seconds, like in a sleep laboratory
LARGE_DM2 = 20           # from this area on it is a larger movement
RESTLESS_S = 5           # this many moving seconds make a segment restless
AWAKE_SHARE = 0.15       # with more movement than this in the ten minutes around it, somebody is probably awake
DREAM_PERCENT = 11.5     # from this smoothed variation of the breath intervals on, REM sleep is likely

CALM, RESTLESS, EMPTY = "c", "r", "-"


def breathing_per_segment(D, fps, shape, allowed, area, n):
    """(breaths/min, variation in %, participating tiles) per segment, NaN without a plausible breathing signal."""
    rate, quality, variation = np.full((3, n), np.nan)
    tiles = np.zeros((n, D.shape[1]), bool)
    for i in range(n):
        a = max(0, i * SEGMENT - (WINDOW - SEGMENT) // 2)
        r0, r1 = quietest_part(area[a:a + WINDOW])       # only the longest part without movement counts
        rate[i], quality[i], variation[i], tiles[i] = breathing(D[(a + r0) * fps:(a + r1) * fps], fps, shape, allowed)
    rate[quality < MIN_QUALITY] = np.nan
    for a, b in runs(~np.isnan(rate)):
        if b - a < 3:                                    # single weak hits are mostly chance
            weak = np.arange(a, b)[quality[a:b] < SURE_QUALITY]
            rate[weak] = np.nan
    variation[np.isnan(rate)] = np.nan
    return rate, variation, tiles


def _still_there(D, fps, dm2, calm_breathing, a, b):
    """No breathing measurable, but the surface is the same as shortly before or after, when someone breathed calmly:
    then nobody got up. Whoever leaves the bed changes a much larger area."""
    height = lambda start, end: np.median(D[start * SEGMENT * fps:end * SEGMENT * fps:fps], axis=0) * UNIT_MM
    middle = height(a, b)
    before, after = np.flatnonzero(calm_breathing[max(0, a - 20):a]), np.flatnonzero(calm_breathing[b:b + 20])
    for i in (*(max(0, a - 20) + before[-1:]), *(b + after[:1])):
        reference = height(i, i + 1)
        different = (np.abs(middle - reference) > 50) & (middle > 0) & (reference > 0)
        if dm2[different].sum() < LARGE_DM2:
            return True
    return False


def status_per_segment(D, present, fps, dm2, breathes, moving_s):
    n = len(breathes)
    status = np.where(moving_s >= RESTLESS_S, RESTLESS, CALM).astype(object)
    for a, b in runs(~breathes & (moving_s == 0)):       # at least 1.5 min with neither breathing nor movement
        if b - a >= 3 and not (b - a < 40 and _still_there(D, fps, dm2, breathes & (moving_s == 0), a, b)):
            status[a:b] = EMPTY
    data = present[:n * SEGMENT * fps].reshape(n, -1).mean(axis=1) > 0.5
    status[~data] = EMPTY
    for a, b in runs(status != EMPTY):
        if not breathes[a:b].any():                      # only movement, never breathing: nobody is in bed
            status[a:b] = EMPTY
    return status


def smooth(values, k=8):
    return np.array([np.nanmedian(w) if np.isfinite(w := values[max(0, i - k):i + k + 1]).sum() >= 3 else np.nan
                     for i in range(len(values))])


def smooth_in_bed(values, in_bed):
    smoothed = np.full(len(values), np.nan)
    for start, end in runs(in_bed):
        smoothed[start:end] = smooth(values[start:end])
    return smoothed


def likely_dreams(variation, status, asleep=None):
    """Phases of steadily irregular breathing as [(first segment, end), ...]. An estimate, not a measurement."""
    sleep = np.flatnonzero(status != EMPTY if asleep is None else asleep)
    if not len(sleep):
        return []
    smoothed = smooth_in_bed(variation, status != EMPTY)
    phases = []
    for a, b in runs((smoothed >= DREAM_PERCENT) & (status != EMPTY)):
        if b - a < 8 or a < sleep[0] + 60:               # too short, or within half an hour after falling asleep
            continue
        if phases and a - phases[-1][1] <= 20 and np.all(status[phases[-1][1]:a] != EMPTY):
            phases[-1] = (phases[-1][0], b)
        else:
            phases.append((a, b))
    return phases


def small_movements(area) -> list[tuple[int, int]]:
    """Short small movements as [(first second, end), ...]."""
    active = np.convolve(area >= CALM_DM2, np.ones(3), "same") > 0
    return [(a, b) for a, b in runs(active) if b - a <= 12 and area[a:b].max() < LARGE_DM2]


def likely_asleep(area, in_bed):
    """Segments with little movement in the ten minutes around them. Whoever lies awake moves far more.

    Short small movements do not matter here. Otherwise somebody whose legs twitch all night would seem to be awake.
    """
    moving = area[:len(in_bed) * SEGMENT] >= MOVE_DM2
    for a, b in small_movements(area):
        moving[a:b] = False
    seconds = np.where(in_bed, moving.reshape(len(in_bed), SEGMENT).sum(axis=1), 0)
    side = 300 // SEGMENT
    around = lambda values: np.convolve(values, np.ones(2 * side + 1))[side:side + len(values)]
    return in_bed & (around(seconds) <= AWAKE_SHARE * SEGMENT * around(in_bed))


def twitches_in_series(area) -> list[int]:
    """Seconds of short small movements of which at least 4 follow each other at intervals of 5 to 90 s."""
    all_series, series = [], []
    for t, _end in small_movements(area):
        if series and not 5 <= t - series[-1] <= 90:
            all_series.append(series)
            series = []
        series.append(t)
    return [int(t) for s in [*all_series, series] if len(s) >= 4 for t in s]


def movement_events(area, in_bed, asleep):
    """(number of larger movements in bed, seconds of the twitches in series during likely sleep)"""
    movements, twitches = 0, []
    for a, b in runs(in_bed):
        part = area[a * SEGMENT:b * SEGMENT]
        active = np.convolve(part >= MOVE_DM2, np.ones(5), "same") > 0
        movements += sum(part[i:j].max() >= LARGE_DM2 for i, j in runs(active))
    for a, b in runs(asleep):
        twitches.extend(a * SEGMENT + t for t in twitches_in_series(area[a * SEGMENT:b * SEGMENT]))
    return movements, twitches


def recording_quality(present, fps, in_bed, moving_s):
    """Count gaps after interpolation. Only complete, occupied segments count as still."""
    complete = present[:len(in_bed) * SEGMENT * fps].reshape(len(in_bed), -1).all(axis=1)
    still = complete & in_bed & (moving_s == 0)
    best = max(runs(still), key=lambda pair: pair[1] - pair[0], default=None)
    return {
        "coverage_percent": round(100 * float(present.mean()), 2),
        "missing_s": round(int((~present).sum()) / fps, 1),
        "longest_gap_s": round(max((b - a for a, b in runs(~present)), default=0) / fps, 1),
        "longest_still_s": (best[1] - best[0]) * SEGMENT if best else 0,
        "still_segments": list(best) if best else None,
    }


def analyze(folder: Path, s: Settings, watch_stages=None, say=print) -> dict:
    """watch_stages: sleep stages of a watch for this time, see watch.py."""
    from nightfathom.watch import compare

    folder = Path(folder)
    t0, D, present, info = load_night(folder, say)
    fps, shape = info["fps"], (info["rows"], info["columns"])
    if len(D) < 90 * fps:
        raise SystemExit(_("{folder} is too short, at least 90 seconds are needed.", folder=folder))
    allowed = allowed_tiles(s.area)
    distance, dm2 = tile_area(D, fps, shape, info["field_of_view"])
    area = moving_area(D, fps, dm2 * allowed, shape)
    n = len(area) // SEGMENT
    moving_s = (area[:n * SEGMENT].reshape(n, -1) >= MOVE_DM2).sum(axis=1)
    rate, variation, tiles = breathing_per_segment(D, fps, shape, allowed, area, n)
    breathes = ~np.isnan(rate)
    status = status_per_segment(D, present, fps, dm2 * allowed, breathes, moving_s)
    in_bed = status != EMPTY
    if watch_stages:
        watch_stages = [p for p in watch_stages if p["end"] > t0 and p["start"] < t0 + n * SEGMENT]
    hours = in_bed.sum() * SEGMENT / 3600

    asleep = likely_asleep(area, in_bed)
    movements, twitches = movement_events(area, in_bed, asleep)
    pauses = [(start, duration) for start, duration in find_pauses(D, fps, shape, allowed, area)
              if start // SEGMENT < n and in_bed[int(start // SEGMENT)]]
    dreams = likely_dreams(variation, status, asleep)
    began = datetime.fromtimestamp(t0).astimezone()      # counted from here on: no jump when daylight saving time changes
    text = lambda seconds: (began + timedelta(seconds=seconds)).isoformat(timespec="seconds")
    rounded = lambda value: None if not np.isfinite(value) else round(float(value), 1)
    hits = tiles[breathes].mean(axis=0) if breathes.any() else np.zeros(D.shape[1])
    percentile = lambda q: rounded(np.nanpercentile(rate, q)) if breathes.any() else None
    fives = range(0, n, 10)                              # course for overview and doctor's sheet: one value per 5 minutes

    result = {
        "version": __version__, "recording": folder.name, "segment_s": SEGMENT,
        **recording_quality(present, fps, in_bed, moving_s),
        "start": text(0), "end": text(n * SEGMENT),
        "in_bed_min": round(hours * 60), "calm_min": round((status == CALM).sum() * SEGMENT / 60),
        "calm_percent": round(100 * (status == CALM).sum() / max(in_bed.sum(), 1)),
        "movements": int(movements), "movements_per_hour": rounded(movements / hours) if hours else None,
        "likely_asleep_min": round(asleep.sum() * SEGMENT / 60),
        "twitches_in_series": len(twitches), "twitches": [text(t) for t in twitches],
        "breathing": {"median": percentile(50), "p10": percentile(10), "p90": percentile(90)},
        "pauses": [{"time": text(start), "seconds": round(duration, 1)} for start, duration in pauses],
        "dreams": [{"start": text(a * SEGMENT), "end": text(b * SEGMENT)} for a, b in dreams],
        "signal_percent": round(100 * breathes[in_bed].mean()) if in_bed.any() else 0,
        "status": "".join(status),
        "breathing_5min": [rounded(np.nanmedian(rate[i:i + 10])) if breathes[i:i + 10].sum() >= 3 else None for i in fives],
        "movement_5min": [int(moving_s[i:i + 10].sum()) for i in fives],
        "watch": compare(watch_stages, dreams, in_bed, t0, SEGMENT) if watch_stages else None,
        "series": {"breathing": [rounded(value) for value in rate], "variation": [rounded(value) for value in variation],
                   "moving_s": [int(value) for value in moving_s]},                    # one value per segment
        "map": {"distance_mm": distance.reshape(shape).round().astype(int).tolist(),
                "breathing_percent": (100 * hits).reshape(shape).round().astype(int).tolist()},
    }
    clock_change = began.utcoffset() != datetime.fromtimestamp(t0 + n * SEGMENT).astimezone().utcoffset()
    if clock_change and in_bed.any():
        occupied = np.flatnonzero(in_bed)
        result["local_bed_times"] = [
            datetime.fromtimestamp(t0 + int(i) * SEGMENT).astimezone().isoformat(timespec="seconds")
            for i in (occupied[0], occupied[-1] + 1)]
    _write_result(folder, result)

    cell = lambda value, digits=1: number(value, digits) if np.isfinite(value) else ""
    words = {CALM: _("calm"), RESTLESS: _("restless"), EMPTY: _("empty or no data")}
    with open(folder / "timeline.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=csv_delimiter())                  # so that Excel opens it with a double click
        writer.writerow([_("time"), _("status"), _("breaths per minute"), _("variation of breath intervals in %"),
                         _("seconds with movement")])
        for i in range(n):
            stamp = datetime.fromtimestamp(t0 + i * SEGMENT).astimezone().isoformat(" ", timespec="seconds") if clock_change else (
                began + timedelta(seconds=i * SEGMENT)).strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([stamp, words[status[i]],
                             cell(rate[i]), cell(variation[i], 0), moving_s[i]])

    draw(folder / "report.png", result, t0, status, moving_s, rate, variation, smooth_in_bed(variation, in_bed),
         distance.reshape(shape), hits.reshape(shape), s.area, watch_stages)
    return result


def _write_result(folder, result):
    # Keep temporary health data private and on the same volume for atomic replacement.
    path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, prefix=".result-", suffix=".tmp",
                                delete=False) as pending:
            path = Path(pending.name)
            pending.write("{\n" + ",\n".join(
                f"{json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}" for key, value in result.items()) + "\n}\n")
        path.replace(folder / "result.json")
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def load_result(folder: Path) -> dict | None:
    file = Path(folder) / "result.json"
    try:
        result = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:
        print(_("{file} is damaged and will be skipped.", file=file))
        return None
    return result if isinstance(result, dict) and "in_bed_min" in result else None


def analyzed_nights(s: Settings) -> list[tuple[Path, dict]]:
    """(folder, result) of all analyzed nights with at least one hour in bed, oldest first."""
    found = []
    for folder in all_nights(s):
        result = load_result(folder)
        # A reconnected drive can have the first parts but no analysis yet.
        rescue = s.fallback / folder.name
        if result is None and rescue != folder and (rescue / "info.json").is_file():
            folder, result = rescue, load_result(rescue)
        if result and result["in_bed_min"] >= 60:
            found.append((folder, result))
    return found
