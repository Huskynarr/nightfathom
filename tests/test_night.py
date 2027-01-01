from datetime import datetime, time

import pytest

from conftest import at
from nightfathom import night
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
    assert camera.now() == pytest.approx(at("12:00"), abs=1)                # noon is the latest end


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
    messages = []
    record_night(s, SimKinect(at("10:30"), in_bed=((500, 510),), outages=((0, 45),)), messages.append)
    assert messages[:2] == ["simulated: the Kinect does not start", "Kinect connected, waiting for breathing in the bed"]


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
