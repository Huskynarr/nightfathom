"""Find breathing and movement in the grid of distances."""

from __future__ import annotations

import numpy as np

from nightfathom.camera import UNIT_MM
from nightfathom.storage import runs

WINDOW = 60              # window length for the breathing rate in seconds
MOVE_MM = 15             # a change of this distance within 1 s is movement
MOVE_DM2 = 3             # from this moving area on a second counts as moving
JUMP_MM = 40             # tiles with larger jumps do not count as breathing
MIN_QUALITY = 0.35       # minimum quality of the breathing signal (0-1)
SURE_QUALITY = 0.6       # from here on a breathing signal counts on its own
MIN_REST = 20            # a breathing measurement needs this many seconds without movement


def neighbors(mask, shape):
    """How many of the 8 neighboring tiles are True as well? (mask: ... x tile)"""
    m = np.pad(mask.reshape(-1, *shape).astype(np.int8), ((0, 0), (1, 1), (1, 1)))
    total = sum(np.roll(m, (dr, dc), (1, 2)) for dr in (-1, 0, 1) for dc in (-1, 0, 1)) - m
    return total[:, 1:-1, 1:-1].reshape(mask.shape)


def tile_area(D, fps, shape, field_of_view):
    """(typical distance in mm, covered area in dm²) of every tile."""
    distance = np.array([np.median(k[k > 0]) if (k > 0).any() else 0 for k in D[::fps * 60].T]) * UNIT_MM
    width, height = (2 * np.tan(np.radians(angle / 2)) for angle in field_of_view)
    return distance, (distance / 100) ** 2 * (width / shape[1]) * (height / shape[0])


def moving_area(D, fps, dm2, shape):
    """Moving area in dm² for every second (only connected movement counts)."""
    seconds = len(D) // fps
    B = np.zeros((seconds, D.shape[1]), bool)
    for a in range(1, seconds, 600):
        b = min(a + 600, seconds)
        x = D[(a - 1) * fps:b * fps].astype(np.int32)
        new, old = x[fps:], x[:-fps]
        jump = (np.abs(new - old) > MOVE_MM / UNIT_MM) & (new > 0) & (old > 0)
        B[a:b] = jump.reshape(b - a, fps, -1).any(axis=1)
    if seconds > 600:
        B[:, B.mean(axis=0) > 0.3] = False               # ignore edges that flicker all the time
    parts = (B[i:i + 600] for i in range(0, seconds, 600))
    return np.concatenate([(b & (neighbors(b, shape) >= 3)) @ dm2 for b in parts])


def common_mode(G, tiles):
    """First principal component of the spectra and the (complex) share of every tile in it."""
    u = np.linalg.svd(G[:, tiles], full_matrices=False)[0][:, 0]
    return u, u.conj() @ G


def breathing(x, fps, shape, allowed=True):
    """Look for a common breathing signal in a window (time x tile), only in allowed tiles.

    Returns (breaths/min, quality 0-1, variation of the breath intervals in %, participating tiles).
    """
    n = len(x)
    participating = np.zeros(x.shape[1], bool)
    nothing = (np.nan, 0.0, np.nan, participating)
    if n < MIN_REST * fps:
        return nothing
    valid = (x > 0).mean(axis=0) > 0.95
    if valid.sum() < 9:
        return nothing
    x = x.astype(np.float32) * UNIT_MM
    x = np.where(x > 0, x, np.median(x, axis=0))
    t = np.linspace(-1, 1, n, dtype=np.float32)[:, None]
    x -= x.mean(axis=0)
    x -= t * (t * x).sum(axis=0) / (t * t).sum()         # remove slow drift

    # Spectrum of every tile in the breathing band, relative to its own fast noise
    f = np.fft.rfftfreq(n, 1 / fps)
    F = np.fft.rfft(x * np.hanning(n)[:, None], axis=0)
    noise = np.sqrt((np.abs(F[f >= 1.2]) ** 2).mean(axis=0)) + 1e-6
    G = F[(f >= 0.1) & (f <= 0.55)] / noise
    strength = (np.abs(G) ** 2).max(axis=0)
    chosen = valid & allowed & (np.ptp(x, axis=0) < JUMP_MM) & (strength > 12)     # jump = edge or movement
    if chosen.sum() < 4:
        return nothing

    # Breathing tiles swing much more than the others. If a large blanket moves half of the image, that comparison
    # is missing. Then what counts is what remains after subtracting the common signal
    u, share = common_mode(G, chosen)
    rest = (np.abs(G - np.outer(u, share)) ** 2).max(axis=0)
    follows = np.abs(share) ** 2 * (np.abs(u) ** 2).max() > 8 * np.median(rest[valid])
    if (chosen & follows).sum() > 0.25 * valid.sum():
        chosen &= follows
    else:
        chosen &= strength > 8 * np.median(strength[valid])
    chosen &= neighbors(chosen, shape) >= 3              # no loners
    if chosen.sum() < 4:
        return nothing
    share = common_mode(G, chosen)[1]
    signal = np.fft.irfft(np.fft.rfft(x[:, chosen] / noise[chosen], axis=0) @ share[chosen].conj(), n)

    fine = np.fft.rfftfreq(4096, 1 / fps)
    P = np.abs(np.fft.rfft(signal * np.hanning(n), 4096)) ** 2
    in_band = np.flatnonzero((fine >= 0.1) & (fine <= 0.55))
    i = in_band[np.argmax(P[in_band])]
    if i in (in_band[0], in_band[-1]):                   # only drift, not a real peak
        return nothing
    f0 = fine[i]
    width = 2.1 * fps / n                                # width of a peak for this window length
    near = (np.abs(fine - f0) < width) | (np.abs(fine - 2 * f0) < width)
    quality = P[near].sum() / P[(fine > 0.07) & (fine < 1.2)].sum()

    # Count single breaths: maxima of the signal, filtered around f0 and sampled 4 times finer
    S = np.fft.rfft(signal)
    S[(f < 0.5 * f0) | (f > 1.7 * f0)] = 0
    y = np.fft.irfft(S, 4 * n)
    peaks = np.flatnonzero((y[1:-1] > y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > 0.3 * y.std())) + 1
    intervals = np.diff(peaks) / (4 * fps)
    if len(intervals) < 3:
        return nothing
    participating[chosen] = True
    return 60 / intervals.mean(), quality, 100 * intervals.std() / intervals.mean(), participating


def quietest_part(area):
    """Longest stretch (start, end in seconds) with 1 s distance to any movement."""
    still = np.convolve(area >= MOVE_DM2, np.ones(3), "same") == 0
    return max(runs(still), key=lambda r: r[1] - r[0], default=(0, 0))


def breathing_quality(x, fps, shape, field_of_view, allowed=True):
    """How clearly does someone breathe in this window? 0 = not at all, plausible from MIN_QUALITY on."""
    area = moving_area(x, fps, tile_area(x, fps, shape, field_of_view)[1] * allowed, shape)
    a, b = quietest_part(area)
    return breathing(x[a * fps:b * fps], fps, shape, allowed)[1]
