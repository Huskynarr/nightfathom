"""The Linux way to the Kinect, against a small library with the same functions."""

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from nightfathom import cli, kinect_linux
from nightfathom.camera import CameraError, Kinect, PackageMissing

pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("cc"), reason="needs Linux and a C compiler")


@pytest.fixture(scope="module")
def fake(tmp_path_factory):
    file = tmp_path_factory.mktemp("k4a") / "libk4a.so"
    subprocess.run(["cc", "-shared", "-fPIC", "-Wall", "-Werror", "-o", str(file), str(Path(__file__).with_name("fake_k4a.c"))], check=True)
    return file


@pytest.fixture
def installed(fake, monkeypatch):
    monkeypatch.setattr(kinect_linux, "NAMES", (str(fake),))
    return kinect_linux.library()


def test_depth_image(installed):
    camera = Kinect()
    camera.open()
    depth = camera.depth_image()
    assert depth.shape == (288, 320) and depth.dtype == np.uint16
    assert depth[0, 0] == 1000 and depth[287, 319] == 1000 + 2 * 287 + 319
    grid = camera.read()
    assert grid.shape == (36, 40) and grid[0, 0] == pytest.approx(10 * (1000 + 7 + 3.5), abs=5)
    camera.close()
    assert installed.fake_open_handles() == 0                               # everything is given back


@pytest.mark.parametrize("problem, text", [("none", "not found"), ("locked", "the command udev"), ("headless", "signed-in desktop")])
def test_problems_at_the_start(installed, monkeypatch, problem, text):
    monkeypatch.setenv("FAKE_K4A", problem)
    with pytest.raises(CameraError, match=text):
        Kinect().open()
    assert installed.fake_open_handles() == 0


def test_lost_connection(installed, monkeypatch):
    camera = Kinect()
    camera.open()
    monkeypatch.setenv("FAKE_K4A", "silent")
    with pytest.raises(CameraError, match="Lost the connection"):
        camera.read()
    camera.close()


def test_library_missing(monkeypatch):
    monkeypatch.setattr(kinect_linux, "NAMES", ("libk4a-is-not-here.so",))
    with pytest.raises(PackageMissing, match=r"(?s)library is missing.*wget https://packages.microsoft.com/.*sudo apt install ./libk4a1.4_"):
        Kinect().open()


def test_udev_rule(capsys):
    cli.main(["udev"])
    rule = capsys.readouterr().out
    assert rule == kinect_linux.UDEV_RULE and rule.count('"') % 2 == 0 and "045e" in rule
