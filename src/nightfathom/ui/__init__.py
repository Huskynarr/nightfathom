"""The window for Windows, GNOME and KDE, made with Qt.

It decides nothing itself. A night runs in a process of its own and goes on when the window is closed. Everything else
goes through the same commands as in the terminal, so both always do the same.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from nightfathom import __version__, i18n, themes
from nightfathom.i18n import _
from nightfathom.settings import load

ID = "io.github.huskynarr.nightfathom"                   # in Linux, also the name of the menu entry
WINDOWS_ID = "Huskynarr.Nightfathom"
ICON = Path(__file__).parents[1] / "icons" / "nightfathom.svg"


def require_qt():
    try:
        from PySide6 import QtWidgets  # noqa: F401
    except ImportError as error:
        raise SystemExit(_("The window needs one more package. Install it with:")
                         + f'\n"{sys.executable}" -m pip install PySide6-Essentials\n({error})')


def create_app():
    require_qt()
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    if sys.platform == "win32":                          # otherwise the taskbar takes the window for Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_ID)
    app = QApplication.instance() or QApplication(["nightfathom"])
    app.setApplicationName("Nightfathom")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(ID)
    app.setWindowIcon(QIcon(str(ICON)))
    return app


def show_errors():
    """From now on also in a window, because there is no terminal when it was started from the menu."""
    from PySide6.QtWidgets import QMessageBox
    shown = []

    def show(kind, error, trace):
        sys.__excepthook__(kind, error, trace)
        if not shown:                                    # once is enough, a timer could bring the same one every second
            shown.append(error)
            QMessageBox.critical(None, "Nightfathom", _("Unexpected error:") + "\n"
                                 + "".join(traceback.format_exception(kind, error, trace))[-1500:])

    sys.excepthook = show


def main():
    i18n.use("auto")
    app = create_app()
    show_errors()
    from PySide6.QtWidgets import QMessageBox

    try:
        s = load()
    except SystemExit as error:                          # a typing error in the settings file
        QMessageBox.critical(None, "Nightfathom", str(error))
        raise
    i18n.use(s.language)
    themes.use(s.theme)
    from nightfathom.ui.window import Window

    window = Window(app)
    window.show()
    raise SystemExit(app.exec())
