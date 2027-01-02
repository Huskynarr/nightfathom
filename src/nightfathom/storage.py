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
MAX_BUFFER_SECONDS = 900
# The first prototype wrote German names. Its recordings stay readable.
OLD_NAMES = {"kachel": "tile", "einheit_mm": "unit_mm", "zeilen": "rows", "spalten": "columns",
             "sichtfeld_grad": "field_of_view", "zeit": "time", "unten": "low", "oben": "high"}


def runs(mask) -> list[tuple[int, int]]:
    """Connected stretches of True as (start, end)."""
    k = np.flatnonzero(np.diff(np.r_[0, np.asarray(mask).astype(int), 0]))
    return [(int(a), int(b)) for a, b in zip(k[::2], k[1::2])]


def pack(grids: np.ndarray) -> dict:
    """Differences over time, sorted by tile: compresses well and loses nothing."""
    # Differences wrap at 16 bits, just like the cumulative sum in unpack.
    x = grids.reshape(len(grids), -1).T.astype(np.int16, copy=False)
    d = np.empty_like(x)
    d[:, 0] = x[:, 0]
    np.subtract(x[:, 1:], x[:, :-1], out=d[:, 1:])
    zigzag = ((d << 1) ^ (d >> 15)).view(np.uint16)
    return {"low": (zigzag & 255).astype(np.uint8), "high": (zigzag >> 8).astype(np.uint8)}


def _entry(data, name):
    for key in data.files:
        if OLD_NAMES.get(key, key) == name:
            return data[key]
    raise KeyError(name)


def unpack(file: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(file) as data:
        low, high = _entry(data, "low"), _entry(data, "high")
        if low.ndim != 2 or low.shape != high.shape:
            raise ValueError("Invalid packed grids")
        zigzag = low.astype(np.int32) | (high.astype(np.int32) << 8)
        d = (zigzag >> 1) ^ -(zigzag & 1)
        return _entry(data, "time"), np.cumsum(d, axis=1, dtype=np.uint16).T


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


class BufferFull(Exception):
    """Stop taking frames and give the buffered data a final chance to save."""


class Writer:
    """Collects grids and stores a part every 5 minutes. Locked files are tried again later."""

    def __init__(self, target: Path, fallback: Path, start: float, say=print):
        self.folder = Path(target) / f"{datetime.fromtimestamp(start):%Y-%m-%d_%H-%M-%S}"
        self.fallback, self.say = Path(fallback), say
        self._times, self._grids, self._part = [], [], 0
        self._failures = 0
        self._lead_frames = 0
        self._last_saved = None
        self._rescue_folder = None
        self._original = None
        self._saved_frames = 0
        try:
            self._new_folder()
        except OSError:
            if self.folder.parent == self.fallback:
                raise
            self.say(_("{folder} is not available, using {fallback} instead.", folder=target, fallback=fallback))
            self.folder = self.fallback / (self.folder.name + "_recovered")
            self._new_folder()

    def _new_folder(self):
        self.folder.parent.mkdir(parents=True, exist_ok=True)
        base = self.folder
        suffix = 1
        while True:
            try:
                self.folder.mkdir()
                break
            except FileExistsError:
                if not self.folder.exists():
                    raise
                suffix += 1
                self.folder = base.with_name(f"{base.name}_{suffix:03d}")
        info = self.folder / "info.json"
        try:
            info.write_text(json.dumps({
                "fps": FPS, "tile": TILE, "unit_mm": UNIT_MM, "rows": GRID[0], "columns": GRID[1],
                "field_of_view": list(FIELD_OF_VIEW)}), encoding="utf-8")
        except OSError:
            info.unlink(missing_ok=True)
            self.folder.rmdir()
            raise

    def add(self, time: float, grid: np.ndarray, *, lead=False):
        # Each lead is replayed in a burst. Do not retry a locked file dozens
        # of times or spend the live buffer allowance before the next camera frame.
        if lead:
            self._lead_frames += 1
        self._times.append(time)
        self._grids.append(grid)
        due = len(self._times) >= PART_SECONDS * FPS and len(self._times) % (10 * FPS) == 0
        if due and not (lead and self._failures):
            if not self.save() and self._failures >= 3 and self.folder.parent != self.fallback:
                try:
                    self._rescue()
                except OSError as error:
                    self.say(_("Saving postponed ({error})", error=error))

        # Reserve at most one extra buffer for lead frames, even across repeated pauses.
        limit = MAX_BUFFER_SECONDS * FPS
        if len(self._times) >= limit + min(self._lead_frames, limit):
            raise BufferFull

    def save(self, *, final=False) -> bool:
        if self._times:
            part = self.folder / f"part_{self._part:04d}.npz"
            pending = part.with_name(f".{part.name}")
            try:
                np.savez_compressed(pending, time=np.array(self._times), **pack(np.stack(self._grids)))
                pending.replace(part)
            except OSError as error:                     # file locked or disk full: keep it and try again later
                try:
                    pending.unlink(missing_ok=True)
                except OSError:
                    pass
                self._failures += 1
                if final:
                    raise
                self.say(_("Saving postponed ({error})", error=error))
                return False
            self._last_saved = self.folder
            self._failures = 0
            self._saved_frames += len(self._times)
            self._lead_frames = 0
            self._times.clear()
            self._grids.clear()
            self._part += 1
        return True

    def _rescue(self):
        old = self.folder
        saved = self._saved_frames
        try:
            if self._rescue_folder is None:
                self.folder = self.fallback / (old.name + "_recovered")
                self._new_folder()
                self._rescue_folder = self.folder
            else:
                self.folder = self._rescue_folder
            self.save(final=True)
        except OSError:
            self.folder = old
            raise
        if saved >= 90 * FPS:
            self._original = old
        self._saved_frames -= saved
        self.say(_("{old} is no longer available, the rest is in {new}. Copy the part files into one folder later.",
                   old=old, new=self.folder))

    def _report_folder(self):
        if self._original and self._saved_frames < 90 * FPS and self._original.is_dir():
            self.say(_("The recovered part is too short. Reporting the original folder only."))
            return self._original
        return self.folder

    def finish(self, sleep) -> Path:
        for _attempt in range(20):
            if self.save():
                return self._report_folder()
            sleep(1)
        try:
            if self.folder.parent == self.fallback:
                self.save(final=True)
            else:
                self._rescue()
        except OSError as error:
            if self._last_saved is None:
                raise
            self.say(_("The last part could not be saved ({error}). The report covers only saved data.", error=error))
        return self._report_folder()


def short_recovery(folder: Path) -> bool:
    """A split-off tail can be saved but too short for a separate report."""
    parts = list(folder.glob("part_*.npz"))
    if not parts or (folder / "part_0000.npz").exists():
        return False
    try:
        first, last = float("inf"), float("-inf")
        for part in parts:
            with np.load(part) as data:
                times = _entry(data, "time")
                first, last = min(first, times.min()), max(last, times.max())
        return round((last - first) * FPS) + 1 < 90 * FPS
    except Exception:
        return False  # Let load_night diagnose damaged parts.


def load_night(folder: Path, say=print):
    """Put all parts on an even time grid: (start time, values[time, tile], present[time], info)."""
    times = {}
    for file in sorted((*Path(folder).glob("part_*.npz"), *Path(folder).glob("teil_*.npz"))):
        try:
            with np.load(file) as data:
                time = _entry(data, "time")
                if time.ndim != 1 or not time.size or time.dtype.kind not in "iuf" or not np.isfinite(time).all():
                    raise ValueError("Invalid timestamps")
                times[file] = time.astype(float)
        except Exception:  # Archive decoders raise several different errors for truncated data.
            say(_("{file} is damaged and will be skipped.", file=file.name))
    if not times:
        raise SystemExit(_("There are no recordings in {folder} (part_0000.npz ...).", folder=folder))
    info = json.loads((Path(folder) / "info.json").read_text(encoding="utf-8"))
    info = {OLD_NAMES.get(name, name): value for name, value in info.items()}
    fps = info["fps"]
    t0, t1 = min(t.min() for t in times.values()), max(t.max() for t in times.values())
    # Reject implausible gaps before allocating a grid for the full interval.
    if t1 - t0 > 26 * 3600 and (t1 - t0) * fps > 2 * sum(map(len, times.values())):
        raise SystemExit(_("Check the recording times in {folder}. They span more than 26 hours.", folder=folder))
    n = int(round((t1 - t0) * fps)) + 1
    D = np.zeros((n, info["rows"] * info["columns"]), np.uint16)
    present = np.zeros(n, bool)
    for file in times:
        try:
            time, values = unpack(file)
            if values.shape != (len(time), D.shape[1]):
                raise ValueError("Invalid part dimensions")
        except Exception:  # The timestamps can be intact even when the grids are damaged.
            say(_("{file} is damaged and will be skipped.", file=file.name))
            continue
        place = np.clip(np.round((time - t0) * fps).astype(int), 0, n - 1)
        D[place], present[place] = values, True
    if not present.any():
        raise SystemExit(_("There are no recordings in {folder} (part_0000.npz ...).", folder=folder))
    first = int(present.argmax())
    end = n - int(present[::-1].argmax())
    t0 += first / fps
    D, present, n = D[first:end], present[first:end], end - first
    # Bridge gaps of up to 3 s (for example while saving) in a straight line, longer ones stay 0 (= no data)
    for a, b in runs(~present):
        if a > 0 and b < n and b - a <= 3 * fps:
            before, after = D[a - 1].astype(float), D[b].astype(float)
            share = np.arange(1, b - a + 1)[:, None] / (b - a + 1)
            D[a:b] = np.where((before > 0) & (after > 0), before + share * (after - before), 0).round()
            present[a:b] = True
    return t0, D, present, info
