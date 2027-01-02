"""What the pages of the window share."""

from __future__ import annotations

import html
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QProcess, QRectF, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from nightfathom import themes
from nightfathom.i18n import _, number, percent
from nightfathom.page import hours, in_bed, moment
from nightfathom.storage import runs


# ------------------------------------------------------------------ other processes and threads
def python(window=False) -> str:
    """The Python that runs this program. In Windows there are two, and only one of them opens a console window."""
    own = Path(sys.executable)
    other = own.with_name("pythonw.exe" if window else "python.exe")
    return str(other if sys.platform == "win32" and other.exists() else own)


def start_night(command: str) -> subprocess.Popen:
    """"night" or "record" in a process of its own, which goes on when the window is closed."""
    options = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32"
               else {"start_new_session": True})
    return subprocess.Popen([python(window=True), "-m", "nightfathom", command], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)


def open_file(path: Path):
    """In the program that the system has for it: browser, PowerPoint, file manager."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class Commands(QObject):
    """Runs commands one after the other, like a person in a terminal would."""

    busy = Signal(str)                                   # what is being done, empty when everything is done
    problem = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._waiting, self._process = [], None

    def run(self, text, *arguments, done=None):
        self._waiting.append((text, [str(argument) for argument in arguments], done))
        if not self._process:
            self._next()

    def _next(self):
        if not self._waiting:
            self._process = None
            self.busy.emit("")
            return
        text, arguments, done = self._waiting.pop(0)
        self.busy.emit(text)
        self._process = process = QProcess(self)
        process.finished.connect(lambda code, _how: self._finished(process, code, done))
        process.start(python(), ["-m", "nightfathom", "--no-open", *arguments])

    def _finished(self, process, code, done):
        output, errors = (bytes(part.data()).decode("utf-8", "replace").replace("\r\n", "\n").strip()
                          for part in (process.readAllStandardOutput(), process.readAllStandardError()))
        process.deleteLater()
        if code:
            self.problem.emit(f"{output}\n{errors}".strip())
        elif done:
            done(output)
        self._next()

    def stop(self):
        self._waiting.clear()
        if self._process:
            self._process.finished.disconnect()
            self._process.kill()
            self._process.waitForFinished(3000)


class _Job(QThread):
    result = Signal(object)

    def __init__(self, work, parent):
        super().__init__(parent)
        self._work = work

    def run(self):
        try:
            self.result.emit(self._work())
        except (Exception, SystemExit) as error:
            self.result.emit(error)


def in_background(window, work, done):
    """Call work() in a thread and then done(result) here. If work fails, the result is the error."""
    job = _Job(work, window)                             # not the page: that may be gone before the work is done
    job.result.connect(done)
    job.finished.connect(job.deleteLater)
    job.start()


# ------------------------------------------------------------------ widgets
def label(text="", size=1.0, bold=False, wrap=False, quiet=False) -> QLabel:
    """size: compared with the normal font."""
    widget = QLabel(text)
    font = widget.font()
    font.setPointSizeF(font.pointSizeF() * size)
    font.setBold(bold)
    widget.setFont(font)
    widget.setWordWrap(wrap)
    if quiet:
        widget.setForegroundRole(widget.foregroundRole().PlaceholderText)
    return widget


def scrolling(page) -> QVBoxLayout:
    """The column for everything on a page that may be higher than the window."""
    content, area = QWidget(), QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
    column = QVBoxLayout(content)
    area.setWidget(content)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(area)
    return column


class Link(QLabel):
    """Opens a web page in the browser."""

    def __init__(self, text, address):
        super().__init__()
        self.address, self._text = address, text
        self.setOpenExternalLinks(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)                # with the keyboard as well
        self.setToolTip(address)
        self._write()

    def _write(self):
        self.setText(f'<a href="{self.address}" style="color:{self.palette().link().color().name()}">{html.escape(self._text)}</a>')

    def changeEvent(self, event):
        """Qt keeps the color that the link had when the text was set, also when the system turns dark."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._write()

    def focusInEvent(self, event):
        """With the key Tab the link is chosen at once. Qt would stop at the label first."""
        super().focusInEvent(event)
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            super().focusNextPrevChild(True)

    def focusNextPrevChild(self, forward):
        """There is only one link, so go on to the next widget. Qt would never get past the link on the way back."""
        return QWidget.focusNextPrevChild(self, forward)


def colors(widget) -> dict:
    """Our colors for charts, light or dark like the window itself."""
    name = "dark" if widget.palette().window().color().lightness() < 128 else "light"
    return themes.THEMES[("contrast-" if themes.chosen().startswith("contrast") else "") + name]


class Figures(QWidget):
    """Key figures of a night next to each other, with the course of the night below."""

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        names = (_("in bed"), _("calm"), _("breaths per minute"), _("breathing pauses"))
        self._values = [label(size=1.6, bold=True) for _name in names]
        for column, (value, name) in enumerate(zip(self._values, names)):
            grid.addWidget(value, 0, column)
            grid.addWidget(label(name, quiet=True), 1, column)
            grid.setColumnStretch(column, 1)
        self.strip = Strip()
        grid.addWidget(self.strip, 2, 0, 1, len(names))

    def show_night(self, r: dict):
        texts = (hours(r["in_bed_min"]), percent(r["calm_percent"]), number(r["breathing"]["median"]), str(len(r["pauses"])))
        for value, text in zip(self._values, texts):
            value.setText(text)
        self.strip.show_night(r)


class Strip(QWidget):
    """The night from lying down to getting up: calm and restless, above it breathing pauses, below it likely REM sleep."""

    def __init__(self):
        super().__init__()
        self._r = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(400, 44 + self.fontMetrics().height())

    def show_night(self, r):
        self._r = r
        self.setAccessibleName(_("Timeline of the night"))
        self.update()

    def paintEvent(self, _event):
        if not self._r:
            return
        r, color, painter = self._r, colors(self), QPainter(self)
        (first, last), start = in_bed(r), moment(r["start"])
        x = lambda when: (self.width() - 1) * ((when - first) / (last - first) if last > first else 0)
        at = lambda segment: start + timedelta(seconds=int(segment) * r["segment_s"])
        bar = lambda a, b, top, height, name, least=1.0: painter.fillRect(
            QRectF(x(a), top, max(x(b) - x(a), least), height), QColor(color[name]))
        for mark, name, least in (("cr", "calm", 1.0), ("r", "restless", 1.5)):
            for a, b in runs([letter in mark for letter in r["status"]]):
                bar(at(a), at(b), 12, 18, name, least)
        for dream in r["dreams"]:
            bar(moment(dream["start"]), moment(dream["end"]), 33, 6, "dream")
        for pause in r["pauses"]:
            bar(moment(pause["time"]), moment(pause["time"]), 3, 7, "ink", 3)
        painter.setPen(self.palette().placeholderText().color())
        hour, width = first.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1), self.fontMetrics().horizontalAdvance("00:00")
        while hour < last:
            if width < x(hour) < self.width() - width:
                painter.drawText(QRectF(x(hour) - width, 42, 2 * width, self.fontMetrics().height()), Qt.AlignmentFlag.AlignCenter, f"{hour:%H:%M}")
            hour += timedelta(hours=1)
