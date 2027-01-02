"""Start on its own every evening: with the Task Scheduler in Windows, with a systemd timer in Linux."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from nightfathom.i18n import _

NAME, OLD_NAME = "Nightfathom", "Tiefschlaf"             # the project had another name at first
UNITS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


# ------------------------------------------------------------------ Windows
def _quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"         # a string for PowerShell


def create_script(clock, python=None) -> str:
    """PowerShell commands for a daily task without a console window and without administrator rights."""
    python = Path(python or sys.executable)
    windowless = python.with_name("pythonw.exe")
    program = windowless if windowless.exists() else python
    return "; ".join([
        "$ErrorActionPreference = 'Stop'",
        f"$action = New-ScheduledTaskAction -Execute {_quote(program)} -Argument '-m nightfathom night --scheduled --scheduled-at {clock:%H:%M}'",
        f"$trigger = New-ScheduledTaskTrigger -Daily -At {_quote(f'{clock:%H:%M}')}",
        "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable "
        "-WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 18)",
        f"Register-ScheduledTask -TaskName {_quote(NAME)} -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null",
        remove_script(OLD_NAME),
    ])


def remove_script(*names) -> str:
    """PowerShell commands that remove the tasks with these names, if there are any."""
    return ("$ErrorActionPreference = 'Stop'; Get-ScheduledTask "
            f"| Where-Object TaskName -in {','.join(map(_quote, names))} | Unregister-ScheduledTask -Confirm:$false")


def _powershell(script: str) -> str:
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                          errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))        # it would flash up otherwise
    if done.returncode:
        raise SystemExit(_("The Task Scheduler refused:") + f"\n{(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


# ------------------------------------------------------------------ Linux
def unit_files(clock, python=None) -> dict[str, str]:
    """systemd units for the signed-in user: the timer, and the night it starts. No root rights needed."""
    python = str(python or sys.executable).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return {
        "nightfathom.service": f"""[Unit]
Description=Nightfathom: record the night

[Service]
ExecStart="{python}" -m nightfathom night --scheduled --scheduled-at {clock:%H:%M}
RuntimeMaxSec=18h
""",
        "nightfathom.timer": f"""[Unit]
Description=Nightfathom: start every evening

[Timer]
OnCalendar=*-*-* {clock:%H:%M}:00
AccuracySec=10s

[Install]
WantedBy=timers.target
"""}


def _systemctl(*arguments):
    try:
        done = subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True, errors="replace")
        problem = (done.stderr or done.stdout).strip() if done.returncode else None
    except FileNotFoundError as error:
        problem = str(error)
    if problem is not None:
        raise SystemExit(_("systemd does not work here ({problem}). Use cron instead, for example:", problem=problem)
                         + f"\n    30 22 * * * {sys.executable} -m nightfathom night --scheduled")


# ------------------------------------------------------------------ both
def turn_on(clock):
    if sys.platform == "win32":
        _powershell(create_script(clock))
        return
    UNITS.mkdir(parents=True, exist_ok=True)
    files = {UNITS / name: text for name, text in unit_files(clock).items()}
    previous = {file: file.read_bytes() if file.exists() else None for file in files}
    try:
        for file, text in files.items():
            file.write_text(text, encoding="utf-8")
        _systemctl("daemon-reload")
        _systemctl("enable", "nightfathom.timer")
        _systemctl("restart", "nightfathom.timer")           # also when only the time has changed
    except (SystemExit, OSError):
        for file, content in previous.items():
            if content is None:
                file.unlink(missing_ok=True)
            else:
                file.write_bytes(content)
        try:
            _systemctl("daemon-reload")
            if all(content is not None for content in previous.values()):
                _systemctl("restart", "nightfathom.timer")
        except SystemExit:
            pass
        raise


def turn_off():
    if sys.platform == "win32":
        _powershell(remove_script(NAME, OLD_NAME))
    elif (UNITS / "nightfathom.timer").exists():
        _systemctl("disable", "--now", "nightfathom.timer")
        _remove_units()
        _systemctl("daemon-reload")


def _remove_units():
    for name in ("nightfathom.service", "nightfathom.timer"):
        (UNITS / name).unlink(missing_ok=True)


def current():
    """Time of the automatic start, or None if it is turned off."""
    if sys.platform == "win32":
        found = _powershell(f"Get-ScheduledTask | Where-Object TaskName -eq {_quote(NAME)} "
                            "| ForEach-Object { $_.Triggers[0].StartBoundary }")
        return datetime.fromisoformat(found[:19]).time() if found else None
    timer = UNITS / "nightfathom.timer"
    found = re.search(r"OnCalendar=\S+ (\d\d:\d\d)", timer.read_text(encoding="utf-8")) if timer.exists() else None
    return datetime.strptime(found[1], "%H:%M").time() if found else None
