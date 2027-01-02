"""Second page: all nights, the report of the chosen one, and everything that can be made from them."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from nightfathom.i18n import _, evening, number, percent
from nightfathom.page import evening_of, hours
from nightfathom.ui.tools import label, open_file

RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class Picture(QWidget):
    """An image as large as there is room for it."""

    def __init__(self):
        super().__init__()
        self._image, self._file = QPixmap(), None
        self.setMinimumSize(320, 240)

    def sizeHint(self):
        return QSize(680, 500)

    def show_file(self, file: Path | None):
        self._file = file if file and file.exists() else None
        self._image = QPixmap(str(self._file)) if self._file else QPixmap()
        self.setToolTip(_("Double-click for the full size") if self._file else "")
        self.update()

    def paintEvent(self, _event):
        if self._image.isNull():
            return
        ratio = self.devicePixelRatioF()
        size = self._image.size().scaled(self.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio)
        small = self._image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter = QPainter(self)
        painter.drawPixmap(QRect((self.width() - round(size.width() / ratio)) // 2, 0, round(size.width() / ratio), round(size.height() / ratio)), small)

    def mouseDoubleClickEvent(self, _event):
        if self._file:
            open_file(self._file)


class Nights(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window, self._nights = window, []
        layout = QVBoxLayout(self)

        self.overview = self._button(_("Overview in the browser"), lambda: self._make(_("Updating the overview"), "overview"))
        self.table_file = self._button(_("Table for Excel"), lambda: self._make(_("Writing the table"), "export", "--format", "csv"))
        self.doctor = self._button(_("Summary for your doctor"), lambda: self._make(_("Writing the summary"), "doctor"))
        layout.addLayout(self._row(label(_("All nights"), 1.3, bold=True), None, self.overview, self.table_file, self.doctor))

        self.empty = label(_("There are no nights yet. As soon as the first one is recorded and analyzed, it appears here."), wrap=True)
        layout.addWidget(self.empty)
        self.list = QTreeWidget(rootIsDecorated=False, alternatingRowColors=True, uniformRowHeights=True)
        self.list.setHeaderLabels([_("Evening"), _("In bed"), _("Calm"), _("Breaths/min"), _("Pauses")])
        for column in range(1, 5):
            self.list.headerItem().setTextAlignment(column, RIGHT)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.list.header().setStretchLastSection(True)
        self.list.currentItemChanged.connect(lambda *_items: self._show())
        self.picture = Picture()
        self.splitter = QSplitter()
        self.splitter.addWidget(self.list)
        self.splitter.addWidget(self.picture)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([400, 660])
        layout.addWidget(self.splitter, 1)
        layout.addStretch(0)

        self.title = label(bold=True)
        self.powerpoint = self._button("PowerPoint", lambda: self._presentation("pptx"))
        self.pdf = self._button("PDF", lambda: self._presentation("pdf"))
        self.export = self._button(_("Export to a folder…"), self._export)
        self.again = self._button(_("Analyze again"), self._analyze)
        self.folder = self._button(_("Show the folder"), lambda: open_file(self.chosen()))
        self._one = [self.title, self.powerpoint, self.pdf, self.export, self.again, self.folder]
        layout.addLayout(self._row(self.title, None, *self._one[1:]))

    def _button(self, text, action) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(action)
        return button

    def _row(self, *widgets) -> QHBoxLayout:
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(widget) if widget else row.addStretch()
        return row

    # -------------------------------------------------------------- what is shown
    def nights_changed(self, nights):
        before = self.chosen()
        self._nights = nights[::-1]                      # the newest on top
        self.list.clear()
        for _folder, r in self._nights:
            item = QTreeWidgetItem([evening(evening_of(r)), hours(r["in_bed_min"], unit=False), percent(r["calm_percent"]),
                                    number(r["breathing"]["median"]), str(len(r["pauses"]))])
            item.setSizeHint(4, QSize(0, round(1.7 * self.fontMetrics().height())))       # the last column takes the rest of the width anyway
            for column in range(1, 5):
                item.setTextAlignment(column, RIGHT)
            self.list.addTopLevelItem(item)
        for widget in (self.splitter, self.overview, self.table_file, self.doctor, *self._one):
            widget.setVisible(bool(nights))
        self.empty.setVisible(not nights)
        folders = [folder for folder, _r in self._nights]
        if folders:
            self.list.setCurrentItem(self.list.topLevelItem(folders.index(before) if before in folders else 0))

    def settings_changed(self):
        pass

    def chosen(self) -> Path | None:
        row = self.list.indexOfTopLevelItem(self.list.currentItem()) if self.list.currentItem() else -1
        return self._nights[row][0] if 0 <= row < len(self._nights) else None

    def _show(self):
        folder = self.chosen()
        self.picture.show_file(folder / "report.png" if folder else None)
        self.title.setText(self.list.currentItem().text(0) if folder else "")

    # -------------------------------------------------------------- what can be done
    def _make(self, text, *command):
        """A command that prints the file it has written, perhaps among other lines. Open it."""
        def done(output):
            file = next((line for line in output.splitlines() if Path(line).is_file()), None)
            open_file(Path(file)) if file else self._window.problem(output)

        self._window.commands.run(text, *command, done=done)

    def _presentation(self, kind):
        file = self.chosen() / f"presentation.{kind}"
        if file.exists():
            open_file(file)
        else:
            self._make(_("Writing the presentation"), "export", self.chosen(), "--format", kind)

    def _export(self):
        target = QFileDialog.getExistingDirectory(self, _("Where should presentation, images and table go?"))
        if target:
            self._window.commands.run(_("Exporting"), "export", self.chosen(), "--format", "pptx", "pdf", "png", "csv", "--to", target,
                                      done=lambda _output: open_file(Path(target)))

    def _analyze(self):
        self._window.commands.run(_("Analyzing the night"), "analyze", self.chosen(), done=lambda _output: self._window.nights_changed())
