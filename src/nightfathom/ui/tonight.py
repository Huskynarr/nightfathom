"""First page: what is going on, start and stop, automatic start, last night, messages."""

from __future__ import annotations

import re
import time
from datetime import datetime

from PySide6.QtCore import QTime, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QPlainTextEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget

from nightfathom import night, schedule, status
from nightfathom.i18n import _
from nightfathom.ui.tools import Figures, in_background, label, start_night


class Tonight(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window, self._process, self._asked, self._running, self._log_time, self._log_size = window, None, None, False, None, 0
        layout = QVBoxLayout(self)
        self.state = label(size=1.8, bold=True)
        self.text = label(wrap=True)
        self.hint = label(_("New here? First choose a folder under Settings, and align the camera under Camera."), bold=True, wrap=True)
        for widget in (self.state, self.text, self.hint):
            layout.addWidget(widget)

        self.start = QPushButton(_("Start the night"))
        self.start.clicked.connect(lambda: self._start("night"))
        self.record = QPushButton(_("Record right away"))
        self.record.setToolTip(_("Without waiting for someone to be in bed, for a test for example"))
        self.record.clicked.connect(lambda: self._start("record"))
        self.stop = QPushButton(_("Stop and analyze"))
        self.stop.clicked.connect(self._stop)
        row = QHBoxLayout()
        for button in (self.start, self.record, self.stop):
            button.setMinimumHeight(round(1.35 * button.sizeHint().height()))
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)

        box = QGroupBox(_("Automatic start"))
        self.daily = QCheckBox(_("Every evening at"))
        self.clock = QTimeEdit(QTime(22, 30))
        self.clock.setDisplayFormat("HH:mm")
        self.clock.setAccessibleName(_("Time of the automatic start"))
        row = QHBoxLayout(box)
        row.addWidget(self.daily)
        row.addWidget(self.clock)
        row.addSpacing(12)
        row.addWidget(label(_("You have to be signed in, the screen may be off."), quiet=True), 1)
        box.setEnabled(False)                            # until we know what is set
        self._schedule_box = box
        layout.addWidget(box)

        self.last_box = QGroupBox(_("Last night"))
        self.figures = Figures()
        show = QPushButton(_("Show the report"))
        show.clicked.connect(lambda: window.open_page("nights"))
        column = QVBoxLayout(self.last_box)
        column.addWidget(self.figures)
        row = QHBoxLayout()
        row.addWidget(show)
        row.addStretch()
        column.addLayout(row)
        layout.addWidget(self.last_box)

        box = QGroupBox(_("Messages"))
        self.messages = QPlainTextEdit(readOnly=True)
        self.messages.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.messages.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.messages.setPlaceholderText(_("Here you can read along what happens at night."))
        QVBoxLayout(box).addWidget(self.messages)
        layout.addWidget(box, 1)

        in_background(window, schedule.current, self._show_schedule)
        timer = QTimer(self, interval=1000)
        timer.timeout.connect(self.refresh)
        timer.start()
        self.refresh()

    # -------------------------------------------------------------- the night
    def _start(self, command):
        file = self._log_file()
        self._log_size = file.stat().st_size if file else 0
        self._process, self._asked = start_night(command), time.monotonic()
        self.refresh()

    def _stop(self):
        night.STOP_FILE.write_text("")
        self.stop.setEnabled(False)

    def refresh(self):
        note = status.read()
        if self._process and self._process.poll() is not None:
            failed, self._process = self._process.returncode, None
            if failed:                                   # no camera, for example
                QTimer.singleShot(0, self, self._tell_why)
        if note or not self._process:                    # from the click to the first sign of life
            self._asked = None
        starting = self._asked is not None and time.monotonic() - self._asked < 60
        state, text = {
            "starting": (_("The night is starting"), ""),
            "waiting": (_("Waiting until someone is in bed"), _("Lie down. The recording begins by itself as soon as someone breathes in the bed.")),
            "recording": (_("The night is being recorded"), _("It ends by itself in the morning, or here.")),
            "analyzing": (_("The night is being analyzed"), _("The report will be ready in one or two minutes.")),
            None: (_("No night is running"), _("Start it when you go to bed. It waits until someone breathes in the bed and ends by itself in the morning.")),
        }[note["state"] if note else "starting" if starting else None]
        if note and note.get("problem"):
            state, text = _("The camera does not work"), note["problem"] + "\n" + _("The night keeps trying and goes on as soon as it works.")
        elif note:
            text += " " + _("You can close this window, the night goes on.")
            if "since" in note:
                state += ", " + _("started at {time}", time=f"{datetime.fromisoformat(note['since']):%H:%M}")
        self.state.setText(state)
        self.text.setText(text)
        idle = not note and not starting
        self.start.setVisible(idle)
        self.record.setVisible(idle)
        self.stop.setVisible(bool(note))
        if self._running and idle:                       # the night is over
            self._window.nights_changed()
        if not note or note["state"] != "recording" or not self._running:
            self.stop.setEnabled(bool(note) and note["state"] != "analyzing")
        self._running = bool(note)
        self._show_messages()

    def _log_file(self):
        files = (folder / "nightfathom.log" for folder in (self._window.s.folder, self._window.s.fallback))
        return next((file for file in files if file.exists()), None)

    def _tell_why(self):
        """The last message since the start. It can have several lines, and every message begins with the time."""
        file = self._log_file()
        news = file.read_bytes()[self._log_size:].decode("utf-8", "replace").replace("\r\n", "\n") if file else ""
        message = re.split(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  ", news, flags=re.MULTILINE)[-1].strip()
        self._window.problem(message or _("The night has ended without a message. In a terminal you can see more:") + "\nnightfathom night")

    def _show_messages(self):
        file = self._log_file()
        changed = file.stat().st_mtime if file else None
        if changed != self._log_time:
            self._log_time = changed
            self.messages.setPlainText("\n".join(file.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]) if file else "")
            self.messages.verticalScrollBar().setValue(self.messages.verticalScrollBar().maximum())

    def nights_changed(self, nights):
        self.hint.setVisible(not nights)
        self.last_box.setVisible(bool(nights))
        if nights:
            self.figures.show_night(nights[-1][1])

    def settings_changed(self):
        self._log_time = None
        self.refresh()

    # -------------------------------------------------------------- automatic start
    def _show_schedule(self, found):
        if isinstance(found, BaseException):
            self._window.problem(str(found))
            found = None
        for widget in (self.daily, self.clock):
            widget.blockSignals(True)
        self.daily.setChecked(bool(found))
        if found:
            self.clock.setTime(QTime(found.hour, found.minute))
        for widget in (self.daily, self.clock):
            widget.blockSignals(False)
        if not self._schedule_box.isEnabled():
            self._schedule_box.setEnabled(True)
            self.daily.toggled.connect(self._set_schedule)
            self.clock.editingFinished.connect(lambda: self.daily.isChecked() and self._set_schedule(True))

    def _set_schedule(self, on):
        clock = self.clock.time().toPython()

        def work():
            schedule.turn_on(clock) if on else schedule.turn_off()
            return schedule.current()

        in_background(self._window, work, self._show_schedule)
