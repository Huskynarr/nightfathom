import json
import time as clock
from datetime import time

import pytest

from conftest import at
from nightfathom import cli, schedule, status
from nightfathom.settings import save
from nightfathom.simulation import SimKinect


@pytest.fixture(autouse=True)
def quiet(tmp_path, monkeypatch):
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    monkeypatch.setattr(schedule, "current", lambda: time(22, 30))


def test_note():
    assert status.read() is None and not status.running_here()
    status.note(state="waiting", since="2026-01-15T22:30:00")
    status.note(message="hello")
    assert status.read()["state"] == "waiting" and status.read()["message"] == "hello" and status.running_here()
    status.note(valid_s=-1)                                                 # nobody has renewed it for too long
    assert status.read() is None
    status.clear()
    assert not status.FILE.exists() and not status.running_here()
    status.FILE.write_text('{"state": "wai')                                # damaged
    assert status.read() is None


def test_a_night_tells_what_it_does(s, monkeypatch):
    """Every look at the camera also looks at the status, as another window would."""
    seen = []

    class Watched(SimKinect):
        def read(self):
            status_text = cli.tell_status(s).splitlines()[0]
            if status_text not in seen:
                seen.append(status_text)
            return super().read()

    monkeypatch.setattr(cli.night.time, "monotonic", iter(range(0, 10 ** 9, 60)).__next__)       # a new note with every frame
    monkeypatch.setattr(cli, "_analyze", lambda *_a: seen.append(cli.tell_status(s).splitlines()[0]) or {"in_bed_min": 0})
    camera = Watched(at("08:00"), in_bed=((3, 12),), dreams=())
    assert cli.run_night(s, camera=camera, now=lambda: cli.datetime.fromtimestamp(camera.now()), minutes=25)
    assert [text.split(": ")[1].strip().split(",")[0] for text in seen] == [
        "waiting until someone is in bed", "recording", "analyzing the night"]
    assert seen[0].endswith("started at 08:00") and status.read() is None


def test_only_one_night_at_a_time(s, capsys):
    status.FILE.write_text(json.dumps({"state": "recording", "since": "2026-01-15T22:30:00", "valid_until": clock.time() + 60}))
    assert cli.run_night(s, camera=SimKinect(at("20:00")), at_once=True, minutes=1) is None
    assert "already running" in capsys.readouterr().out and not list(s.folder.glob("20*")) and status.read()


def test_command(recorded, capsys):
    s, _folder, _messages = recorded
    save(s)
    cli.main(["analyze"]) if not list(s.folder.glob("*/result.json")) else None
    cli.main(["status"])
    lines = capsys.readouterr().out.splitlines()
    assert "no night is running" in lines[-4] and "every day at 22:30" in lines[-3] and "2\u00a0h\u00a0" in lines[-2] and str(s.folder) in lines[-1]
