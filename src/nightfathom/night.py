"""The automatic night: wait until someone is in bed, record, stop after they got up."""

from __future__ import annotations

import os
import sys
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from nightfathom import status
from nightfathom.breathing import MIN_QUALITY, SURE_QUALITY, WINDOW, breathing_quality
from nightfathom.camera import FIELD_OF_VIEW, FPS, GRID, CameraError, new_camera
from nightfathom.i18n import _
from nightfathom.settings import Settings, target_folder
from nightfathom.storage import BufferFull, Writer

CHECK_S = 30                 # how often to check whether someone breathes
LEAD_S = 15 * 60             # this much of the time before is saved as well (lying down, first restlessness)
STOP_FILE = Path.home() / ".nightfathom-stop"             # when this file appears, the running night ends


def next_time(now: float, clock) -> float:
    """Timestamp of the next moment after now when the clock shows this time."""
    current = datetime.fromtimestamp(now)
    target = datetime.combine(current.date(), clock)
    return (target if target > current else target + timedelta(days=1)).timestamp()


def allowed_tiles(area) -> np.ndarray:
    c0, r0, c1, r1 = area
    mask = np.zeros(GRID, bool)
    mask[r0:r1, c0:c1] = True
    return mask.ravel()


class Watcher:
    """Decides from the running grid whether someone is in bed. Knows neither camera nor files.

    States: "waiting" (only the lead time is kept in memory) and "recording".
    """

    def __init__(self, s: Settings, start: float):
        self.state = "waiting"
        self._paused = False
        self.lead = deque(maxlen=LEAD_S * FPS)
        self.latest_end = next_time(start, s.latest_end)
        day = datetime.fromtimestamp(self.latest_end).date()
        if s.earliest_end > s.latest_end:
            day -= timedelta(days=1)
        self.earliest_end = datetime.combine(day, s.earliest_end).timestamp()
        self._empty_s = s.empty_minutes * 60
        self._allowed = allowed_tiles(s.area)
        self._last_frame = None
        self._window = deque(maxlen=WINDOW * FPS)
        self._qualities = deque(maxlen=5)
        self._last_seen = self._next_check = start

    def frame(self, when: float, grid: np.ndarray) -> str | None:
        """Takes a grid. Returns "start", "pause" (bed empty, night not over yet), "done" or nothing."""
        if when >= self.latest_end:
            return "done"
        if self._last_frame is not None and when - self._last_frame > 3:
            if self.state == "recording":
                self._last_seen += when - self._last_frame  # Keep the observed empty time, exclude the dropout.
            self.lead.clear()
            self._window.clear()
            self._qualities.clear()
        self._last_frame = when
        self._window.append(grid)
        if self.state == "waiting":
            self.lead.append((when, grid))
        if when < self._next_check or len(self._window) < self._window.maxlen:
            return None
        self._next_check = when + CHECK_S

        x = np.stack(self._window).reshape(len(self._window), -1)
        self._qualities.append(breathing_quality(x, FPS, GRID, FIELD_OF_VIEW, self._allowed))
        hits = sum(quality >= MIN_QUALITY for quality in self._qualities)
        if self.state == "waiting":
            if hits >= 3:                                # single hits can be chance
                self.state, self._last_seen = "recording", when
                self._paused = False
                return "start"
            # Allow a full window and two more checks for someone returning just before the cutoff.
            if (self._paused and when >= self.earliest_end + WINDOW + 2 * CHECK_S
                    and len(self._qualities) >= 3 and not hits):
                return "done"
        elif self._qualities[-1] >= SURE_QUALITY or hits >= 2:
            self._last_seen = when
        elif when - self._last_seen >= self._empty_s:
            if when >= self.earliest_end:
                return "done"
            self.state = "waiting"
            self._paused = True
            self.lead.clear()
            self._qualities.clear()
            return "pause"
        return None


def should_stop() -> bool:
    """Was "nightfathom stop" called in another window, or Q pressed in this one?"""
    if STOP_FILE.exists():
        STOP_FILE.unlink()
        return True
    return "q" in _typed().lower()


def _typed() -> str:
    """Keys pressed in this window since the last look."""
    keys = ""
    if sys.platform == "win32":
        import msvcrt
        while msvcrt.kbhit():
            keys += msvcrt.getwch()
        return keys
    import select
    terminal = _terminal()
    while terminal is not None and select.select([terminal], [], [], 0)[0]:
        new = os.read(terminal, 100)
        if not new:
            break
        keys += new.decode(errors="ignore")
    return keys


def _terminal() -> int | None:
    """The terminal this program reads from, if it has one and is in its foreground. Always None in Windows."""
    try:
        terminal = sys.stdin.fileno()
        return terminal if os.isatty(terminal) and os.tcgetpgrp(terminal) == os.getpgrp() else None
    except (AttributeError, OSError, ValueError):        # started without a window, or the input is a file
        return None


@contextmanager
def _keys_without_enter():
    """Linux terminals hand over what is typed only after Enter, unless they are told otherwise."""
    terminal = _terminal()
    if terminal is None:
        yield
        return
    import termios
    import tty
    before = termios.tcgetattr(terminal)
    tty.setcbreak(terminal)
    try:
        yield
    finally:
        termios.tcsetattr(terminal, termios.TCSADRAIN, before)


def record_night(s: Settings, camera=None, say=print, at_once=False, minutes=None):
    """Record one night. Returns the folder of the recording, or None if nobody was in bed.

    at_once: do not wait for breathing, record right away (until Q, stop, minutes or latest_end).
    """
    with _keys_without_enter():
        return _record(s, camera or new_camera(), say, at_once, minutes)


def _record(s, camera, say, at_once, minutes):
    start = camera.now()
    watcher = Watcher(s, start)
    end = start + minutes * 60 if minutes is not None else watcher.latest_end
    if not at_once:
        end = min(end, watcher.latest_end)
    writer, is_open, last_error, next_note, next_try = None, False, None, 0.0, 0.0
    if STOP_FILE.exists():                               # left over from yesterday
        STOP_FILE.unlink()
    if sys.stdin and sys.stdin.isatty():
        say(_("To stop, press Q in this window or run the command stop in another one"))
    try:
        while camera.now() < end:
            if should_stop():
                say(_("Stopped by hand"))
                break
            if time.monotonic() >= next_note:            # real time, also when the simulation runs faster
                next_note = time.monotonic() + 5
                status.note(state="recording" if writer and (at_once or watcher.state == "recording") else "waiting",
                            folder=writer.folder if writer else None)
            if camera.now() < next_try:                  # second by second, so that it still hears "stop"
                camera.sleep(min(1, max(0, end - camera.now())))
                continue
            try:
                if not is_open:
                    camera.open()
                    is_open, last_error = True, None
                    status.note(problem=None)
                    waiting = watcher.state == "waiting" and not at_once
                    say(_("Kinect connected, waiting for breathing in the bed") if waiting else _("Kinect connected"))
                grid = camera.read()
            except CameraError as error:                 # not plugged in, USB dropout: keep trying
                if str(error) != last_error:
                    say(str(error))
                    last_error = str(error)
                    status.note(problem=last_error)
                camera.close()
                is_open = False
                next_try = camera.now() + (5 if writer else 60)
                continue
            if grid is None:
                continue
            when = camera.now()
            if at_once:
                writer = writer or Writer(target_folder(s, say), s.fallback, when, say)
                writer.add(when, grid)
                continue
            event = watcher.frame(when, grid)
            if event == "start":
                since = watcher.lead[0][0]
                writer = writer or Writer(target_folder(s, say), s.fallback, since, say)
                for pair in watcher.lead:
                    writer.add(*pair, lead=True)
                watcher.lead.clear()
                say(_("Someone is in bed, recording since {time}: {folder}", time=f"{datetime.fromtimestamp(since):%H:%M}",
                      folder=writer.folder))
            elif watcher.state == "recording" and writer:
                writer.add(when, grid)
            if event == "pause":
                writer.save()
                say(_("The bed has been empty for {minutes} minutes, waiting", minutes=s.empty_minutes))
            elif event == "done":
                break
    except BufferFull:
        say(_("Recording stopped after 15 minutes of unsaved frames. Check free disk space."))
    except KeyboardInterrupt:
        say(_("Stopped by hand"))
    finally:
        camera.close()
        folder = writer.finish(camera.sleep) if writer else None
    say(_("Recording finished: {folder}", folder=folder) if folder else _("Nobody was in bed, nothing was recorded"))
    return folder
