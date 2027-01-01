"""Write and read nights: parts of 5 minutes, packed without loss, about 15 MB per hour."""

from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

from nightfathom.camera import FIELD_OF_VIEW, FPS, GRID, TILE, UNIT_MM
from nightfathom.i18n import _

PART_SECONDS = 300
# The first prototype wrote German names. Its recordings stay readable.
OLD_NAMES = {"kachel": "tile", "einheit_mm": "unit_mm", "zeilen": "rows", "spalten": "columns",
             "sichtfeld_grad": "field_of_view", "zeit": "time", "unten": "low", "oben": "high"}


def runs(mask) -> list[tuple[int, int]]:
    """Connected stretches of True as (start, end)."""
    k = np.flatnonzero(np.diff(np.r_[0, np.asarray(mask).astype(int), 0]))
    return [(int(a), int(b)) for a, b in zip(k[::2], k[1::2])]


def pack(grids: np.ndarray) -> dict:
    """Differences over time, sorted by tile: compresses well and loses nothing."""
    x = grids.reshape(len(grids), -1).T.astype(np.int32)
    d = np.diff(x, axis=1, prepend=0).astype(np.int16).astype(np.int32)
    zigzag = ((d << 1) ^ (d >> 31)).astype(np.uint16)
    return {"low": (zigzag & 255).astype(np.uint8), "high": (zigzag >> 8).astype(np.uint8)}


def _entry(data, name):
    return next(data[key] for key in data.files if OLD_NAMES.get(key, key) == name)


def unpack(file: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(file) as data:
        zigzag = _entry(data, "low").astype(np.int32) | (_entry(data, "high").astype(np.int32) << 8)
        d = (zigzag >> 1) ^ -(zigzag & 1)
        return _entry(data, "time"), np.cumsum(d, axis=1).astype(np.uint16).T


_inhibitor = None


def keep_awake(on: bool):
    """Keeps the computer from going to sleep while a night is recorded."""
    global _inhibitor
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    elif on and not _inhibitor and shutil.which("systemd-inhibit"):
        # The lock lasts as long as "cat" waits for input. If this program dies, the input ends and so does the lock
        _inhibitor = subprocess.Popen(
            ["systemd-inhibit", "--what=sleep:idle", "--who=Nightfathom", "--why=" + _("The night is being recorded"), "cat"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif not on and _inhibitor:
        _inhibitor.stdin.close()
        _inhibitor.wait(10)
        _inhibitor = None


class Writer:
    """Collects grids and stores a part every 5 minutes. Locked files are tried again later."""

    def __init__(self, target: Path, fallback: Path, start: float, say=print):
        self.folder = Path(target) / f"{datetime.fromtimestamp(start):%Y-%m-%d_%H-%M-%S}"
        self.fallback, self.say = Path(fallback), say
        self._times, self._grids, self._part = [], [], 0
        self._new_folder()

    def _new_folder(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "info.json").write_text(json.dumps({
            "fps": FPS, "tile": TILE, "unit_mm": UNIT_MM, "rows": GRID[0], "columns": GRID[1],
            "field_of_view": list(FIELD_OF_VIEW)}), encoding="utf-8")

    def add(self, time: float, grid: np.ndarray):
        self._times.append(time)
        self._grids.append(grid)
        if len(self._times) >= PART_SECONDS * FPS and len(self._times) % (10 * FPS) == 0:
            self.save()

    def save(self) -> bool:
        if self._times:
            try:
                np.savez_compressed(self.folder / f"part_{self._part:04d}.npz", time=np.array(self._times),
                                    **pack(np.stack(self._grids)))
            except OSError as error:                     # file locked or disk full: keep it and try again later
                self.say(_("Saving postponed ({error})", error=error))
                return False
            self._times.clear()
            self._grids.clear()
            self._part += 1
        return True

    def finish(self, sleep) -> Path:
        for _attempt in range(20):
            if self.save():
                return self.folder
            sleep(1)
        old, self.folder = self.folder, self.fallback / self.folder.name     # the drive is gone: rescue the rest
        self._new_folder()
        self.save()
        self.say(_("{old} is no longer available, the rest is in {new}. Copy the part files into one folder later.",
                   old=old, new=self.folder))
        return self.folder


def load_night(folder: Path, say=print):
    """Put all parts on an even time grid: (start time, values[time, tile], present[time], info)."""
    times = {}
    for file in sorted((*Path(folder).glob("part_*.npz"), *Path(folder).glob("teil_*.npz"))):
        try:
            with np.load(file) as data:
                times[file] = _entry(data, "time")
        except Exception:                                # for example a power cut while writing
            say(_("{file} is damaged and will be skipped.", file=file.name))
    if not times:
        raise SystemExit(_("There are no recordings in {folder} (part_0000.npz ...).", folder=folder))
    info = json.loads((Path(folder) / "info.json").read_text(encoding="utf-8"))
    info = {OLD_NAMES.get(name, name): value for name, value in info.items()}
    fps = info["fps"]
    t0, t1 = min(t[0] for t in times.values()), max(t[-1] for t in times.values())
    n = int(round((t1 - t0) * fps)) + 1
    D = np.zeros((n, info["rows"] * info["columns"]), np.uint16)
    present = np.zeros(n, bool)
    for file in times:
        time, values = unpack(file)
        place = np.clip(np.round((time - t0) * fps).astype(int), 0, n - 1)
        D[place], present[place] = values, True
    # Bridge gaps of up to 3 s (for example while saving) in a straight line, longer ones stay 0 (= no data)
    for a, b in runs(~present):
        if a > 0 and b < n and b - a <= 3 * fps:
            before, after = D[a - 1].astype(float), D[b].astype(float)
            share = np.arange(1, b - a + 1)[:, None] / (b - a + 1)
            D[a:b] = np.where((before > 0) & (after > 0), before + share * (after - before), 0).round()
            present[a:b] = True
    return t0, D, present, info
