"""The entry in the menu. In the tests, the menu is a temporary folder."""

import shutil
import subprocess
import sys
import time

import pytest

from nightfathom import cli, desktop, i18n, ui


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))


@pytest.fixture
def qt(monkeypatch):
    """As if the package for the window were installed."""
    monkeypatch.setattr(ui, "require_qt", lambda: None)


def test_command(qt, capsys):
    for _twice in range(2):
        cli.main(["menu"])
        assert str(desktop.entry()) in capsys.readouterr().out and desktop.entry().exists()
    for _twice in range(2):
        cli.main(["menu", "--off"])
        assert "removed" in capsys.readouterr().out and not desktop.entry().exists()
    assert not [file for file in desktop.BASE.rglob("*") if file.is_file()]


def test_without_the_package_for_the_window(monkeypatch):
    monkeypatch.setitem(sys.modules, "PySide6", None)                       # import PySide6 fails
    with pytest.raises(SystemExit, match="pip install PySide6-Essentials"):
        cli.main(["menu"])
    assert not desktop.entry().exists()


@pytest.mark.skipif(sys.platform != "win32", reason="a shortcut of Windows")
def test_shortcut(tmp_path):
    content = desktop.add().read_bytes()
    for text in ("-m nightfathom.ui", "nightfathom.ico"):
        assert text.encode("utf-16-le") in content, text
    with pytest.raises(OSError):
        desktop.write_link(tmp_path / "nowhere" / "x.lnk", tmp_path / "python.exe", "", desktop.ICON, "")


@pytest.mark.skipif(sys.platform == "win32", reason="an entry of GNOME and KDE")
def test_desktop_file(tmp_path):
    i18n.use("de")
    python = tmp_path / 'my $programs "new" \\b' / "python"
    python.parent.mkdir()
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$(dirname "$0")/arguments"\n')
    python.chmod(0o755)
    file = tmp_path / "test.desktop"
    file.write_text(desktop.desktop_file(python), encoding="utf-8")
    assert "Comment=Atmung und Bewegung" in file.read_text(encoding="utf-8")
    if shutil.which("desktop-file-validate"):
        done = subprocess.run(["desktop-file-validate", str(file)], capture_output=True, text=True)
        assert (done.returncode, done.stdout) == (0, "")
    if shutil.which("gio"):                                                 # the way GNOME starts it
        subprocess.run(["gio", "launch", str(file)], check=True)
        arguments = python.with_name("arguments")
        for _attempt in range(100):
            if arguments.exists() and arguments.read_text():
                break
            time.sleep(0.05)
        assert arguments.read_text() == "-m\nnightfathom.ui\n"


@pytest.mark.skipif(sys.platform == "win32", reason="an entry of GNOME and KDE")
def test_icon():
    desktop.add()
    icon = desktop.BASE / "icons" / "hicolor" / "scalable" / "apps" / f"{ui.ID}.svg"
    assert f"Icon={ui.ID}\n" in desktop.entry().read_text(encoding="utf-8") and icon.read_bytes() == ui.ICON.read_bytes()
