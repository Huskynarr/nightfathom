"""Shrinking, breathing and pauses on frames with known content."""

import numpy as np
import pytest

from nightfathom.breathing import MIN_QUALITY, SURE_QUALITY, breathing, breathing_quality, moving_area, tile_area
from nightfathom.camera import FIELD_OF_VIEW, FPS, GRID, shrink
from nightfathom.night import allowed_tiles
from nightfathom.pauses import find_pauses
from nightfathom.settings import WHOLE_IMAGE
from nightfathom.simulation import SimKinect


def film(minutes, start=0, **script):
    camera = SimKinect(0, **script)
    camera.open()
    camera.sleep(60 * start)
    return np.stack([camera.read() for _frame in range(int(minutes * 60 * FPS))]).reshape(-1, GRID[0] * GRID[1])


def test_shrink():
    image = np.full((288, 320), 1800, np.uint16)
    image[:8, :8] = 0                                                       # completely invalid
    image[:8, 8:16] = np.where(np.arange(64).reshape(8, 8) < 40, 0, 1800)   # too few valid pixels
    image[:8, 16:20], image[:8, 20:24] = 1801, 1802                         # mean between two steps
    image[:8, 24:32] = np.where(np.arange(64).reshape(8, 8) < 10, 3000, 1800)     # edge: outliers do not count
    grid = shrink(image)
    assert grid.shape == GRID and grid.dtype == np.uint16
    assert list(grid[0, :5]) == [0, 0, 18015, 18000, 18000]


@pytest.mark.parametrize("rate", [9.0, 15.0, 24.0])
def test_breathing_rate(rate):
    x = film(1, start=30, in_bed=((0, 60),), dreams=(), rate=rate, seed=7)
    measured, quality, variation, tiles = breathing(x, FPS, GRID)
    assert measured == pytest.approx(rate, abs=1.6) and quality > SURE_QUALITY
    assert variation < 12 and tiles.sum() >= 9


def test_empty_bed_does_not_breathe():
    x = film(5, start=10, in_bed=((60, 70),))
    qualities = [breathing_quality(x[i:i + 60 * FPS], FPS, GRID, FIELD_OF_VIEW) for i in range(0, len(x), 60 * FPS)]
    assert max(qualities) < MIN_QUALITY


def test_pauses():
    x = film(20, start=20, in_bed=((0, 60),), dreams=(), pauses=((24, 12), (30, 7), (35, 20)), seed=5)
    area = moving_area(x, FPS, tile_area(x, FPS, GRID, FIELD_OF_VIEW)[1], GRID)
    pauses = find_pauses(x, FPS, GRID, allowed_tiles(WHOLE_IMAGE), area)
    assert [round((20 * 60 + start) / 60) for start, _duration in pauses] == [24, 35]      # 7 s are too short
    assert [duration for _start, duration in pauses] == pytest.approx([12, 20], abs=3)


def test_pause_stays_within_the_measured_samples():
    from nightfathom.pauses import _still

    signal = np.r_[np.sin(np.arange(20 * FPS) * 2 * np.pi / (3 * FPS)), np.zeros(10 * FPS)]
    [(start, duration)] = _still(signal, 20 * FPS, FPS, at_edge=True)
    assert start + duration == pytest.approx(len(signal) / FPS)
