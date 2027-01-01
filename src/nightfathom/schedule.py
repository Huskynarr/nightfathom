"""Windows Task Scheduler: start on its own every evening."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

from nightfathom.i18n import _

NAME, OLD_NAME = "Nightfathom", "Tiefschlaf"             # the project had another name at first


def _quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"         # a string for PowerShell


def create_script(clock, python=None) -> str:
    """PowerShell commands for a daily task without a console window and without administrator rights."""
    python = Path(python or sys.executable)
    windowless = python.with_name("pythonw.exe")
    program = windowless if windowless.exists() else python
    return "; ".join([
        "$ErrorActionPreference = 'Stop'",
        f"$action = New-ScheduledTaskAction -Execute {_quote(program)} -Argument '-m nightfathom night --scheduled'",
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


def _run(script: str) -> str:
    if sys.platform != "win32":
        raise SystemExit(_("Scheduling works on Windows only. On Linux use cron, for example:")
                         + f"\n    30 22 * * * {sys.executable} -m nightfathom night --scheduled")
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise SystemExit(_("The Task Scheduler refused:") + f"\n{(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def turn_on(clock):
    _run(create_script(clock))


def current():
    """Time of the automatic start, or None if it is turned off."""
    if sys.platform != "win32":
        return None
    found = _run(f"Get-ScheduledTask | Where-Object TaskName -eq {_quote(NAME)} | ForEach-Object {{ $_.Triggers[0].StartBoundary }}")
    return datetime.fromisoformat(found[:19]).time() if found else None


def turn_off():
    _run(remove_script(NAME, OLD_NAME))
