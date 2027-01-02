from datetime import datetime

import matplotlib
import pytest

from nightfathom import i18n, themes
from nightfathom.settings import Settings
from nightfathom.simulation import SimKinect

matplotlib.use("Agg")


def at(text, day=15):
    """Timestamp of a local time in the middle of January."""
    return datetime.strptime(f"2026-01-{day} {text}", "%Y-%m-%d %H:%M").timestamp()


@pytest.fixture(autouse=True)
def english_and_light(monkeypatch):
    """Whatever the computer that runs the tests is set to."""
    monkeypatch.setattr(i18n, "system_language", lambda: "en")
    monkeypatch.setattr(themes, "system_theme", lambda: "light")
    i18n.use("en")
    themes.use("auto")


@pytest.fixture(autouse=True, scope="session")
def no_files_at_home(tmp_path_factory):
    """A test run must not end a real night or be mistaken for one. This here is for the fixtures that all tests share."""
    home = tmp_path_factory.mktemp("home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("nightfathom.night.STOP_FILE", home / "stop")
        patch.setattr("nightfathom.status.FILE", home / "status")
        yield


@pytest.fixture(autouse=True)
def own_files(tmp_path, monkeypatch):
    """And every test gets its own."""
    monkeypatch.setattr("nightfathom.night.STOP_FILE", tmp_path / "stop")
    monkeypatch.setattr("nightfathom.status.FILE", tmp_path / "status")
    monkeypatch.setattr("nightfathom.status._current", {})
    monkeypatch.setattr("nightfathom.schedule.UNITS", tmp_path / "units")
    monkeypatch.setattr("nightfathom.desktop.BASE", tmp_path / "menu")


@pytest.fixture
def s(tmp_path):
    return Settings(folder=tmp_path / "ssd", fallback=tmp_path / "fallback")


@pytest.fixture(scope="session")
def recorded(tmp_path_factory):
    """Two simulated hours with dreams, a breathing pause, a bathroom break and a USB dropout: (settings, folder, messages)."""
    from nightfathom.night import record_night

    base = tmp_path_factory.mktemp("night")
    s = Settings(folder=base / "ssd", fallback=base / "fallback")
    camera = SimKinect(at("03:30"), in_bed=((20, 80), (86, 150)), dreams=((60, 76), (120, 135)), pauses=((105, 14),),
                       outages=((95, 95.5),), seed=3)
    messages = []
    folder = record_night(s, camera, messages.append)
    return s, folder, messages
