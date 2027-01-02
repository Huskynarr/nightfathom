"""What is going on right now: the running night leaves a note, so that other windows can show it."""

from __future__ import annotations

import json
import os
import time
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
    return found if found.get("valid_until", 0) > time.time() else None
