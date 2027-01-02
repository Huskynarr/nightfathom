"""Settings: the defaults live here, your own values in nightfathom.ini in your home folder."""

from __future__ import annotations

import configparser
import filecmp
import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path

from nightfathom.i18n import _, languages
from nightfathom.themes import THEMES

WHOLE_IMAGE = (0, 0, 40, 36)


@dataclass(frozen=True)
class Settings:
    folder: Path = Path.home() / "SleepRecordings"
    fallback: Path = Path.home() / "SleepRecordings"
    area: tuple = WHOLE_IMAGE
    earliest_end: time = time(5, 0)
    latest_end: time = time(12, 0)
    empty_minutes: int = 20
    watch_export: Path | None = None
    language: str = "auto"
    theme: str = "auto"


def ini_file() -> Path:
    return Path(os.environ.get("NIGHTFATHOM_INI") or Path.home() / "nightfathom.ini")


def clock(text: str) -> time:
    """Understands 7:30, 7.30 and 7."""
    text = text.strip().replace(".", ":")
    return datetime.strptime(text if ":" in text else text + ":00", "%H:%M").time()


def parse_area(text: str) -> tuple:
    c0, r0, c1, r1 = (int(number) for number in text.replace(",", " ").split())
    if not (0 <= c0 < c1 <= 40 and 0 <= r0 < r1 <= 36):
        raise ValueError(_("The area has to lie within the 40 x 36 grid, for example 0 12 34 36."))
    return c0, r0, c1, r1


def _one_of(text: str, names) -> str:
    if text not in names:
        raise ValueError(_("Available: {names}", names=", ".join(names)))
    return text


def language_names() -> tuple:
    return ("auto", *languages())


def theme_names() -> tuple:
    return ("auto", *THEMES)


def load(file: Path | None = None) -> Settings:
    file = file or ini_file()
    old = file.with_name("tiefschlaf.ini")               # from the time when the project was called Tiefschlaf
    if not file.exists() and old.exists():
        file = old
    ini = configparser.ConfigParser(interpolation=None)
    try:
        if file.exists():
            with file.open(encoding="utf-8-sig") as source:
                ini.read_file(source)
    except (configparser.Error, UnicodeError, OSError) as error:
        line = getattr(error, "lineno", None)
        location = f"{file}:{line}" if line else str(file)
        raise SystemExit(_("Cannot read settings at {location}. Check the file before running setup.", location=location)) from error
    path = lambda text: Path(text).expanduser()
    fields = {
        "language": ("general", "language", lambda text: _one_of(text, language_names())),
        "theme": ("general", "theme", lambda text: _one_of(text, theme_names())),
        "folder": ("folders", "recordings", path),
        "fallback": ("folders", "fallback", path),
        "area": ("bed", "area", parse_area),
        "earliest_end": ("night", "earliest_end", clock),
        "latest_end": ("night", "latest_end", clock),
        "empty_minutes": ("night", "empty_minutes", int),
        "watch_export": ("watch", "export", path),
    }
    found = {}
    for field, (section, name, convert) in fields.items():
        text = ini.get(section, name, fallback="").strip()
        if text:
            try:
                found[field] = convert(text)
                if field == "empty_minutes" and found[field] < 1:
                    found[field] = Settings().empty_minutes
                    print(_("{file}: using {minutes} minutes because empty_minutes must be positive.",
                            file=file, minutes=found[field]))
            except ValueError as error:
                raise SystemExit(_("{file}: I do not understand {name} = {text}.", file=file, name=name, text=text) + f" {error}")
    return Settings(**found)


def save(s: Settings, file: Path | None = None) -> Path:
    file = file or ini_file()
    file.write_text("\n".join([
        "# " + _("Nightfathom settings. Save the file after editing, the next start uses the new values."),
        "",
        "[general]",
        "# " + _("Language of messages and reports: {names}", names=", ".join(language_names())),
        f"language = {s.language}",
        "# " + _("Colors of reports and overview: {names}", names=", ".join(theme_names())),
        f"theme = {s.theme}",
        "",
        "[folders]",
        "# " + _("All nights go here. If the drive is not connected, the fallback folder is used."),
        f"recordings = {s.folder.as_posix()}",
        f"fallback = {s.fallback.as_posix()}",
        "",
        "[bed]",
        "# " + _("Evaluated part of the 40 x 36 grid: first column, first row, last column, last row."),
        "# " + _("The map in the nightly report shows it as a frame. 0 0 40 36 is the whole image."),
        f"area = {' '.join(map(str, s.area))}",
        "",
        "[night]",
        "# " + _("Before earliest_end an empty bed only pauses the recording, after that the night is over."),
        f"earliest_end = {s.earliest_end:%H:%M}",
        f"latest_end = {s.latest_end:%H:%M}",
        "# " + _("The bed has to be empty for this many minutes to count as left."),
        f"empty_minutes = {s.empty_minutes}",
        "",
        "[watch]",
        "# " + _("Folder with your Samsung Health exports (empty = no watch)."),
        f"export = {s.watch_export.as_posix() if s.watch_export else ''}",
        "",
    ]), encoding="utf-8")
    return file


def target_folder(s: Settings, say=print) -> Path:
    """The configured folder, or the fallback while its drive is missing."""
    try:
        s.folder.mkdir(parents=True, exist_ok=True)
        return s.folder
    except OSError:
        say(_("{folder} is not available, using {fallback} instead.", folder=s.folder, fallback=s.fallback))
        s.fallback.mkdir(parents=True, exist_ok=True)
        return s.fallback


def all_nights(s: Settings) -> list[Path]:
    """All recording folders, oldest first. Their names begin with date and time."""
    folders = {file.parent.name: file.parent for base in (s.fallback, s.folder) for file in base.glob("*/info.json")}
    def copied_at(path):
        stat = path.stat()
        return max(stat.st_mtime_ns, stat.st_ctime_ns)

    visible = []
    for name in sorted(folders):
        folder = folders[name]
        original, marker, _suffix = name.partition("_recovered")
        if marker and folder.parent == s.fallback:
            parts = list(folder.glob("part_*.npz"))
            if not parts:
                continue
            main = s.folder / original
            # Keep both until every rescued part has been copied and the main report regenerated.
            try:
                updated = (main / "result.json").stat().st_mtime_ns
                if all(updated >= copied_at(main / p.name) and
                       filecmp.cmp(p, main / p.name, shallow=False) for p in parts):
                    continue
            except OSError:
                pass
        visible.append(folder)
    return visible
