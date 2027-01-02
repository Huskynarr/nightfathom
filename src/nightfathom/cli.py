"""Commands: nightfathom setup | preview | schedule | night | status | stop | record | analyze | overview | export | watch | doctor | ui | menu | demo"""

from __future__ import annotations

import argparse
import sys
import traceback
import webbrowser
from dataclasses import replace
from datetime import datetime, time, timedelta
from pathlib import Path

from nightfathom import __version__, doctor, export, i18n, night, overview, schedule, status, themes
from nightfathom.analysis import analyze, load_result
from nightfathom.i18n import _, evening, number
from nightfathom.page import evening_of, hours
from nightfathom.settings import (Settings, all_nights, clock, ini_file, language_names, load, parse_area, save,
                                 target_folder, theme_names)
from nightfathom.storage import keep_awake
from nightfathom.watch import read_export

for stream in (sys.stdout, sys.stderr):                  # None when Windows starts it without a window
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


_open_results = True


def logger(s, now=datetime.now):
    """Messages go to the console and to nightfathom.log, because the scheduled night runs without a window."""
    def say(text):
        line = f"{now():%Y-%m-%d %H:%M:%S}  {text}"
        print(line, flush=True)
        try:
            with open(target_folder(s, lambda _text: None) / "nightfathom.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
        if status.running_here():
            status.note(message=text)
    return say


def _start(folder) -> float:
    return datetime.strptime(folder.name[:19], "%Y-%m-%d_%H-%M-%S").timestamp()


def _analyze(folder, s, say):
    stages = None
    if s.watch_export and s.watch_export.exists():
        try:
            stages = read_export(s.watch_export, _start(folder), _start(folder) + 24 * 3600)
        except Exception as error:                       # unknown format: analyze the night anyway
            say(_("I cannot read the watch export ({error})", error=f"{type(error).__name__}: {error}"))
    r = analyze(folder, s, stages or None, say)
    text = _("{night}: {time} in bed, {calm}% calm, {rate} breaths per minute, breathing pauses of 10 s or more: {pauses}",
             night=folder.name, time=hours(r["in_bed_min"]), calm=r["calm_percent"], rate=number(r["breathing"]["median"]),
             pauses=len(r["pauses"]))
    if r["watch"]:
        text += ", " + _("{found} of {all} REM phases of the watch found", found=r["watch"]["rem_found"], all=r["watch"]["rem_phases"])
    say(text)
    return r


def _slides(folder, r, say):
    """The presentation belongs to every analysis, so that the overview can offer it and it is never out of date."""
    if r["in_bed_min"] < 60:                             # a test
        return
    try:
        export.write_presentation(folder, r, ("pptx", "pdf") if export.powerpoint_possible() else ("pdf",), say=say)
    except Exception as error:                           # nice to have, never worth losing the overview
        say(_("I could not write the presentation ({error})", error=f"{type(error).__name__}: {error}"))


def _open(file):
    if file and _open_results:
        webbrowser.open(Path(file).resolve().as_uri())


def run_night(s, scheduled=False, camera=None, now=datetime.now, at_once=False, minutes=None):
    """The whole chain: record, analyze, renew the overview."""
    say = logger(s, now)
    start = now()
    if scheduled:                                        # the PC was off in the evening: do not catch up in the morning
        morning = datetime.combine(start.date(), s.earliest_end)
        if morning <= start < morning + timedelta(hours=12):
            say(_("The scheduled start was missed, so there is no recording today"))
            return None
    if status.read():                                    # two at once would fight for the camera
        say(_("A night is already running. Only one can use the camera."))
        return None
    status.note(state="waiting", since=start.isoformat(timespec="seconds"))
    keep_awake(True)
    try:
        folder = night.record_night(s, camera, say, at_once, minutes)
        if folder:
            status.note(valid_s=1800, state="analyzing", folder=folder)
            _slides(folder, _analyze(folder, s, say), say)
            page = overview.write(s, say)
            if page:
                say(_("Overview: {file}", file=page))
        return folder
    except SystemExit as end:
        say(str(end))
        raise SystemExit(1)
    except Exception:                                    # without a window nobody would see it otherwise
        say(_("Unexpected error:") + "\n" + traceback.format_exc())
        raise SystemExit(1)
    finally:
        keep_awake(False)
        status.clear()


def tell_status(s) -> str:
    """Everything the command "status" prints."""
    running, at = status.read(), schedule.current()
    nights = overview.analyzed_nights(s)
    lines = []
    if running:
        text = {"waiting": _("waiting until someone is in bed"), "recording": _("recording"),
                "analyzing": _("analyzing the night")}[running["state"]]
        if "since" in running:
            text += ", " + _("started at {time}", time=f"{datetime.fromisoformat(running['since']):%H:%M}")
        lines.append((_("Now"), text))
        lines.append((_("Last message"), running.get("message", "–")))
    else:
        lines.append((_("Now"), _("no night is running")))
    lines.append((_("Automatic start"), _("every day at {time}", time=f"{at:%H:%M}") if at else _("off")))
    if nights:
        r = nights[-1][1]
        lines.append((_("Last night"), _("{evening}: {time} in bed, {calm}% calm, {rate} breaths per minute", time=hours(r["in_bed_min"]),
                                         evening=evening(evening_of(r)), calm=r["calm_percent"], rate=number(r["breathing"]["median"]))))
    lines.append((_("Recordings"), s.folder))
    width = max(len(name) for name, _text in lines) + 2
    return "\n".join(f"{name + ':':<{width}} {text}" for name, text in lines)


def demo(target: Path, count: int):
    """Send simulated nights through the same chain as real ones."""
    from nightfathom.simulation import SimKinect

    s = Settings(folder=target, fallback=target)
    for i in range(count):
        evening = datetime.combine(datetime.now().date() - timedelta(days=count - i), time(22, 30))
        camera = SimKinect(evening.timestamp(), in_bed=((20 + 17 * i % 50, 230), (236, 470 + 23 * i % 60)),
                           pauses=((200, 13), (385 + i, 16))[:i % 3], turn_every=(2, 16), lift=3.5 + i % 2,
                           rate=14.5 + 0.7 * (i % 3), seed=i + 1)
        run_night(s, camera=camera, now=lambda c=camera: datetime.fromtimestamp(c.now()))
    return overview.write(s), doctor.write(s, count)


def main(arguments=None):
    try:
        _main(arguments)
    except KeyboardInterrupt:
        raise SystemExit(_("Cancelled"))
    except PermissionError as error:                     # Excel and PowerPoint lock files that are open
        if not error.filename:
            raise
        raise SystemExit(_("I cannot write {file}. Is it still open in another program?", file=error.filename))


def _main(arguments):
    i18n.use("auto")
    s = load()
    i18n.use(s.language)
    themes.use(s.theme)
    p = argparse.ArgumentParser(prog="nightfathom", description=_("Track sleep with a depth camera, without storing images."))
    p.add_argument("--version", action="version", version=f"Nightfathom {__version__}")
    p.add_argument("--no-open", action="store_true", help=_("do not open results in the browser"))
    commands = p.add_subparsers(dest="command", metavar=_("COMMAND"))
    c = commands.add_parser("setup", help=_("create or change the settings ({file})", file=ini_file()))
    c.add_argument("--folder", type=Path, help=_("where the nights go, for example D:/Sleep"))
    c.add_argument("--area", type=int, nargs=4, metavar=("COLUMN1", "ROW1", "COLUMN2", "ROW2"),
                   help=_("only evaluate this part, see the map in the nightly report (whole image: 0 0 40 36)"))
    c.add_argument("--watch", type=Path, help=_("folder with the data exports of Samsung Health"))
    c.add_argument("--language", choices=language_names(), help=_("language of messages and reports"))
    c.add_argument("--theme", choices=theme_names(), help=_("colors of reports and overview"))
    c = commands.add_parser("preview", help=_("align the camera, take a test image"))
    c.add_argument("seconds", type=int, nargs="?", default=0, help=_("take the image after this many seconds (time to lie down)"))
    c = commands.add_parser("schedule", help=_("start automatically every evening"))
    c.add_argument("clock", type=clock, nargs="?", default=time(21, 30), metavar="HH:MM")
    c.add_argument("--off", action="store_true", help=_("turn the automatic start off again"))
    c = commands.add_parser("night", help=_("wait until someone is in bed, record, analyze in the morning"))
    c.add_argument("--scheduled", action="store_true", help=argparse.SUPPRESS)
    commands.add_parser("status", help=_("show what is going on and when the next night starts"))
    commands.add_parser("stop", help=_("end the running night now and analyze it"))
    c = commands.add_parser("record", help=_("record right away, until you press Q"))
    c.add_argument("--minutes", type=float, help=_("stop automatically after this many minutes"))
    c = commands.add_parser("analyze", help=_("analyze nights again (default: the last one)"))
    c.add_argument("folder", type=Path, nargs="*")
    c.add_argument("--all", action="store_true", help=_("all nights"))
    commands.add_parser("overview", help=_("update and open the page with all nights"))
    c = commands.add_parser("export", help=_("night as a presentation (PowerPoint, PDF, images), all nights as a table (CSV)"))
    c.add_argument("folder", type=Path, nargs="*")
    c.add_argument("--all", action="store_true", help=_("all nights"))
    c.add_argument("--format", nargs="+", choices=(*export.PRESENTATIONS, "csv"), default=None, help=_("default: pptx pdf csv"))
    c.add_argument("--to", type=Path, help=_("write into this folder (default: next to the recordings)"))
    c.add_argument("--theme", choices=tuple(themes.THEMES), help=_("colors of the slides (default: dark)"))
    c = commands.add_parser("watch", help=_("import sleep stages from a Samsung Health export"))
    c.add_argument("path", type=Path, nargs="?", help=_("folder or zip file (default: the folder from the settings)"))
    c = commands.add_parser("doctor", help=_("printable summary of recent nights for your doctor"))
    c.add_argument("--nights", type=int, default=3)
    commands.add_parser("ui", help=_("open the window"))
    c = commands.add_parser("menu", help=_("put the window into the start menu, or among the apps of GNOME and KDE"))
    c.add_argument("--off", action="store_true", help=_("remove the entry again"))
    commands.add_parser("udev", help=_("Linux: print the rule that gives you access to the Kinect"))
    c = commands.add_parser("demo", help=_("try it without a camera: simulated nights"))
    c.add_argument("--nights", type=int, default=3)
    c.add_argument("--folder", type=Path, default=Path("nightfathom-demo"))
    a = p.parse_args(arguments)
    global _open_results
    _open_results = not a.no_open

    if not a.command:
        p.print_help()
    elif a.command == "setup":
        new = {"folder": a.folder, "area": parse_area(" ".join(map(str, a.area))) if a.area else None,
               "watch_export": a.watch, "language": a.language, "theme": a.theme}
        s = replace(s, **{name: value for name, value in new.items() if value is not None})
        i18n.use(s.language)
        print(_("Settings: {file}", file=save(s)))
    elif a.command == "preview":
        from nightfathom.preview import preview
        preview(s, a.seconds)
    elif a.command == "schedule":
        if a.off:
            schedule.turn_off()
            print(_("The automatic start is turned off."))
        else:
            schedule.turn_on(a.clock)
            print(_("Nightfathom now starts automatically every day at {time}.", time=f"{a.clock:%H:%M}"))
    elif a.command == "night":
        run_night(s, a.scheduled)
    elif a.command == "status":
        print(tell_status(s))
    elif a.command == "stop":
        night.STOP_FILE.write_text("")
        print(_("The running night ends now, report and overview will be ready in one or two minutes."))
    elif a.command == "record":
        run_night(s, at_once=True, minutes=a.minutes)
    elif a.command in ("analyze", "watch"):
        if a.command == "watch":
            s = replace(s, watch_export=a.path or s.watch_export)
            if not s.watch_export or not s.watch_export.exists():
                raise SystemExit(_("Where is the export? For example: {example}",
                                   example="nightfathom watch C:/Users/me/Downloads/samsunghealth_..."))
            stages = read_export(s.watch_export)
            if not stages:
                raise SystemExit(_("There are no sleep stages in {folder} (file com.samsung.health.sleep_stage...csv).",
                                   folder=s.watch_export))
            chosen = [f for f in all_nights(s) if any(
                p["end"] > _start(f) and p["start"] < night.next_time(_start(f), s.latest_end) for p in stages)]
        else:
            chosen = all_nights(s) if a.all else a.folder or all_nights(s)[-1:]
        if not chosen:
            raise SystemExit(_("There is no matching night yet."))
        for folder in chosen:
            _slides(folder, _analyze(folder, s, print), print)
        _open(overview.write(s))
    elif a.command == "export":
        chosen = all_nights(s) if a.all else a.folder or all_nights(s)[-1:]
        if not chosen:
            raise SystemExit(_("There is no matching night yet."))
        formats = a.format or ["pptx", "pdf", "csv"]
        if "pptx" in formats and not export.powerpoint_possible():
            hint = _("For PowerPoint one more package is needed. Install it with:") + f'\n"{sys.executable}" -m pip install python-pptx'
            if a.format:
                raise SystemExit(hint)
            print(hint)
            formats.remove("pptx")
        slides, files = [kind for kind in formats if kind != "csv"], []
        for folder in chosen if slides else ():
            r = load_result(folder)
            if not r or "series" not in r:               # analyzed by an older version, or not at all
                r = _analyze(folder, s, print)
            files += export.write_presentation(folder, r, slides, a.theme, a.to)
        if "csv" in formats:
            files += filter(None, [export.write_table(s, a.to)])
        print("\n".join(map(str, files)))
        if not a.to:
            overview.write(s)                            # it links to the new files
        _open(next((file for file in files if file.suffix == ".pdf"), None))
    elif a.command in ("overview", "doctor"):
        file = overview.write(s) if a.command == "overview" else doctor.write(s, a.nights)
        if file and a.command == "doctor":
            overview.write(s)                            # it links to the new file
        if not file:
            raise SystemExit(_("There is no analyzed night yet."))
        print(file)
        if a.command == "doctor":
            print(_("Print it in the browser with Ctrl+P, or save it as a PDF."))
        _open(file)
    elif a.command == "ui":
        from nightfathom import ui
        ui.main()
    elif a.command == "menu":
        from nightfathom import desktop, ui
        if a.off:
            desktop.remove()
            print(_("The entry is removed."))
        else:
            ui.require_qt()                              # otherwise nothing would happen after a click on it
            print(_("You now find Nightfathom among your apps: {file}", file=desktop.add()))
    elif a.command == "udev":
        from nightfathom.kinect_linux import UDEV_RULE
        print(UDEV_RULE, end="")
    elif a.command == "demo":
        pages = demo(a.folder.resolve(), max(1, a.nights))
        print("\n".join(map(str, pages)))
        _open(pages[0])
