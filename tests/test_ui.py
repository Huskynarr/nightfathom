"""The window, used like a person would: clicks, and real commands in the background. NIGHTFATHOM_UI=... chooses the platform of Qt."""

import json
import os
import shutil
import sys
import time as clock
from collections import Counter
from datetime import datetime, time, timezone
from pathlib import Path

import matplotlib
import pytest
from conftest import at
from test_themes import contrast

os.environ["QT_QPA_PLATFORM"] = os.environ.get("NIGHTFATHOM_UI", "offscreen")
if sys.platform == "win32" and os.environ["QT_QPA_PLATFORM"] == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))
if "NIGHTFATHOM_UI" not in os.environ:                                      # whoever sets it wants these tests to run
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QtMsgType, QUrl, Slot, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QDesktopServices, QFocusEvent, QGuiApplication                              # noqa: E402
from PySide6.QtTest import QTest                                                                      # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel                                                    # noqa: E402

from nightfathom import __version__, about, desktop, night, schedule, status, themes, ui              # noqa: E402
from nightfathom.analysis import analyze                                                             # noqa: E402
from nightfathom.camera import CameraError                                                           # noqa: E402
from nightfathom.settings import Settings, load, save                                                 # noqa: E402
from nightfathom.ui import tools                                                                      # noqa: E402
from nightfathom.ui.about import report                                                               # noqa: E402
from nightfathom.ui.style import Look                                                                 # noqa: E402
from nightfathom.ui.tools import Link                                                                 # noqa: E402
from nightfathom.ui.window import Window                                                              # noqa: E402

app = ui.create_app()


def wait(condition, seconds=60, what="the condition"):
    if "CI" in os.environ:                                                  # these computers are slow at times
        seconds *= 4
    end = clock.monotonic() + seconds
    while not condition():
        assert clock.monotonic() < end, f"waited {seconds} s in vain for {what}"
        QTest.qWait(20)


def click(button):
    assert button.isVisible() and button.isEnabled(), button.text()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


@pytest.fixture(autouse=True)
def warnings_of_qt():
    """Qt only prints them. Here they count as errors, except what the platform without a screen always says."""
    found = []
    known = ("propagateSizeHints", "raise()", "XDG_RUNTIME_DIR", "does not support", "Could not register app ID")
    before = qInstallMessageHandler(lambda kind, _context, text: found.append(text) if kind != QtMsgType.QtDebugMsg
                                    and not any(part in text for part in known) else None)
    yield found
    qInstallMessageHandler(before)
    assert found == []


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Opens the window with a settings file of its own. The automatic start only exists in this dictionary."""
    timer = {"at": None}
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    monkeypatch.setattr(schedule, "current", lambda: timer["at"])
    monkeypatch.setattr(schedule, "turn_on", lambda at: timer.update(at=at))
    monkeypatch.setattr(schedule, "turn_off", lambda: timer.update(at=None))
    problems, windows = [], []
    monkeypatch.setattr(Window, "problem", lambda _self, text: problems.append(text))

    def start(**settings):
        folder = settings.pop("folder", tmp_path / "ssd")
        # Child processes do not inherit the language fixture from this process.
        settings.setdefault("language", "en")
        save(Settings(folder=folder, fallback=folder, **settings))
        window = Window(app)
        window.show()
        windows.append(window)
        wait(lambda: window.pages["tonight"][1].daily.isEnabled())
        return window

    start.timer = timer
    yield start
    for window in windows:
        window.close()
        window.deleteLater()
    assert problems == []


def test_automatic_start(start):
    page = start().pages["tonight"][1]
    assert not page.daily.isChecked()
    page.daily.click()
    wait(lambda: start.timer["at"] == time(22, 30))
    page.clock.setFocus()
    page.clock.setTime(time(21, 5))
    page.clock.editingFinished.emit()
    wait(lambda: start.timer["at"] == time(21, 5))
    page.daily.click()
    wait(lambda: start.timer["at"] is None)
    start.timer["at"] = time(23, 15)
    page = start().pages["tonight"][1]                                      # a new window shows what is set
    assert page.daily.isChecked() and page.clock.time().toPython() == time(23, 15)


@pytest.mark.parametrize("state, title, stop", [
    ("waiting", "Waiting until someone is in bed", True), ("recording", "The night is being recorded", True),
    ("analyzing", "The night is being analyzed", False)])
def test_shows_a_night_that_something_else_started(start, state, title, stop):
    page = start().pages["tonight"][1]
    assert page.state.text() == "No night is running" and page.start.isVisible() and not page.stop.isVisible()
    status.note(state=state, since="2026-01-15T22:30:00")
    wait(lambda: page.state.text() == f"{title}, started at 22:30", 5)
    assert not page.start.isVisible() and page.stop.isVisible() and page.stop.isEnabled() == stop
    if stop:
        click(page.stop)
        assert night.STOP_FILE.exists()
    status.note(problem="The Kinect does not start")
    wait(lambda: page.state.text() == "The camera does not work" and "does not start" in page.text.text(), 5)
    status.note(problem=None)
    wait(lambda: page.state.text().startswith(title), 5)
    status.clear()
    wait(lambda: page.start.isVisible(), 5)


def test_a_whole_night(start, tmp_path, monkeypatch):
    """Start in the window, a real process with a simulated camera, and the result in the window."""
    monkeypatch.setenv("NIGHTFATHOM_CAMERA", "simulated")
    code = ("import sys; from pathlib import Path; from nightfathom import cli, night, status; "
            f"status.FILE, night.STOP_FILE = Path({str(status.FILE)!r}), Path({str(night.STOP_FILE)!r}); cli.main([sys.argv[1]])")
    started = []
    monkeypatch.setattr("nightfathom.ui.tonight.start_night", lambda command: started.append(
        tools.subprocess.Popen([sys.executable, "-c", code, command])) or started[-1])
    window = start(area=(0, 2, 40, 34))
    page = window.pages["tonight"][1]
    assert not page.last_box.isVisible()
    click(page.start)
    assert page.state.text() == "The night is starting"
    wait(lambda: "is being analyzed" in page.state.text(), 120, "the analysis")
    wait(lambda: page.start.isVisible(), 120, "the end of the night")
    assert page.last_box.isVisible() and page.figures._values[0].text() == "2\u00a0h\u00a000\u00a0min"
    assert "Overview: " in page.messages.toPlainText() and started[0].wait(10) == 0


def test_the_night_goes_on_without_the_window(start, tmp_path, monkeypatch):
    """Here the process is started like for a user, so it gets a home folder of its own."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("MPLCONFIGDIR", matplotlib.get_configdir())          # with the list of fonts, which takes long to make
    for name, value in (("HOME", str(home)), ("USERPROFILE", str(home)), ("NIGHTFATHOM_CAMERA", "live")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(status, "FILE", home / ".nightfathom-status")
    monkeypatch.setattr(night, "STOP_FILE", home / ".nightfathom-stop")
    window, problems = start(), []
    monkeypatch.setattr(Window, "problem", lambda _self, text: problems.append(text))
    page = window.pages["tonight"][1]
    click(page.record)
    wait(lambda: page.state.text().startswith("The night is being recorded"))
    process = page._process
    window.close()
    clock.sleep(1)
    assert process.poll() is None and status.read()["state"] == "recording"
    page = start().pages["tonight"][1]                                      # a new window finds the night
    assert page.state.text().startswith("The night is being recorded")
    click(page.stop)
    process.wait(60)
    wait(lambda: page.start.isVisible() and problems, 10)
    assert "too short" in problems[0]                                       # the few seconds are told to the one who started it


def test_the_night_cannot_start(start, tmp_path, monkeypatch):
    """A package is missing, for example. The reason must not hide in the log."""
    problems = []
    window = start()
    monkeypatch.setattr(Window, "problem", lambda _self, text: problems.append(text))
    page = window.pages["tonight"][1]
    assert page.hint.isVisible()
    (tmp_path / "ssd").mkdir(exist_ok=True)
    (tmp_path / "ssd" / "nightfathom.log").write_text("2026-01-14 22:30:00  An old message\n", encoding="utf-8")
    monkeypatch.setattr("nightfathom.ui.tonight.start_night", lambda command: tools.subprocess.Popen(
        [sys.executable, "-c", "import pathlib; from nightfathom import cli, night, status; from nightfathom.camera import PackageMissing; "
         f"status.FILE = pathlib.Path({str(status.FILE)!r})\n"
         "def new_camera(): raise PackageMissing('The package is missing. Install it with:\\npip install camera')\n"
         "night.new_camera = new_camera; cli.main(['night'])"]))
    click(page.start)
    wait(lambda: problems, what="the reason")
    assert problems == ["The package is missing. Install it with:\npip install camera"] and page.start.isVisible()

    monkeypatch.setattr("nightfathom.ui.tonight.start_night", lambda command: tools.subprocess.Popen([sys.executable, "-c", "exit(3)"]))
    click(page.start)
    wait(lambda: len(problems) == 2)
    assert "without a message" in problems[1]


@pytest.fixture
def two_nights(recorded, tmp_path):
    """The recorded night twice, as if it were two evenings."""
    _s, folder, _messages = recorded
    if not (folder / "result.json").exists():
        analyze(folder, _s, say=lambda _text: None)
    for day in ("14", "15"):
        copy = tmp_path / "nights" / folder.name.replace("-15_", f"-{day}_")
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("presentation*"))
        for file in ("result.json", "info.json"):
            text = (copy / file).read_text(encoding="utf-8")
            (copy / file).write_text(text.replace("2026-01-15", f"2026-01-{day}"), encoding="utf-8")
    return tmp_path / "nights"


def test_nights(start, two_nights, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("nightfathom.ui.nights.open_file", lambda path: opened.append(Path(path)))
    monkeypatch.setattr("nightfathom.ui.nights.QFileDialog.getExistingDirectory", lambda *_a: str(tmp_path / "out"))
    window = start(folder=two_nights)
    window.open_page("nights")
    page = window.pages["nights"][1]
    assert [page.list.topLevelItem(i).text(0) for i in range(2)] == ["Wed 14 Jan", "Tue 13 Jan"] and page.title.text() == "Wed 14 Jan"
    first = page.picture._image.size()
    assert first.width() > 1000
    page.list.setCurrentItem(page.list.topLevelItem(1))
    assert page.chosen() == two_nights / "2026-01-14_03-36-00" or page.chosen().name.startswith("2026-01-14")
    for button, file in ((page.pdf, page.chosen() / "presentation.pdf"), (page.overview, two_nights / "overview.html"),
                         (page.table_file, two_nights / "nights.csv"), (page.doctor, two_nights / "doctor.html"),
                         (page.folder, page.chosen()), (page.export, tmp_path / "out")):
        click(button)
        wait(lambda: opened, what=button.text())
        assert opened.pop() == file and file.exists()
    assert {file.suffix for file in (tmp_path / "out").iterdir()} == {".pptx", ".pdf", ".png", ".csv"}
    for file in (page.chosen() / "presentation.pptx", page.chosen() / "result.json"):       # as if an older version had analyzed it
        if file.suffix == ".json":
            result = json.loads(file.read_text(encoding="utf-8"))
            file.write_text(json.dumps({name: value for name, value in result.items() if name != "series"}), encoding="utf-8")
        else:
            file.unlink(missing_ok=True)
    click(page.powerpoint)
    wait(lambda: opened, what="PowerPoint")
    assert opened.pop() == page.chosen() / "presentation.pptx"              # although another line comes first
    (page.chosen() / "report.png").unlink()
    click(page.again)
    assert window._busy_text.text() == "Analyzing the night" and window._busy_bar.isVisible()
    wait(lambda: not window._busy_bar.isVisible(), what="the analysis")
    assert (page.chosen() / "report.png").exists() and page.chosen().name.startswith("2026-01-14")      # the choice stays


def test_camera(start, monkeypatch, tmp_path):
    monkeypatch.setenv("NIGHTFATHOM_CAMERA", "simulated")
    beeps = []
    monkeypatch.setattr("nightfathom.ui.camera.QApplication.beep", lambda: beeps.append(1))
    window = start()
    window.open_page("camera")
    page = window.pages["camera"][1]
    assert page.view.words == "The camera is off." and not page.whole.isEnabled()
    click(page.power)
    wait(lambda: page.view._image, what="the first image")
    assert page.distance.text().startswith("Distance in the middle: 1.") and page.view.words == ""
    near, far = (page.view._image.pixelColor(x, y).lightness() for x, y in ((160, 130), (40, 130)))
    assert near < far - 30                                                  # whoever lies there is closer than the mattress

    frame = page.view._frame()
    at = lambda column, row: QPoint(round(frame.x() + column * frame.width() / 40), round(frame.y() + row * frame.height() / 36))
    QTest.mousePress(page.view, Qt.MouseButton.LeftButton, pos=at(34.5, 35.5))
    QTest.mouseMove(page.view, at(10, 20))
    QTest.mouseRelease(page.view, Qt.MouseButton.LeftButton, pos=at(2.5, 12.5))
    assert window.s.area == load().area == (2, 12, 35, 36) and page.whole.isEnabled()
    QTest.mouseClick(page.view, Qt.MouseButton.LeftButton, pos=at(20, 20))  # only a click
    assert window.s.area == (2, 12, 35, 36)
    click(page.whole)
    assert load().area == (0, 0, 40, 36)

    window.open_page("nights")                                              # nobody is looking any more
    assert not page._thread and page.view._image
    window.open_page("camera")
    click(page.power)
    wait(lambda: page.distance.text())
    status.note(state="waiting")                                            # the automatic start
    wait(lambda: not page._thread, 5)
    assert "needs the camera" in page.view.words
    page._show(page._last)                                                  # an image that was still on its way
    assert "needs the camera" in page.view.words
    status.clear()

    page.seconds.setValue(2)
    click(page.shoot)
    wait(lambda: page.view.words in ("1", "2"), 5)
    wait(lambda: (tmp_path / "ssd" / "depth.png").exists() and len(beeps) == 2, what="the test image")
    assert page.view._image and not page._thread and page.power.text() == "Start the camera" and page.view.words == ""


def test_other_language_while_the_camera_is_running(start, monkeypatch):
    monkeypatch.setenv("NIGHTFATHOM_CAMERA", "live")
    window = start()
    window.open_page("camera")
    click(window.pages["camera"][1].power)
    wait(lambda: window.pages["camera"][1].view._image)
    window.change(language="de")
    page = window.pages["camera"][1]
    wait(page.isVisible, 5)
    assert page.power.text() == "Kamera starten" and not page._thread
    click(page.power)
    wait(lambda: page.view._image)                                          # and the next start works


def test_camera_is_busy_or_missing(start, monkeypatch):
    window = start()
    page = window.pages["camera"][1]
    window.open_page("camera")
    status.note(state="recording")
    click(page.power)
    assert "needs the camera" in page.view.words and not page._thread
    status.clear()

    class Missing:
        def open(self):
            raise CameraError("The Kinect does not start")

        def close(self):
            pass

    monkeypatch.setattr("nightfathom.ui.camera.new_camera", lambda live: Missing())
    click(page.power)
    wait(lambda: page.view.words == "The Kinect does not start")
    assert page.power.text() == "Start the camera" and not page._thread


def test_settings(start, monkeypatch, tmp_path):
    window = start(watch_export=None)
    window.open_page("settings")
    page = window.pages["settings"][1]
    assert page.watch.path.text() == "none" and not page.read_watch.isVisible()
    for folder, field in ((page.folder, "folder"), (page.fallback, "fallback"), (page.watch, "watch_export")):
        target = tmp_path / f"new {field}"
        target.mkdir()
        monkeypatch.setattr("nightfathom.ui.preferences.QFileDialog.getExistingDirectory", lambda *_a: str(target))
        click(folder.button)
        assert getattr(load(), field) == target and folder.path.text() == str(target)
    monkeypatch.setattr("nightfathom.ui.preferences.QFileDialog.getExistingDirectory", lambda *_a: "")     # cancelled
    click(page.folder.button)
    assert load().folder == tmp_path / "new folder"

    page.earliest.setTime(time(6, 15))
    page.earliest.editingFinished.emit()
    page.latest.setTime(time(13, 0))
    page.latest.editingFinished.emit()
    page.empty.setValue(35)
    page.empty.editingFinished.emit()
    s = load()
    assert (s.earliest_end, s.latest_end, s.empty_minutes) == (time(6, 15), time(13, 0), 35)

    choose = lambda box, text: (box.setCurrentText(text), box.activated.emit(box.currentIndex()))
    choose(page.language, "Deutsch")
    page = window.pages["settings"][1]                                      # everything is new, in German
    wait(page.isVisible, 5)
    assert load().language == "de" and window.navigation.currentItem().text() == "Einstellungen"
    choose(page.theme, "Hoher Kontrast, dunkel")
    page = window.pages["settings"][1]
    assert load().theme == "contrast-dark" and page.theme.currentText() == "Hoher Kontrast, dunkel" and page.empty.value() == 35


def test_menu_entry(start):
    window = start()
    window.open_page("settings")
    menu = window.pages["settings"][1].menu
    assert not menu.isChecked()
    menu.click()
    assert desktop.entry().exists() and menu.isChecked()
    assert start().pages["settings"][1].menu.isChecked()
    menu.click()
    assert not desktop.entry().exists() and not menu.isChecked()


@pytest.mark.parametrize("language, title, missing", [("en", "About", "not installed"), ("de", "Info", "nicht installiert")])
def test_about(start, monkeypatch, language, title, missing):
    monkeypatch.setattr(about, "_installed", lambda package: None if package == "pyk4a-bundle" else "1.2.3")
    window = start(language=language)
    window.open_page("about")
    page = window.pages["about"][1]
    assert window.navigation.currentItem().text() == title
    words = "\n".join(part.text() for part in page.findChildren(QLabel))
    assert __version__ in words and about.LICENSE in words and words.count(missing) == 1
    links = {link.address: link for link in page.findChildren(Link)}
    assert all(name in words and license in words and address in links for name, _number, _purpose, license, address in about.built_with())
    assert all(f"https://github.com/{author}" in links for author in about.AUTHORS)

    class Browser(QObject):
        opened = []

        @Slot(QUrl)
        def open(self, address):
            self.opened.append(address.toString())

    browser, link = Browser(), links[about.REPOSITORY]
    QDesktopServices.setUrlHandler("https", browser, "open")
    try:
        app.sendEvent(link, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))                # without a mouse
        QTest.keyClick(link, Qt.Key.Key_Return)
        assert browser.opened == [about.REPOSITORY]
        QTest.mouseClick(link, Qt.MouseButton.LeftButton, pos=QPoint(20, link.height() // 2))
        assert browser.opened == [about.REPOSITORY] * 2
    finally:
        QDesktopServices.unsetUrlHandler("https")

    assert report().startswith(f"Nightfathom {__version__}, ") and "Python 3." in report() and "NumPy 1.2.3" in report()
    assert "pyk4a" not in report() and str(Path.home()) not in report()
    click(page.copy)
    if app.platformName() != "wayland":                                     # there only the window with the focus may copy
        assert QGuiApplication.clipboard().text() == report()


def test_links_without_a_mouse(start):
    """One key from link to link, forward and back. With Qt alone it takes two, and the way back ends at the first link."""
    window = start()
    window.open_page("about")
    first, second, *_others = window.pages["about"][1].findChildren(Link)
    first.setFocus(Qt.FocusReason.TabFocusReason)
    for key, link in ((Qt.Key.Key_Tab, second), (Qt.Key.Key_Backtab, first)):
        QTest.keyClick(window.focusWidget(), key)
        assert window.focusWidget() is link
        assert link.hasSelectedText() or not window.isActiveWindow()


def test_typing_error_in_the_settings_file(tmp_path, monkeypatch):
    """Started from the menu, there is no terminal where a message could appear."""
    shown = []
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.critical", lambda _parent, _title, text: shown.append(text))
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    (tmp_path / "nightfathom.ini").write_text("[night]\nempty_minutes = many\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ui.main()
    assert len(shown) == 1 and "empty_minutes = many" in shown[0]
    for _second in range(3):                                                # an error in a timer comes again and again
        try:
            raise RuntimeError("out of coffee")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
    assert len(shown) == 2 and "out of coffee" in shown[1]


def test_import_from_the_watch(start, two_nights, tmp_path):
    export = tmp_path / "watch"
    export.mkdir()
    utc = lambda text, day: f"{datetime.fromtimestamp(at(text, day), timezone.utc):%Y-%m-%d %H:%M:%S}.000"
    (export / "com.samsung.health.sleep_stage.1.csv").write_text("com.samsung.health.sleep_stage,1\nstart_time,end_time,stage\n" + "\n".join(
        f"{utc('03:35', day)},{utc('03:51', day)},40004" for day in (14, 15)), encoding="utf-8")
    window = start(folder=two_nights, watch_export=export)
    window.open_page("settings")
    click(window.pages["settings"][1].read_watch)
    assert window._busy_text.text() == "Importing sleep stages"
    wait(lambda: not window._busy_bar.isVisible())
    nights = window.pages["nights"][1]._nights
    assert [bool(r["watch"]) for _folder, r in nights] == [True, True]


def test_fits_on_a_small_screen(start):
    """A laptop with 1366 x 768 pixels at 125 % has room for 1092 x 614, minus the taskbar and the title."""
    for language in ("en", "de"):
        size = start(language=language).minimumSizeHint()
        assert size.width() <= 1040 and size.height() <= 540, (language, size)


def test_a_command_fails(start, two_nights, monkeypatch):
    problems = []
    window = start(folder=two_nights)
    monkeypatch.setattr(Window, "problem", lambda _self, text: problems.append(text))
    window.commands.problem.disconnect()
    window.commands.problem.connect(window.problem)
    window.commands.run("…", "analyze", two_nights / "nothing")
    window.commands.run("…", "overview")                                    # the next one runs all the same
    wait(lambda: not window._busy_bar.isVisible())
    assert len(problems) == 1 and "There are no recordings" in problems[0]


def test_languages_and_themes(start):
    window = start(language="de", theme="contrast-dark")
    assert window.navigation.item(0).text() == "Heute Nacht" and app.palette().window().color().name() == "#000000"
    window.change(language="en", theme="light")
    assert window.navigation.item(0).text() == "Tonight" and app.palette().window().color().lightness() > 200
    window.change(theme="dark")
    assert app.palette().window().color().lightness() < 80 and tools.colors(window) == themes.THEMES["dark"]
    window.change(theme="auto")


@pytest.mark.parametrize("theme", ["auto", *themes.THEMES])
def test_navigation_is_readable(start, theme):
    """Names and drawings stand out from the background, also in the chosen row, whatever the style of the system does there.

    The colors of the system are not always rich in contrast: KDE writes white on light blue, which is 2.5 to 1."""
    window = start(theme=theme)
    window.activateWindow()
    QTest.qWait(200)
    found, navigation = {}, window.navigation
    picture, middle = navigation.grab().toImage(), navigation.iconSize().width() * 3 // 2
    for row in (0, 1):
        box = navigation.visualItemRect(navigation.item(row))
        for part, left, right in (("drawing", 4, middle), ("name", middle, box.width() - 4)):
            pixels = Counter(picture.pixelColor(round(x * picture.devicePixelRatio()), round(y * picture.devicePixelRatio())).name()
                             for x in range(box.left() + left, box.left() + right) for y in range(box.top() + 4, box.bottom() - 3))
            background = pixels.most_common(1)[0][0]
            found[row, part] = max(contrast(background, color) for color in pixels)
    assert min(found.values()) > (4.5 if theme.startswith("contrast") else 2), (app.style().name(), found)
    assert (app.style().name() == Look.native) == (not theme.startswith("contrast")) or theme == "dark"


def test_desktop_turns_dark(start, monkeypatch):
    window = start()
    color = lambda: window.navigation.item(1).icon().pixmap(64).toImage().pixelColor(25, 40)                      # a bar of the symbol
    window.activateWindow()
    assert app.palette().window().color().lightness() > 200 and color().alpha() == 255 and color().lightness() < 80
    for theme, is_dark in (("dark", True), ("light", False)):
        monkeypatch.setattr(themes, "system_theme", lambda: theme)
        QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange))                              # somebody clicks on the window
        wait(lambda: (app.palette().window().color().lightness() < 80) == is_dark, 5, theme)
        wait(lambda: (color().lightness() > 160) == is_dark, 5, "the symbols")


def test_open_result_between_messages(start, tmp_path, monkeypatch):
    window = start()
    page = window.pages["nights"][1]
    result = tmp_path / "overview.html"
    result.touch()
    opened = []
    monkeypatch.setattr("nightfathom.ui.nights.open_file", opened.append)
    monkeypatch.setattr(window.commands, "run", lambda *args, done: done(f"Font warning\n{result}\nTypical bed times"))
    page._make("Overview", "overview")
    assert opened == [result]
