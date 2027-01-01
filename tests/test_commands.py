"""Call the commands the way it happens at the computer."""

import sys
from dataclasses import replace
from datetime import datetime, time

import pytest

from conftest import at
from nightfathom import cli, night, schedule
from nightfathom.settings import Settings, load, save
from nightfathom.simulation import SimKinect


@pytest.fixture(autouse=True)
def opened(tmp_path, monkeypatch):
    """Own settings file, and no browser windows."""
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    pages = []
    monkeypatch.setattr(cli.webbrowser, "open", pages.append)
    return pages


def test_setup(tmp_path, capsys):
    cli.main(["setup", "--folder", str(tmp_path / "Nächte"), "--area", "0", "12", "34", "36"])
    cli.main(["setup", "--watch", str(tmp_path / "Export"), "--language", "de", "--theme", "dark"])       # changes only these
    assert load() == Settings(folder=tmp_path / "Nächte", area=(0, 12, 34, 36), watch_export=tmp_path / "Export",
                              language="de", theme="dark")
    assert "Einstellungen:" in capsys.readouterr().out
    cli.main([])
    assert "Kamera ausrichten" in capsys.readouterr().out


def test_settings_from_before_the_new_name(tmp_path):
    save(Settings(folder=tmp_path / "SSD", area=(0, 12, 34, 36)), tmp_path / "tiefschlaf.ini")
    assert load() == Settings(folder=tmp_path / "SSD", area=(0, 12, 34, 36))
    cli.main(["setup", "--language", "de"])                                 # from here on the new file counts
    assert (tmp_path / "nightfathom.ini").exists()
    assert load() == Settings(folder=tmp_path / "SSD", area=(0, 12, 34, 36), language="de")


def test_settings_edited_by_hand(tmp_path):
    file = save(Settings())
    file.write_text(file.read_text(encoding="utf-8").replace("earliest_end = 05:00", "earliest_end = 6.30"),
                    encoding="utf-8-sig")                                   # this is how the Windows editor saves
    assert load().earliest_end == time(6, 30)
    for line, text in (("[bed]\narea = 0 0 99 99", "area = 0 0 99 99"), ("[general]\nlanguage = xx", "Available: auto, en, de")):
        file.write_text(line, encoding="utf-8")
        with pytest.raises(SystemExit, match=text):
            load()


def test_analyze_overview_doctor(recorded, opened, capsys):
    s, _folder, _messages = recorded
    save(s)
    cli.main(["analyze"])
    assert "2\u00a0h\u00a00" in capsys.readouterr().out and opened[-1].endswith("/overview.html")
    cli.main(["overview"])
    cli.main(["doctor", "--nights", "1"])
    assert opened[-1].endswith("/doctor.html") and (s.folder / "doctor.html").exists()


def test_without_nights(tmp_path):
    save(Settings(folder=tmp_path / "empty", fallback=tmp_path / "empty"))
    for command in ("analyze", "overview", "doctor"):
        with pytest.raises(SystemExit, match="There is no"):
            cli.main([command])
    with pytest.raises(SystemExit, match="Where is the export"):
        cli.main(["watch"])


def test_help_and_stop(capsys):
    cli.main([])
    assert "align the camera" in capsys.readouterr().out
    cli.main(["stop"])
    assert night.STOP_FILE.exists()


def test_unreadable_watch_export(recorded, tmp_path, capsys):
    (tmp_path / "com.samsung.health.sleep_stage.1.csv").write_text("start_time,end_time,stage\nyesterday,today,40004\n")
    save(replace(recorded[0], watch_export=tmp_path))
    cli.main(["analyze"])
    output = capsys.readouterr().out
    assert "I cannot read the watch export (ValueError" in output and "15.1 breaths per minute" in output


def test_scheduled_night(s):
    camera = SimKinect(at("09:00"))
    assert cli.run_night(s, scheduled=True, camera=camera, now=lambda: datetime.fromtimestamp(camera.now())) is None
    log = (s.folder / "nightfathom.log").read_text(encoding="utf-8")
    assert "2026-01-15 09:00:00  The scheduled start was missed" in log and camera.now() == at("09:00")


def test_errors_are_in_the_log(s):
    class Broken(SimKinect):
        def read(self):
            raise ZeroDivisionError("surprise")

    with pytest.raises(SystemExit):
        cli.run_night(s, camera=Broken(at("22:00")))
    assert "ZeroDivisionError: surprise" in (s.folder / "nightfathom.log").read_text(encoding="utf-8")


def test_without_the_kinect_package(s, monkeypatch):
    """An explanation instead of a list of errors."""
    monkeypatch.setitem(sys.modules, "pyk4a", None)
    with pytest.raises(SystemExit):
        cli.run_night(s, minutes=0.1, at_once=True)
    assert "Traceback" not in (s.folder / "nightfathom.log").read_text(encoding="utf-8")


def test_schedule(tmp_path, monkeypatch):
    python = tmp_path / "O'Neil" / "python.exe"
    python.parent.mkdir()
    script = schedule.create_script(time(22, 30), python)
    assert "O''Neil" in script and "python.exe'" in script and "-At '22:30'" in script
    assert script.index("Register-ScheduledTask -TaskName 'Nightfathom'") < script.index("-in 'Tiefschlaf' | Unregister-ScheduledTask")
    python.with_name("pythonw.exe").write_text("")
    assert "pythonw.exe'" in schedule.create_script(time(22, 30), python)
    monkeypatch.setattr(schedule.sys, "platform", "linux")
    with pytest.raises(SystemExit, match="cron"):
        schedule.turn_on(time(22, 30))


def test_demo(tmp_path, monkeypatch):
    """Only the wiring, with a short night instead of whole ones."""
    import nightfathom.simulation as simulation
    monkeypatch.setattr(simulation, "SimKinect", lambda start, **_script: SimKinect(
        start + 6 * 3600, in_bed=((10, 80),), dreams=(), pauses=()))
    cli.main(["demo", "--nights", "1", "--folder", str(tmp_path / "demo")])
    assert {file.name for file in (tmp_path / "demo").iterdir()} >= {"overview.html", "doctor.html", "nightfathom.log"}
