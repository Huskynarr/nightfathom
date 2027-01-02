"""The window for Windows, GNOME and KDE, made with Qt.

It decides nothing itself. A night runs in a process of its own and goes on when the window is closed. Everything else
goes through the same commands as in the terminal, so both always do the same.
"""

from __future__ import annotations

import sys
from pathlib import Path

from nightfathom import __version__, i18n, themes
from nightfathom.i18n import _
from nightfathom.settings import load

ID = "io.github.huskynarr.nightfathom"                   # also the name of the menu entry in Linux
ICON = Path(__file__).parents[1] / "icons" / "nightfathom.svg"


def create_app():
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError as error:
        raise SystemExit(_("The window needs one more package. Install it with:")
                         + f'\n"{sys.executable}" -m pip install PySide6-Essentials\n({error})')
    if sys.platform == "win32":                          # otherwise the taskbar shows the icon of Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Huskynarr.Nightfathom")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Nightfathom")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(ID)
    app.setWindowIcon(QIcon(str(ICON)))
    return app


def main():
    i18n.use("auto")
    s = load()
    i18n.use(s.language)
    themes.use(s.theme)
    app = create_app()
    from nightfathom.ui.window import Window

    window = Window(app)
    window.show()
    raise SystemExit(app.exec())
