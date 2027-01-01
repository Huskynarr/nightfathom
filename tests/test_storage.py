import json
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from nightfathom import storage
from nightfathom.camera import FPS, GRID
from nightfathom.storage import Writer, load_night, pack, unpack


def grids(n, seed=0):
    """Values that look like breathing, and a few extremes."""
    z = np.random.default_rng(seed)
    x = (18000 + 60 * np.sin(np.arange(n) / 4)[:, None, None] + z.normal(0, 5, (n, *GRID))).astype(np.uint16)
    x[:, 0, 0], x[::7, 5, 5], x[::11, 6, 6] = 0, 0, 65535
    return x


def write(writer, x, start=1000.0, skip=()):
    for i, grid in enumerate(x):
        if i not in skip:
            writer.add(start + i / FPS, grid)


def test_packing_loses_nothing(tmp_path):
    x, time = grids(200), np.arange(200) / FPS
    np.savez_compressed(tmp_path / "part.npz", time=time, **pack(x))
    time2, x2 = unpack(tmp_path / "part.npz")
    assert (x2 == x.reshape(200, -1)).all() and (time2 == time).all()


def test_gaps_and_damaged_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "PART_SECONDS", 20)
    x, messages = grids(1000), []
    writer = Writer(tmp_path, tmp_path, 1000.0)
    write(writer, x, skip={*range(40, 50), *range(300, 400)})               # 2 s and 20 s are missing
    folder = writer.finish(lambda _s: None)
    sorted(folder.glob("part_*.npz"))[-1].write_bytes(b"power cut")
    t0, D, present, info = load_night(folder, messages.append)
    assert t0 == 1000.0 and info["fps"] == FPS and "damaged" in messages[0]
    assert present[:300].all() and not present[300:400].any() and not D[300:400].any()
    assert abs(int(D[45, 700]) - 18000) < 100                               # short gap: bridged
    assert (D[50:300] == x.reshape(1000, -1)[50:300]).all()


def test_recordings_of_the_first_prototype(tmp_path):
    """They have German names inside."""
    x = grids(200)
    packed = pack(x)
    np.savez_compressed(tmp_path / "teil_0000.npz", zeit=1000 + np.arange(200) / FPS, unten=packed["low"], oben=packed["high"])
    (tmp_path / "info.json").write_text(json.dumps({
        "fps": FPS, "kachel": 8, "einheit_mm": 0.1, "zeilen": 36, "spalten": 40, "sichtfeld_grad": [75, 65]}))
    _t0, D, _present, info = load_night(tmp_path)
    assert (D == x.reshape(200, -1)).all() and info["rows"] == 36 and info["field_of_view"] == [75, 65]


def test_locked_file_is_tried_again(tmp_path, monkeypatch):
    real, attempts = np.savez_compressed, []

    def stuck(*a, **k):
        attempts.append(a[0])
        if len(attempts) <= 2:
            raise PermissionError("used by another process")
        real(*a, **k)

    monkeypatch.setattr(np, "savez_compressed", stuck)
    writer = Writer(tmp_path / "a", tmp_path / "b", 1000.0, lambda _text: None)
    write(writer, grids(100))
    folder = writer.finish(lambda _s: None)
    assert folder.parent == tmp_path / "a" and load_night(folder)[1].shape[0] == 100


def test_lost_drive_rescues_the_rest(tmp_path, monkeypatch):
    real, messages = np.savez_compressed, []

    def gone(file, **k):
        if "ssd" in str(file):
            raise OSError("The device is not ready")
        real(file, **k)

    monkeypatch.setattr(np, "savez_compressed", gone)
    writer = Writer(tmp_path / "ssd", tmp_path / "fallback", 1000.0, messages.append)
    write(writer, grids(50))
    folder = writer.finish(lambda _s: None)
    assert folder.parent == tmp_path / "fallback" and load_night(folder)[1].shape[0] == 50
    assert any("no longer available" in text for text in messages)


def test_empty_folder(tmp_path):
    with pytest.raises(SystemExit, match="no recordings"):
        load_night(tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has its own way")
def test_keep_awake_in_linux(tmp_path, monkeypatch):
    """A stand-in for systemd-inhibit: runs the command that is behind the options, like the real one."""
    program = tmp_path / "systemd-inhibit"
    program.write_text('#!/bin/sh\necho "$1" > "$0.log"\nwhile [ "${1#--}" != "$1" ]; do shift; done\n"$@"\necho done >> "$0.log"\n')
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    storage.keep_awake(True)
    first = storage._inhibitor
    storage.keep_awake(True)                                                # only once
    assert storage._inhibitor is first and first.poll() is None
    storage.keep_awake(False)
    assert first.poll() == 0 and storage._inhibitor is None
    assert (tmp_path / "systemd-inhibit.log").read_text() == "--what=sleep:idle\ndone\n"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has its own way")
def test_lock_ends_with_the_program(tmp_path):
    """Even if the program is killed, the computer may sleep again."""
    program = tmp_path / "systemd-inhibit"
    program.write_text('#!/bin/sh\nshift 3\n"$@"\necho done > "$0.log"\n')
    program.chmod(0o755)
    code = "import os, time; from nightfathom.storage import keep_awake; keep_awake(True); time.sleep(0.5); os.kill(os.getpid(), 9)"
    subprocess.run([sys.executable, "-c", code], env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"})
    for _wait in range(50):
        if (tmp_path / "systemd-inhibit.log").exists():
            break
        time.sleep(0.1)
    assert (tmp_path / "systemd-inhibit.log").read_text() == "done\n"
