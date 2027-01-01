"""Simulated Kinect above a bed: for trying things out without a camera and for the tests.

Plays a script in time lapse: lying down, breathing with a changing rhythm, dream phases with irregular breathing,
breathing pauses, turns, twitches, getting up. Times in the script are minutes since the start of the camera.
"""

from __future__ import annotations

import time
from datetime import datetime

import numpy as np

from nightfathom.camera import FPS, GRID, TILE, UNIT_MM, CameraError

ROW, COLUMN = np.mgrid[0:GRID[0], 0:GRID[1]].astype(float) * 8 + 4
CORNERS = ((COLUMN - 160) / 175) ** 2 + ((ROW - 144) / 165) ** 2 > 1
BLOCK = 60 * FPS


class SimKinect:
    def __init__(self, start: float, in_bed=((15, 475),), dreams=((105, 120), (195, 215), (285, 310), (375, 405)),
                 pauses=(), outages=(), turn_every=(20, 60), lift=4.0, rate=15.0, seed=1):
        self.start, self.in_bed, self.outages, self.lift = start, in_bed, outages, lift
        self.pauses = [(60 * minute, duration) for minute, duration in pauses]
        self._random = np.random.default_rng(seed)
        self._t, self._is_open, self._block = 0.0, False, (-1, None)
        self._plan_breaths(dreams, rate)
        self._plan_movements(*turn_every)

    # ------------------------------------------------------------- camera
    def now(self):
        return self.start + self._t

    def sleep(self, seconds):
        self._t += seconds

    def _disturbed(self):
        return any(60 * a <= self._t < 60 * b for a, b in self.outages)

    def open(self):
        if self._disturbed():
            raise CameraError("simulated: the Kinect does not start")
        self._is_open = True

    def read(self):
        assert self._is_open, "the camera is not open"
        self._t += 1 / FPS
        if self._disturbed():
            raise CameraError("simulated: lost the connection")
        number = int(round(self._t * FPS))
        if number // BLOCK != self._block[0]:
            self._block = (number // BLOCK, self._frames(number // BLOCK * BLOCK))
        return self._block[1][number % BLOCK]

    def depth_image(self):
        """In mm and with 320 x 288 pixels like the real one (for the preview)."""
        return np.kron(np.round(self.read() * UNIT_MM).astype(np.uint16), np.ones((TILE, TILE), np.uint16))

    def close(self):
        self._is_open = False

    # ------------------------------------------------------------- script
    def _plan_breaths(self, dreams, rate):
        """Breaths with start, length and depth. A pause is a long breath of depth 0."""
        end = 60 * max(b for _a, b in self.in_bed) + 600
        ahead = sorted(self.pauses)
        t, breaths = 0.0, []
        while t < end:
            if ahead and t >= ahead[0][0]:
                breaths.append((t, ahead.pop(0)[1], 0.0))
            else:
                dreaming = any(60 * a <= t < 60 * b for a, b in dreams)
                rhythm = rate + 1.5 * np.sin(2 * np.pi * t / 5400)
                scatter = (0.22 if dreaming else 0.05) * self._random.standard_normal()
                breaths.append((t, 60 / rhythm * max(0.45, 1 + scatter), 1 + 0.1 * self._random.standard_normal()))
            t += breaths[-1][1]
        self._begin, self._length, self._depth = np.array(breaths).T

    def _breath(self, t):
        i = np.clip(np.searchsorted(self._begin, t, side="right") - 1, 0, None)
        phase = 2 * np.pi * (t - self._begin[i]) / self._length[i]
        return self._depth[i] * (0.5 * (1 - np.cos(phase)) + 0.12 * np.sin(2 * phase))

    def _plan_movements(self, shortest, longest):
        """Turns (intervals in minutes), twitches in between, plus lying down and getting up."""
        z, self.turns, self.twitches = self._random, [], []
        quiet = lambda t: not any(p - 90 < t < p + 90 for p, _duration in self.pauses)
        for a, b in self.in_bed:
            t = 60 * a
            self.turns.append((t, 12.0))
            while True:
                t += 60 * z.uniform(shortest, longest)
                if t > 60 * b - 300:
                    break
                if quiet(t):
                    self.turns.append((t, z.uniform(5, 12)))
            self.turns.append((60 * b, 10.0))
            self.twitches += [t for t in z.uniform(60 * a + 120, 60 * b - 120, int((b - a) / 12)) if quiet(t)]
        self._postures = [self._posture(any(60 * a <= t < 60 * b - 5 for a, b in self.in_bed)) for t, _duration in self.turns]
        self._empty = self._posture(False)

    def _posture(self, occupied):
        """(height of the surface above the mattress in mm, share of the breathing lift) for every tile."""
        z = self._random
        folds = sum(z.uniform(3, 10) * np.sin(COLUMN * z.uniform(-.1, .1) + ROW * z.uniform(-.1, .1) + z.uniform(0, 6))
                    for _fold in range(4))
        if not occupied:
            return 15 + 0.5 * folds, np.zeros(GRID)
        cx, cy, angle = 160 + z.uniform(-20, 20), 150 + z.uniform(-8, 8), z.uniform(-.25, .25)
        c, s = np.cos(angle), np.sin(angle)
        u, v = (COLUMN - cx) * c + (ROW - cy) * s, -(COLUMN - cx) * s + (ROW - cy) * c
        bump = lambda v0, a, b: np.exp(-((u / a) ** 2 + ((v - v0) / b) ** 2) ** 2)
        height = np.maximum(np.maximum(210 * bump(-20, 34, 46), 130 * bump(55, 28, 62)), 190 * bump(-88, 16, 19))
        breathes = np.exp(-((u / 32) ** 2 + ((v + 25) / 34) ** 2)) + 0.6 * np.exp(-((u / 30) ** 2 + ((v - 12) / 28) ** 2))
        return 0.8 * height + 20 + folds, np.minimum(breathes, 1)

    # ------------------------------------------------------------- frames
    def _frames(self, first):
        z, t = self._random, (first + np.arange(BLOCK)) / FPS
        height, share = np.empty((BLOCK, *GRID)), np.empty((BLOCK, *GRID))
        current = np.searchsorted([start for start, _duration in self.turns], t, side="right") - 1
        for i in np.unique(current):
            height[current == i], share[current == i] = self._postures[i] if i >= 0 else self._empty
        for i, (start, duration) in enumerate(self.turns):        # fade from the old posture to the new one
            for j in np.flatnonzero((t >= start) & (t < start + duration)):
                old, new, f = self._postures[i - 1] if i else self._empty, self._postures[i], (t[j] - start) / duration
                wobble = 30 * np.sin(7 * t[j]) * (np.maximum(old[0], new[0]) > 60)
                height[j] = (1 - f) * old[0] + f * new[0] + wobble
                share[j] = (1 - f) * old[1] + f * new[1]
        for start in self.twitches:
            for j in np.flatnonzero((t >= start) & (t < start + 2)):
                height[j] += 60 * np.sin(np.pi * (t[j] - start) / 2) * np.exp(-((COLUMN - 190) / 20) ** 2 - ((ROW - 215) / 20) ** 2)
        distance = 2000 + 1.1 * (ROW - 144) - height - self.lift * share * self._breath(t)[:, None, None]
        distance += 4 * np.exp(-t / 1500)[:, None, None]          # the camera warms up
        distance += 0.25 * z.standard_normal(distance.shape)
        values = np.rint(distance / UNIT_MM).astype(np.uint16)
        values[:, CORNERS] = 0
        return values


class LiveKinect(SimKinect):
    """The same in real time: somebody already lies in bed."""

    def __init__(self, start: float, **script):
        super().__init__(start, **{"in_bed": ((-60, 480),), **script})
        self._began = time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)
        super().sleep(seconds)

    def read(self):
        time.sleep(max(0.0, self._began + self._t + 1 / FPS - time.monotonic()))
        return super().read()


def simulated(kind: str):
    """For the variable NIGHTFATHOM_CAMERA: "simulated" plays a short night in time lapse, "live" runs in real time."""
    if kind == "live":
        return LiveKinect(time.time())
    early = datetime.now().replace(hour=3, minute=30, second=0, microsecond=0)
    return SimKinect(early.timestamp(), in_bed=((10, 130),), dreams=((60, 75),), pauses=((90, 13),), turn_every=(4, 14))
