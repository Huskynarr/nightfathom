import shutil
import subprocess
from datetime import time

import pytest

from nightfathom import schedule


def test_windows(tmp_path):
    python = tmp_path / "O'Neil" / "python.exe"
    python.parent.mkdir()
    script = schedule.create_script(time(22, 30), python)
    assert "O''Neil" in script and "python.exe'" in script and "-At '22:30'" in script
    assert script.index("Register-ScheduledTask -TaskName 'Nightfathom'") < script.index("-in 'Tiefschlaf' | Unregister-ScheduledTask")
    python.with_name("pythonw.exe").write_text("")
    assert "pythonw.exe'" in schedule.create_script(time(22, 30), python)


@pytest.fixture
def linux(monkeypatch):
    """Pretends to be Linux and remembers the calls of systemctl. They fail as long as the list "broken" is not empty."""
    calls, broken = [], []

    def run(command, **_options):
        calls.append(" ".join(command))
        return subprocess.CompletedProcess(command, 1 if broken else 0, "", "Failed to connect to bus" if broken else "")

    monkeypatch.setattr(schedule.sys, "platform", "linux")
    monkeypatch.setattr(schedule.subprocess, "run", run)
    return calls, broken


def test_linux(linux):
    calls, _broken = linux
    assert schedule.current() is None
    schedule.turn_off()                                                     # nothing to do, and no error
    schedule.turn_on(time(22, 30))
    assert schedule.current() == time(22, 30) and calls[-1] == "systemctl --user restart nightfathom.timer"
    schedule.turn_on(time(21, 5))
    assert schedule.current() == time(21, 5)
    schedule.turn_off()
    assert schedule.current() is None and not list(schedule.UNITS.iterdir())
    assert calls[-2:] == ["systemctl --user disable --now nightfathom.timer", "systemctl --user daemon-reload"]


def test_linux_without_systemd(linux):
    _calls, broken = linux
    broken.append(True)
    with pytest.raises(SystemExit, match="Failed to connect to bus.*\n.*30 22 . . . .*nightfathom night"):
        schedule.turn_on(time(22, 30))
    assert schedule.current() is None                                       # no half-finished units


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="needs systemd")
def test_systemd_accepts_the_units(tmp_path):
    python = tmp_path / "with space 100%" / "python"
    python.parent.mkdir()
    shutil.copy(shutil.which("true"), python)
    for name, text in schedule.unit_files(time(22, 30), python).items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    done = subprocess.run(["systemd-analyze", "verify", "--user", "--man=no", str(tmp_path / "nightfathom.timer"),
                           str(tmp_path / "nightfathom.service")], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path)})
    assert done.returncode == 0 and "nightfathom" not in done.stderr, done.stderr
