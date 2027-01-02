"""What is going on right now: the running night leaves a note, so that other windows can show it."""

from __future__ import annotations

import json
import math
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

FILE = Path.home() / ".nightfathom-status"
_current = {}


def note(valid_s=180, **news):
    """Renew the note. news: state ("waiting", "recording" or "analyzing"), since, folder, message, and problem while the camera fails.

    After valid_s without a new one it does not count any more, for example after a power cut."""
    _current.update(news)
    _current["valid_until"] = time.time() + valid_s
    draft = FILE.with_name(FILE.name + "-new")
    try:
        draft.write_text(json.dumps(_current, default=str), encoding="utf-8")
        os.replace(draft, FILE)                          # never half written
    except OSError:                                      # somebody is reading it at this moment: next time
        pass


def running_here() -> bool:
    """Does the running night belong to this process?"""
    return bool(_current)


def clear():
    _current.clear()
    FILE.unlink(missing_ok=True)


def read() -> dict | None:
    """The note of the running night, or None if none is running."""
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict) or found.get("state") not in ("waiting", "recording", "analyzing"):
        return None
    try:
        until = float(found["valid_until"])
        if "since" in found:
            datetime.fromisoformat(found["since"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return found if math.isfinite(until) and until > time.time() else None


@contextmanager
def exclusive():
    """The OS releases this lock even when recording is interrupted by a crash."""
    with FILE.with_suffix(".lock").open("a+b") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        except PermissionError:
            if sys.platform != "win32":
                raise
            yield False
        else:
            yield True
