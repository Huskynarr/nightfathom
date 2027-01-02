"""Who makes Nightfathom, under which license, and what it is built with."""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version

from nightfathom.i18n import _

REPOSITORY = "https://github.com/Huskynarr/nightfathom"
AUTHORS = ("Huskynarr", "pschaub")                       # names on GitHub, in the order of their first contribution
LICENSE = "MIT"


def _packages() -> tuple:
    """(name, package, what for, license, web page). A test compares them with pyproject.toml."""
    return (
        ("NumPy", "numpy", _("calculations"), "BSD-3-Clause", "https://numpy.org"),
        ("Matplotlib", "matplotlib", _("charts"), "PSF", "https://matplotlib.org"),
        ("Qt for Python", "PySide6-Essentials", _("this window"), "LGPL-3.0", "https://pyside.org"),
        ("python-pptx", "python-pptx", _("PowerPoint files"), "MIT", "https://github.com/scanny/python-pptx"),
        ("pyk4a", "pyk4a-bundle", _("Kinect in Windows"), "MIT", "https://github.com/cansik/pyk4a"),
    )


def _installed(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def built_with() -> list[tuple]:
    """(name, version or None if it is not installed, what for, license, web page) of Python and of every package."""
    return [("Python", platform.python_version(), _("programming language"), "PSF", "https://www.python.org"),
            *((name, _installed(package), *rest) for name, package, *rest in _packages())]
