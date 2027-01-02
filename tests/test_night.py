import os
import sys
import time as time_module
from datetime import datetime, time

import numpy as np
import pytest

from conftest import at
from nightfathom import night, status
from nightfathom.night import next_time, record_night
from nightfathom.settings import Settings
from nightfathom.simulation import SimKinect
from nightfathom.storage import load_night


def test_next_time():
    assert next_time(at("23:00"), time(5)) == at("05:00", 16)
    assert next_time(at("03:00"), time(5)) == at("05:00")


def test_nobody_there(s):
    messages = []
    camera = SimKinect(at("11:00"), in_bed=((500, 510),))
    assert record_night(s, camera, messages.append) is None
    assert not s.folder.exists() and "Nobody" in messages[-1]
    assert camera.now() == pytest.approx(at("12:00"), abs=1, rel=0)                # noon is the latest end


def test_whole_night(recorded):
    """Starts with lead time, one folder despite a bathroom break and a USB dropout, ends on its own."""
    _s, folder, messages = recorded
    t0, D, present, _info = load_night(folder)
    start, end = datetime.fromtimestamp(t0), datetime.fromtimestamp(t0 + len(D) / 5)
    assert f"{start:%H:%M}" < "03:50" and "06:15" < f"{end:%H:%M}" < "06:27"
    assert [text.split(",")[0].split(": /")[0].split(": C")[0].split(": Z")[0] for text in messages[:-1]] == [
        "Kinect connected", "Someone is in bed", "simulated: lost the connection", "simulated: the Kinect does not start",
        "Kinect connected"]
    assert messages[-1].startswith("Recording finished")
    assert len(list(folder.parent.glob("20*"))) == 1 and 20 < (~present).sum() / 5 < 60


def test_camera_plugged_in_later(s):
    messages, problems = [], []

    class Watched(SimKinect):
        def read(self):
            problems.append(status.read()["problem"])
            return super().read()

        def sleep(self, seconds):
            problems.append(status.read()["problem"])
            super().sleep(seconds)

    record_night(s, Watched(at("10:30"), in_bed=((500, 510),), outages=((0, 45),)), messages.append)
    assert messages[:2] == ["simulated: the Kinect does not start", "Kinect connected, waiting for breathing in the bed"]
    assert problems[0] == messages[0] and problems[-1] is None              # the window shows it


def test_stop_while_the_camera_is_missing(s):
    camera = SimKinect(at("10:30"), outages=((0, 45),))
    camera.sleep = lambda seconds: (night.STOP_FILE.write_text(""), SimKinect.sleep(camera, seconds))
    assert record_night(s, camera, lambda _text: None) is None and camera.now() < at("10:31")


def test_long_absence_is_only_a_pause(tmp_path):
    """Half an hour out of bed at night: same night, same folder."""
    s = Settings(folder=tmp_path / "ssd", earliest_end=time(5), empty_minutes=10)
    messages = []
    folder = record_night(s, SimKinect(at("03:20"), in_bed=((8, 30), (60, 110)), dreams=()), messages.append)
    assert [text[:14] for text in messages].count("Someone is in ") == 2
    assert any("has been empty for 10 minutes" in text for text in messages) and len(list(s.folder.iterdir())) == 1
    _t0, D, present, _info = load_night(folder)
    assert 100 < len(D) / 300 < 125 and (~present).sum() > 0


def test_record_at_once(s):
    folder = record_night(s, SimKinect(at("20:00"), in_bed=((0, 30),)), lambda _text: None, at_once=True, minutes=2)
    assert len(load_night(folder)[1]) == pytest.approx(600, abs=3)


def test_stop_from_another_window(s):
    class Stopped(SimKinect):
        def read(self):
            if self.now() > at("20:05"):
                night.STOP_FILE.write_text("")
            return super().read()

    night.STOP_FILE.write_text("")                                          # left over from yesterday: does not count
    messages = []
    folder = record_night(s, Stopped(at("20:00"), in_bed=((0, 30),)), messages.append)
    assert messages[-2] == "Stopped by hand" and len(load_night(folder)[1]) == pytest.approx(1500, abs=5)
    assert not night.STOP_FILE.exists()


def test_drive_missing(tmp_path):
    (tmp_path / "file").write_text("")                                      # no folder can be created below a file
    s = Settings(folder=tmp_path / "file" / "ssd", fallback=tmp_path / "fallback")
    messages = []
    folder = record_night(s, SimKinect(at("20:00"), in_bed=((0, 30),)), messages.append, at_once=True, minutes=0.5)
    assert folder.parent == tmp_path / "fallback" and any("not available" in text for text in messages)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows reads keys in another way")
def test_key_q_in_a_linux_terminal(tmp_path):
    """In a real terminal of its own. The Q comes without Enter, other keys do nothing."""
    import pty

    code = f"""
import sys, time
from pathlib import Path
from nightfathom import night, status
from nightfathom.settings import Settings
from nightfathom.simulation import SimKinect
night.STOP_FILE, status.FILE = Path({str(tmp_path / 'stop')!r}), Path({str(tmp_path / 'status')!r})
class Slow(SimKinect):
    def read(self):
        time.sleep(0.02)
        return super().read()
night.record_night(Settings(folder=Path({str(tmp_path)!r})), Slow({at("20:00")}, in_bed=((0, 60),)), at_once=True)
"""
    child, terminal = pty.fork()
    if not child:
        os.execve(sys.executable, [sys.executable, "-c", code], {**os.environ, "LC_ALL": "C.UTF-8"})
    text, keys = "", ["x", "Q"]
    try:
        while chunk := os.read(terminal, 1000).decode(errors="replace"):
            text += chunk
            if "Kinect connected" in text and keys:
                os.write(terminal, keys.pop(0).encode())
                time_module.sleep(0.5)
                assert keys == [] or "Stopped" not in text
                if keys:
                    os.write(terminal, keys.pop(0).encode())
    except OSError:                                                         # the terminal closes with the program
        pass
    _pid, result = os.waitpid(child, 0)
    assert result == 0 and "press Q" in text and "Stopped by hand" in text and "Recording finished" in text



def test_empty_after_pause_ends_at_earliest_end(s, monkeypatch):
    watcher = night.Watcher(s, at("04:30"))
    grid = np.zeros(night.GRID, dtype=np.uint16)
    quality = iter([1, 1, 1] + [0] * 100)
    monkeypatch.setattr(night, "breathing_quality", lambda *args: next(quality))
    at_start = at("04:30")
    events = []
    for i in range(33 * 60 * night.FPS):
        event = watcher.frame(at_start + i / night.FPS, grid)
        if event:
            events.append(event)
            if event == "done":
                break
    assert events == ["start", "pause", "done"]
    assert at("05:00") <= at_start + i / night.FPS <= at("05:02") + night.CHECK_S


def test_disconnect_discards_old_breathing_hits(s, monkeypatch):
    start = at("22:00")
    watcher = night.Watcher(s, start)
    grid = np.zeros(night.GRID, np.uint16)
    monkeypatch.setattr(night, "breathing_quality", lambda *args: 1.0)
    for i in range(95 * night.FPS):
        assert watcher.frame(start + i / night.FPS, grid) is None
    assert watcher.frame(start + 300, grid) is None
    assert watcher.state == "waiting"
    assert len(watcher.lead) == 1


def test_retries_respect_recording_limit(s):
    camera = SimKinect(at("20:00"), outages=((0, 5),))
    assert record_night(s, camera, at_once=True, minutes=0.255) is None
    assert camera.now() == at("20:00") + 15.3


def test_return_just_before_cutoff(s, monkeypatch):
    start = at("04:20")
    watcher = night.Watcher(s, start)
    grid = np.zeros(night.GRID, np.uint16)
    events = []
    monkeypatch.setattr(night, "breathing_quality", lambda *args: float(now < at("04:25") or now >= at("05:01")))
    for i in range(44 * 60 * night.FPS):
        now = start + i / night.FPS
        event = watcher.frame(now, grid)
        if event:
            events.append(event)
    assert events == ["start", "pause", "start"]


def test_timed_recording_crosses_noon(s):
    camera = SimKinect(at("11:59"))
    record_night(s, camera, at_once=True, minutes=2)
    assert camera.now() == pytest.approx(at("12:01"), abs=1, rel=0)


def test_disconnect_does_not_count_as_an_empty_bed(s, monkeypatch):
    watcher = night.Watcher(s, at("04:00"))
    grid = np.zeros(night.GRID, np.uint16)
    monkeypatch.setattr(night, "breathing_quality", lambda *args: 0.5)
    for start in [at("04:20"), at("05:10")]:
        for index in range(3 * 60 * night.FPS):
            assert watcher.frame(start + index / night.FPS, grid) not in ("pause", "done")
        assert watcher.state == "recording"


def test_return_during_camera_gap_gets_fresh_checks(s, monkeypatch):
    watcher = night.Watcher(s, at("04:00"))
    grid = np.zeros(night.GRID, np.uint16)
    quality = 1.0
    monkeypatch.setattr(night, "breathing_quality", lambda *args: quality)
    events = []
    for start, duration, signal in [(at("04:00"), 1800, lambda seconds: seconds < 180),
                                    (at("05:05"), 160, lambda seconds: seconds >= 75)]:
        for index in range(duration * night.FPS):
            quality = float(signal(index / night.FPS))
            event = watcher.frame(start + index / night.FPS, grid)
            if event:
                events.append(event)
    assert events == ["start", "pause", "start"]


def test_repeated_dropouts_preserve_observed_empty_time(s, monkeypatch):
    start = at("04:00")
    watcher = night.Watcher(s, start)
    grid = np.zeros(night.GRID, np.uint16)
    monkeypatch.setattr(night, "breathing_quality", lambda *args: float(i < 300 * night.FPS))
    events = []
    for i in range(64 * 60 * night.FPS):
        if i % (900 * night.FPS) < 5 * night.FPS:
            continue
        event = watcher.frame(start + i / night.FPS, grid)
        if event:
            events.append(event)
        if event == "done":
            break
    assert events == ["start", "pause", "done"]


def test_temporary_lock_after_return_to_bed(tmp_path, monkeypatch):
    s = Settings(folder=tmp_path, fallback=tmp_path, empty_minutes=2)
    start = at("22:00")
    camera = SimKinect(start)
    grid = np.zeros(night.GRID, np.uint16)

    def read():
        camera.sleep(1 / night.FPS)
        return grid

    monkeypatch.setattr(camera, "read", read)
    monkeypatch.setattr(night, "should_stop", lambda: False)
    monkeypatch.setattr(night, "breathing_quality",
                        lambda *args: float(not 300 < camera.now() - start < 1500))
    save = np.savez_compressed
    failures = []

    def locked(*args, **kwargs):
        if camera.now() - start > 1500 and (not failures or camera.now() - failures[0] < 3):
            failures.append(camera.now())
            raise PermissionError("locked")
        save(*args, **kwargs)

    monkeypatch.setattr(np, "savez_compressed", locked)
    record_night(s, camera, minutes=32)
    assert len(failures) == 1
    assert camera.now() - start >= 32 * 60
