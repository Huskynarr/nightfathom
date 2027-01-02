"""Fourth page: the settings. Every change is saved right away."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QPushButton, QScrollArea,
                               QSizePolicy, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from nightfathom import desktop
from nightfathom.i18n import _, language_name, languages
from nightfathom.ui.tools import label


class Folder(QWidget):
    """A path with a button to choose another one."""

    def __init__(self, window, field, title):
        super().__init__()
        self._window, self._field, self._title = window, field, title
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.path = label()
        self.path.setTextInteractionFlags(self.path.textInteractionFlags().TextSelectableByMouse)
        self.path.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)          # a long path must not widen the window
        self.button = QPushButton(_("Choose…"))
        self.button.setAccessibleName(f"{title}: {_('Choose…')}")
        self.button.clicked.connect(self._choose)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.path, 1)
        row.addWidget(self.button)

    def _choose(self):
        before = getattr(self._window.s, self._field)
        chosen = QFileDialog.getExistingDirectory(self, self._title, str(before or Path.home()))
        if chosen:
            self._window.change(**{self._field: Path(chosen)})

    def refresh(self):
        value = getattr(self._window.s, self._field)
        self.path.setText(str(value) if value else _("none"))
        self.path.setToolTip(self.path.text() if value else "")


class Preferences(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window, self._forms = window, []
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(label(_("Settings"), 1.8, bold=True))

        form = self._group(column, _("Recordings"))
        self.folder = Folder(window, "folder", _("Folder for the nights"))
        form.addRow(_("Folder"), self.folder)
        self.fallback = Folder(window, "fallback", _("Folder for the nights while the first one is missing"))
        form.addRow(_("If its drive is missing"), self.fallback)
        form.addRow(label(_("Nights that are already recorded stay where they are."), quiet=True, wrap=True))

        form = self._group(column, _("End of the night"))
        self.earliest = self._clock("earliest_end", _("Before that, an empty bed only pauses the recording."))
        form.addRow(_("Not before"), self.earliest)
        self.empty = QSpinBox(minimum=1, maximum=180, suffix=" min")
        self.empty.setToolTip(_("So that a trip to the bathroom does not end the night"))
        self.empty.editingFinished.connect(lambda: self._save(empty_minutes=self.empty.value()))
        form.addRow(_("When the bed has been empty for"), self.empty)
        self.latest = self._clock("latest_end", _("At this time the night ends, even if someone is still in bed."))
        form.addRow(_("At the latest at"), self.latest)

        form = self._group(column, _("Samsung watch"))
        self.watch = Folder(window, "watch_export", _("Folder with the exports of Samsung Health"))
        self.read_watch = QPushButton(_("Import now"))
        self.read_watch.clicked.connect(lambda: window.commands.run(_("Importing sleep stages"), "watch",
                                                                    done=lambda _output: window.nights_changed()))
        self.watch.layout().addWidget(self.read_watch)
        form.addRow(_("Exports"), self.watch)
        form.addRow(label(_("Nightfathom then shows the sleep stages of the watch next to its own. New nights look for them by themselves."),
                          quiet=True, wrap=True))

        form = self._group(column, _("Appearance"))
        self.language = self._choice("language", {"auto": _("Like the system"), **{code: language_name(code) for code in languages()}})
        form.addRow(_("Language"), self.language)
        self.theme = self._choice("theme", {
            "auto": _("Like the system"), "light": _("Light"), "dark": _("Dark"), "contrast-light": _("High contrast, light"),
            "contrast-dark": _("High contrast, dark")})
        form.addRow(_("Colors"), self.theme)
        form.addRow(label(_("Also for reports and for the overview, from the next one on."), quiet=True, wrap=True))
        self.menu = QCheckBox(_("Show Nightfathom in the start menu") if sys.platform == "win32" else _("Show Nightfathom among the apps"))
        self.menu.clicked.connect(self._set_menu)
        form.addRow(self.menu)

        names = [form.itemAt(row, QFormLayout.ItemRole.LabelRole) for form in self._forms for row in range(form.rowCount())]
        names = [item.widget() for item in names if item]
        for name in names:                               # all fields begin at the same place
            name.setMinimumWidth(max(other.sizeHint().width() for other in names) + 12)
        column.addStretch()
        area = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        area.setWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(area)
        self.settings_changed()

    # -------------------------------------------------------------- parts
    def _group(self, column, title) -> QFormLayout:
        box = QGroupBox(title)
        column.addWidget(box)
        self._forms.append(QFormLayout(box, fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow))
        return self._forms[-1]

    def _clock(self, field, hint) -> QTimeEdit:
        edit = QTimeEdit(displayFormat="HH:mm", toolTip=hint)
        edit.editingFinished.connect(lambda: self._save(**{field: edit.time().toPython()}))
        return edit

    def _choice(self, field, names) -> QComboBox:
        box = QComboBox()
        for value, name in names.items():
            box.addItem(name, value)
        box.activated.connect(lambda _row: self._save(**{field: box.currentData()}))
        return box

    def _save(self, **new):
        if any(getattr(self._window.s, name) != value for name, value in new.items()):
            self._window.change(**new)

    def _set_menu(self, on):
        try:
            desktop.add() if on else desktop.remove()
        except OSError as error:
            self._window.problem(str(error))
        self.menu.setChecked(desktop.entry().exists())

    # -------------------------------------------------------------- news from the window
    def settings_changed(self):
        s = self._window.s
        for folder in (self.folder, self.fallback, self.watch):
            folder.refresh()
        self.earliest.setTime(QTime(s.earliest_end.hour, s.earliest_end.minute))
        self.latest.setTime(QTime(s.latest_end.hour, s.latest_end.minute))
        self.empty.setValue(s.empty_minutes)
        self.language.setCurrentIndex(self.language.findData(s.language))
        self.theme.setCurrentIndex(self.theme.findData(s.theme))
        self.read_watch.setVisible(bool(s.watch_export))
        self.menu.setChecked(desktop.entry().exists())

    def nights_changed(self, _nights):
        pass
