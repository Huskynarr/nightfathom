"""The main window: pages on the left, the chosen one on the right."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QEvent, QLibraryInfo, QLocale, QThread, QTranslator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar, QStackedWidget, QWidget

from nightfathom import __version__, i18n, themes
from nightfathom.analysis import analyzed_nights
from nightfathom.i18n import _
from nightfathom.settings import load, save
from nightfathom.ui.about import About
from nightfathom.ui.camera import Camera
from nightfathom.ui.navigation import Navigation
from nightfathom.ui.nights import Nights
from nightfathom.ui.preferences import Preferences
from nightfathom.ui.style import Look
from nightfathom.ui.tonight import Tonight
from nightfathom.ui.tools import Commands, in_background


class Window(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self._app, self._look, self._translator = app, Look(app), QTranslator(self)
        self.s = load()
        self.pages, self.commands = {}, Commands(self)
        self.commands.busy.connect(self._show_busy)
        self.commands.problem.connect(self.problem)
        self._busy_text, self._busy_bar = QLabel(), QProgressBar(maximum=0, minimum=0, textVisible=False)
        self._busy_bar.setFixedWidth(120)
        self._version = QLabel()
        for widget in (self._busy_bar, self._busy_text):
            self.statusBar().addWidget(widget)
        self.statusBar().addPermanentWidget(self._version)
        self.setWindowTitle("Nightfathom")
        self.resize(1080, 760)
        self._build()

    def _build(self, page="tonight"):
        """Everything with words in it. Called again when the language changes."""
        if self.pages:
            self.pages["camera"][1].stop()
        i18n.use(self.s.language)
        themes.use(self.s.theme)
        self._look.update()
        self._app.removeTranslator(self._translator)     # words in the dialogs of Qt, for example "Cancel"
        if self._translator.load(QLocale(i18n.language()), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            self._app.installTranslator(self._translator)
        self._version.setText(_("Nightfathom {version}, not a medical device", version=__version__))
        self._show_busy("")

        self.pages = {"tonight": (_("Tonight"), Tonight(self)), "nights": (_("Nights"), Nights(self)), "camera": (_("Camera"), Camera(self)),
                      "settings": (_("Settings"), Preferences(self)), "about": (_("About"), About(self))}
        self.navigation, self._stack = Navigation({name: title for name, (title, _widget) in self.pages.items()}), QStackedWidget()
        self.navigation.setAccessibleName(_("Pages"))
        for _title, widget in self.pages.values():
            self._stack.addWidget(widget)
        self.navigation.currentRowChanged.connect(self._stack.setCurrentIndex)
        center = QWidget()
        row = QHBoxLayout(center)
        row.addWidget(self.navigation)
        row.addWidget(self._stack, 1)
        self.setCentralWidget(center)
        self.open_page(page)
        self.nights_changed()

    def changeEvent(self, event):
        """Somebody comes back to the window, and the system may have turned dark in the meantime."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and themes.chosen() == "auto":
            in_background(self, themes.system_theme, lambda name: self._look.update() if name != self._look.system else None)

    # -------------------------------------------------------------- used by the pages
    def open_page(self, name):
        self.navigation.open(name)

    def change(self, **new):
        """Save settings and tell the pages."""
        before, self.s = self.s, replace(load(), **new)
        save(self.s)
        if (before.language, before.theme) != (self.s.language, self.s.theme):
            self._build(self.navigation.current())
            return
        for _name, page in self.pages.values():
            page.settings_changed()
        if (before.folder, before.fallback) != (self.s.folder, self.s.fallback):
            self.nights_changed()

    def nights_changed(self):
        nights = analyzed_nights(self.s)
        for _name, page in self.pages.values():
            page.nights_changed(nights)

    def problem(self, text):
        QMessageBox.warning(self, "Nightfathom", text[-1500:])

    def _show_busy(self, text):
        self._busy_text.setText(text)
        self._busy_bar.setVisible(bool(text))

    def closeEvent(self, event):
        self.commands.stop()
        self.pages["camera"][1].stop()
        for thread in self.findChildren(QThread):
            thread.requestInterruption()
            thread.wait(5000)
        super().closeEvent(event)
