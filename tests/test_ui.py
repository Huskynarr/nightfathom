"""The window, used like a person would: clicks, and real commands in the background. NIGHTFATHOM_UI=... chooses the platform of Qt."""

import os
import shutil
import sys
import time as clock
from datetime import time
from pathlib import Path

import pytest

os.environ["QT_QPA_PLATFORM"] = os.environ.get("NIGHTFATHOM_UI", "offscreen")
if "NIGHTFATHOM_UI" not in os.environ:                                      # whoever sets it wants these tests to run
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QPoint, Qt, QtMsgType, qInstallMessageHandler                              # noqa: E402
from PySide6.QtTest import QTest                                                                      # noqa: E402

from nightfathom import night, schedule, status, themes, ui                                           # noqa: E402
from nightfathom.analysis import analyze                                                             # noqa: E402
from nightfathom.camera import CameraError                                                           # noqa: E402
from nightfathom.settings import Settings, load, save                                                 # noqa: E402
from nightfathom.ui import tools                                                                      # noqa: E402
from nightfathom.ui.window import Window                                                              # noqa: E402

app = ui.create_app()


def wait(condition, seconds=60, what="the condition"):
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

    page.seconds.setValue(2)
    click(page.shoot)
    wait(lambda: page.view.words in ("1", "2"), 5)
    wait(lambda: (tmp_path / "ssd" / "depth.png").exists() and len(beeps) == 2, 10)
    assert page.view._image and not page._thread and page.power.text() == "Start the camera" and page.view.words == ""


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
