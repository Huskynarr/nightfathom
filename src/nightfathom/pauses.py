"""Breathing pauses: moments in calm sleep when the blanket stops rising.

For every moment the breathing tiles of the 30 seconds before are fixed and then followed unchanged. That way a turn
does not look like a pause, and a pause does not change its own yardstick. Only the movement of the blanket is measured,
not the air flow. Shallower breaths are left out on purpose: their number depends too much on where the line is drawn.
"""

from __future__ import annotations

import numpy as np

from nightfathom.breathing import MIN_QUALITY, breathing
from nightfathom.camera import UNIT_MM
from nightfathom.storage import runs

PAUSE_S = 10             # a pause counts from this length on
STEP, BEFORE, AFTER = 10, 28, 32                         # seconds
STILL = 0.2              # at most this share of the usual lift counts as still
CALM_DM2 = 1.5           # stricter than in the nightly statistics: small twitches already disturb here


def _smooth(y):
    return np.convolve(np.pad(y, 2, "edge"), np.ones(5) / 5, "valid")


def _span(y, width):
    """Largest minus smallest value in every window of this width."""
    window = np.lib.stride_tricks.sliding_window_view(y, width)
    return window.max(axis=-1) - window.min(axis=-1)


def _breaths(y, height):
    """Peaks with a drop of at least height before and after them."""
    peaks, rising, low, high, where = [], False, y[0], y[0], 0
    for i, value in enumerate(y):
        if rising:
            if value > high:
                high, where = value, i
            elif value < high - height:
                peaks.append(where)
                rising, low = False, value
        elif value < low:
            low = value
        elif value > low + height:
            rising, high, where = True, value, i
    return np.array(peaks, int)


def _follow(D, fps, shape, allowed, a, t, b):
    """Breathing curve (mm, rising blanket = positive) with the tiles that breathed before t. None without clear breathing."""
    r0 = max(a, t - BEFORE)
    _rate, quality, _variation, tiles = breathing(D[r0 * fps:t * fps], fps, shape, allowed)
    if quality < MIN_QUALITY:
        return None
    X = D[r0 * fps:min(b, t + AFTER) * fps][:, tiles].astype(np.float32) * UNIT_MM
    X = X[:, (X > 0).all(axis=0)]
    if X.shape[1] < 4:
        return None
    n0 = (t - r0) * fps
    X -= np.median(X[:n0], axis=0)
    lift = np.percentile(X[:n0], 90, axis=0) - np.percentile(X[:n0], 10, axis=0)
    X = X[:, np.argsort(lift)[-16:]]                     # only the clearest tiles
    weight = np.linalg.svd(X[:n0] - X[:n0].mean(axis=0), full_matrices=False)[2][0]
    if weight.sum() < 0:
        weight *= -1
    return r0, n0, _smooth(-(X @ weight) / np.abs(weight).sum())


def _still(y, n0, fps, at_edge):
    """Still stretches in a breathing curve: (start in s, duration in s)."""
    lift = np.median(_span(y[:n0], 5 * fps))
    if lift < 0.5:
        return
    for i, last in runs(_span(y, 3 * fps) < 0.25 * lift):
        end = last - 1 + 3 * fps  # last is exclusive, so the final window starts at last - 1
        before, after = y[max(0, i - 16 * fps):i], y[end:end + 16 * fps]
        if len(before) < 10 * fps:
            continue
        lift_before = np.median(_span(before, 5 * fps))
        inside = np.median(_span(y[i:end], 3 * fps))
        if inside > STILL * lift_before or len(_breaths(before, 0.4 * lift_before)) < 3:
            continue                                     # no breaths before: just a movement fading out
        if len(after) >= 8 * fps:
            if inside > 1.5 * STILL * np.median(_span(after, 5 * fps)):
                continue                                 # just as small afterwards: shallow breathing, not a pause
        elif not (at_edge and end >= len(y) - 2 * fps):
            continue                                     # the end is not visible, the next window decides
        yield i / fps, (end - i) / fps


def find_pauses(D, fps, shape, allowed, area, at_least=PAUSE_S):
    """Pauses as [(start in seconds, duration in seconds), ...]. area: moving area per second in dm²."""
    found = []
    calm = np.convolve(area >= CALM_DM2, np.ones(3), "same") == 0
    for a, b in runs(calm):
        for t in sorted({*range(a + 20, b, STEP), b} if b - a >= 24 else ()):
            curve = _follow(D, fps, shape, allowed, a, t, b)
            if curve:
                r0, n0, y = curve
                found += [(r0 + start, duration)
                          for start, duration in _still(y, n0, fps, at_edge=r0 + len(y) // fps >= b)]
    pauses = []                                          # the same moment shows up in several windows
    for start, duration in sorted(found):
        if pauses and start < pauses[-1][0] + pauses[-1][1]:
            if duration > pauses[-1][1]:
                pauses[-1] = (start, duration)
        else:
            pauses.append((start, duration))
    return [(float(start), float(duration)) for start, duration in pauses if duration >= at_least]
