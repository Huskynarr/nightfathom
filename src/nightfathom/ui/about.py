"""Last page: who makes Nightfathom, under which license, and what it is built with."""

from __future__ import annotations

import os

from PySide6.QtCore import QSysInfo
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from nightfathom import __version__, about
from nightfathom.i18n import _
from nightfathom.ui import ICON
from nightfathom.ui.tools import Link, label, scrolling


def report() -> str:
    """All versions in one line, for the form on GitHub. Nothing in it is about the person or the nights."""
    return ", ".join([f"Nightfathom {__version__}", QSysInfo.prettyProductName(), *filter(None, [os.environ.get("XDG_CURRENT_DESKTOP")]),
                      *(f"{name} {number}" for name, number, *_rest in about.built_with() if number)])


def _side_by_side(*widgets) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(round(1.2 * row.fontMetrics().height()))
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch()
    return row


class About(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window = window
        column = scrolling(self)
        column.addWidget(self._head())
        column.addSpacing(self.fontMetrics().height() // 2)
        column.addWidget(self._project())
        column.addWidget(self._dependencies())
        column.addStretch()

    # -------------------------------------------------------------- parts
    def _head(self) -> QWidget:
        picture, words = QLabel(), QVBoxLayout()
        side = 5 * self.fontMetrics().height()
        picture.setPixmap(QIcon(str(ICON)).pixmap(side, side))
        words.addWidget(label("Nightfathom", 1.8, bold=True))
        words.addWidget(label(_("Version {version}", version=__version__)))
        words.addWidget(label(_("Track sleep with a depth camera. Nightly recordings store no camera images."), quiet=True, wrap=True))
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(picture)
        row.addLayout(words, 1)
        return head

    def _project(self) -> QGroupBox:
        box = QGroupBox(_("Project"))
        form = QFormLayout(box)
        form.addRow(_("Source code"), Link(about.REPOSITORY.split("//")[1], about.REPOSITORY))
        form.addRow(_("Authors"), _side_by_side(*(Link(name, f"https://github.com/{name}") for name in about.AUTHORS),
                                                Link(_("everyone who contributed"), f"{about.REPOSITORY}/graphs/contributors")))
        form.addRow(_("License"), _side_by_side(Link(about.LICENSE, f"{about.REPOSITORY}/blob/main/LICENSE"),
                                                label(_("You may use, change and share it."), quiet=True)))
        form.addRow(_("What is new"), Link(_("versions and changes"), f"{about.REPOSITORY}/releases"))
        form.addRow(_("Problems and ideas"), Link(_("report on GitHub"), f"{about.REPOSITORY}/issues/new/choose"))
        return box

    def _dependencies(self) -> QGroupBox:
        box, grid, line = QGroupBox(_("Dependencies")), QGridLayout(), self.fontMetrics().height()
        grid.setHorizontalSpacing(2 * line)
        for row, (name, number, purpose, license, page) in enumerate(about.built_with()):
            grid.addWidget(Link(name, page), row, 0)
            grid.addWidget(label(number or _("not installed"), quiet=not number), row, 1)
            grid.addWidget(label(license), row, 2)
            grid.addWidget(label(purpose, quiet=True), row, 3)
        grid.setColumnStretch(3, 1)
        self.copy = QPushButton(_("Copy for a bug report"))
        self.copy.clicked.connect(self._copy)
        column = QVBoxLayout(box)
        column.addLayout(grid)
        column.addWidget(label(_("The Kinect also needs Microsoft's depth engine, and that is not open source."), quiet=True, wrap=True))
        column.addSpacing(line // 2)
        column.addWidget(_side_by_side(self.copy, label(_("Only versions and system, nothing about you or your nights."), quiet=True)))
        return box

    def _copy(self):
        QGuiApplication.clipboard().setText(report())
        self._window.statusBar().showMessage(_("Copied"), 3000)

    # -------------------------------------------------------------- news from the window
    def settings_changed(self):
        pass

    def nights_changed(self, _nights):
        pass
