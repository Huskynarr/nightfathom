"""Windows-Aufgabenplanung: jeden Abend von selbst starten."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

NAME = "Tiefschlaf"


def _text(wert) -> str:
    return "'" + str(wert).replace("'", "''") + "'"          # Zeichenkette für PowerShell


def anlegen_skript(uhrzeit, python=None) -> str:
    """PowerShell-Befehle für eine tägliche Aufgabe ohne Konsolenfenster, ohne Administratorrechte."""
    python = Path(python or sys.executable)
    ohne_fenster = python.with_name("pythonw.exe")
    programm = ohne_fenster if ohne_fenster.exists() else python
    return "; ".join([
        "$ErrorActionPreference = 'Stop'",
        f"$aktion = New-ScheduledTaskAction -Execute {_text(programm)} -Argument '-m tiefschlaf nacht --geplant'",
        f"$wann = New-ScheduledTaskTrigger -Daily -At {_text(f'{uhrzeit:%H:%M}')}",
        "$wie = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable "
        "-WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 18)",
        f"Register-ScheduledTask -TaskName {_text(NAME)} -Action $aktion -Trigger $wann -Settings $wie -Force | Out-Null",
    ])


def loeschen_skript() -> str:
    return f"$ErrorActionPreference = 'Stop'; Unregister-ScheduledTask -TaskName {_text(NAME)} -Confirm:$false"


def _ausfuehren(skript: str):
    if sys.platform != "win32":
        raise SystemExit("Die Planung gibt es nur unter Windows. Unter Linux geht es mit cron, zum Beispiel:\n"
                         f"    30 22 * * * {sys.executable} -m tiefschlaf nacht --geplant")
    lauf = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", skript],
                          capture_output=True, text=True, errors="replace")
    if lauf.returncode:
        raise SystemExit(f"Die Aufgabenplanung hat abgelehnt:\n{(lauf.stderr or lauf.stdout).strip()}")


def planen(uhrzeit):
    _ausfuehren(anlegen_skript(uhrzeit))


def aufheben():
    _ausfuehren(loeschen_skript())
