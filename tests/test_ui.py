"""The window, used like a person would: clicks, and real commands in the background. NIGHTFATHOM_UI=... chooses the platform of Qt."""

import os
import sys
import time as clock
from datetime import time

import pytest

os.environ["QT_QPA_PLATFORM"] = os.environ.get("NIGHTFATHOM_UI", "offscreen")
if "NIGHTFATHOM_UI" not in os.environ:                                      # whoever sets it wants these tests to run
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import Qt, QtMsgType, qInstallMessageHandler                                      # noqa: E402
from PySide6.QtTest import QTest                                                                      # noqa: E402

from nightfathom import night, schedule, status, themes, ui                                           # noqa: E402
from nightfathom.settings import Settings, save                                                       # noqa: E402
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


def test_languages_and_themes(start):
    window = start(language="de", theme="contrast-dark")
    assert window.navigation.item(0).text() == "Heute Nacht" and app.palette().window().color().name() == "#000000"
    window.change(language="en", theme="light")
    assert window.navigation.item(0).text() == "Tonight" and app.palette().window().color().lightness() > 200
    window.change(theme="dark")
    assert app.palette().window().color().lightness() < 80 and tools.colors(window) == themes.THEMES["dark"]
    window.change(theme="auto")
