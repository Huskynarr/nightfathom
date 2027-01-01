import shutil
from dataclasses import replace

import matplotlib.image
import pytest

from nightfathom import overview, themes
from nightfathom.analysis import analyze
from nightfathom.themes import THEMES

REAL_SYSTEM_THEME = themes.system_theme


def brightness(color):
    """Relative luminance as defined by the WCAG."""
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a, b):
    a, b = sorted((brightness(a), brightness(b)))
    return (b + 0.05) / (a + 0.05)


@pytest.mark.parametrize("name", THEMES)
def test_contrast(name):
    color = THEMES[name]
    high = name.startswith("contrast")
    for text in ("ink", "gray"):
        for ground in ("background", "tile"):
            assert contrast(color[text], color[ground]) >= (7 if high else 4.5), (text, ground)
    if high:
        for mark in ("calm", "restless", "dream", "breath", "dots", "line"):
            assert contrast(color[mark], color["background"]) >= 3, mark
        assert contrast(color["restless"], color["calm"]) >= 3


def test_all_themes_have_the_same_entries():
    assert len({tuple(colors) for colors in THEMES.values()}) == 1


def test_system_theme():
    """On Windows this asks the real settings."""
    assert REAL_SYSTEM_THEME() in THEMES


def test_report_and_overview(recorded, tmp_path):
    s, folder, _messages = recorded
    copy = tmp_path / "ssd" / folder.name
    shutil.copytree(folder, copy)
    s = replace(s, folder=tmp_path / "ssd", fallback=tmp_path / "ssd")
    themes.use("contrast-dark")
    analyze(copy, s, say=lambda _text: None)
    assert matplotlib.image.imread(copy / "report.png")[0, 0, :3].tolist() == [0, 0, 0]
    assert '<html lang="en" data-theme="contrast-dark">' in overview.write(s).read_text(encoding="utf-8")
    themes.use("auto")
    page = overview.write(s).read_text(encoding="utf-8")
    assert '<html lang="en">' in page and "prefers-color-scheme:dark" in page and "forced-colors:active" in page
