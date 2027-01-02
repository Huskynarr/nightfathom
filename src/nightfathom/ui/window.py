"""The main window: pages on the left, the chosen one on the right."""

from __future__ import annotations

import sys
from dataclasses import replace

from PySide6.QtCore import QEvent, QLibraryInfo, QLocale, QSize, Qt, QThread, QTimer, QTranslator
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QStackedWidget,
                               QWidget)

from nightfathom import __version__, i18n, themes
from nightfathom.analysis import analyzed_nights
from nightfathom.i18n import _
from nightfathom.settings import load, save
from nightfathom.ui.camera import Camera
from nightfathom.ui.nights import Nights
from nightfathom.ui.preferences import Preferences
from nightfathom.ui.tonight import Tonight
from nightfathom.ui.tools import Commands, in_background, symbol


class Window(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self._app, self._style, self._translator = app, app.style().objectName(), QTranslator(self)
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
        self._use_theme()
        self._app.removeTranslator(self._translator)     # words in the dialogs of Qt, for example "Cancel"
        if self._translator.load(QLocale(i18n.language()), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            self._app.installTranslator(self._translator)
        self._version.setText(_("Nightfathom {version}, not a medical device", version=__version__))
        self._show_busy("")

        self.pages = {"tonight": (_("Tonight"), Tonight(self)), "nights": (_("Nights"), Nights(self)), "camera": (_("Camera"), Camera(self)),
                      "settings": (_("Settings"), Preferences(self))}
        self.navigation, self._stack = QListWidget(), QStackedWidget()
        self.navigation.setAccessibleName(_("Pages"))
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        height = self.fontMetrics().height()
        self.navigation.setIconSize(QSize(round(1.3 * height), round(1.3 * height)))
        for title, widget in self.pages.values():
            QListWidgetItem(title, self.navigation).setSizeHint(QSize(0, round(2.5 * height)))
            self._stack.addWidget(widget)
        self._draw_symbols()
        longest = max(self.fontMetrics().horizontalAdvance(title) for title, _widget in self.pages.values())
        self.navigation.setFixedWidth(longest + 6 * height)
        self.navigation.currentRowChanged.connect(self._stack.setCurrentIndex)
        center = QWidget()
        row = QHBoxLayout(center)
        row.addWidget(self.navigation)
        row.addWidget(self._stack, 1)
        self.setCentralWidget(center)
        self.open_page(page)
        self.nights_changed()

    def _use_theme(self):
        """Follow the system, unless the settings say something else."""
        name, scheme = themes.chosen(), Qt.ColorScheme
        if name == "auto" and sys.platform != "win32":
            self._system = themes.system_theme()
            if self._system != "light":                  # Qt misses some of the ways in which GNOME can be dark or rich in contrast
                name = self._system
        self._app.setStyle(self._style)
        self._app.setPalette(QPalette())
        self._app.styleHints().setColorScheme(scheme.Dark if name.endswith("dark") else scheme.Light if name.endswith("light") else scheme.Unknown)
        is_dark = self._app.palette().window().color().lightness() < 128
        if name.startswith("contrast") or (name != "auto" and is_dark != name.endswith("dark")):       # the system cannot do it
            self._app.setStyle("Fusion")                 # the only one that takes every color
            palette = QPalette()
            color, role = themes.THEMES[name], QPalette.ColorRole
            for roles, key in (((role.Window, role.Base, role.AlternateBase, role.Button, role.ToolTipBase, role.HighlightedText), "background"),
                               ((role.WindowText, role.Text, role.ButtonText, role.ToolTipText, role.BrightText), "ink"),
                               ((role.PlaceholderText,), "gray"),
                               ((role.Mid, role.Dark, role.Light, role.Midlight), "line"), ((role.Highlight, role.Link, role.Accent), "breath")):
                for one in roles:
                    palette.setColor(one, color[key])
            self._app.setPalette(palette)

    def _draw_symbols(self):
        for row, name in enumerate(self.pages):
            self.navigation.item(row).setIcon(symbol(name, self.navigation.palette()))

    def changeEvent(self, event):
        """The system turns dark in the evening, for example."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self.pages:
            QTimer.singleShot(0, self._draw_symbols)     # when the list has the new colors, too
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and sys.platform != "win32" and themes.chosen() == "auto":
            in_background(self, themes.system_theme, lambda name: self._use_theme() if name != self._system else None)

    # -------------------------------------------------------------- used by the pages
    def open_page(self, name):
        self.navigation.setCurrentRow(list(self.pages).index(name))

    def change(self, **new):
        """Save settings and tell the pages."""
        before, self.s = self.s, replace(load(), **new)
        save(self.s)
        if (before.language, before.theme) != (self.s.language, self.s.theme):
            self._build(list(self.pages)[self._stack.currentIndex()])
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
