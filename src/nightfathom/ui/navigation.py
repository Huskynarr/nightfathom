"""The list on the left: names of the pages with small drawings."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem

SYMBOLS = {
    "tonight": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z"/>',
    "nights": '<path d="M4 20v-6M9.3 20V5M14.7 20v-9M20 20V8"/>',
    "camera": '<path d="M3 8h4l2-3h6l2 3h4v11H3Z"/><circle cx="12" cy="13" r="3.3"/>',
    "settings": '<path d="M3 7h9M18 7h3M3 17h3M12 17h9"/><circle cx="15" cy="7" r="2.8"/><circle cx="9" cy="17" r="2.8"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5v0"/>',
}


class Navigation(QListWidget):
    def __init__(self, titles: dict[str, str]):
        super().__init__()
        self._names = list(titles)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        height = self.fontMetrics().height()
        self.setIconSize(QSize(round(1.3 * height), round(1.3 * height)))
        for title in titles.values():
            QListWidgetItem(title, self).setSizeHint(QSize(0, round(2.5 * height)))
        self.setFixedWidth(max(map(self.fontMetrics().horizontalAdvance, titles.values())) + 6 * height)
        self._draw()

    def open(self, name: str):
        self.setCurrentRow(self._names.index(name))

    def current(self) -> str:
        return self._names[self.currentRow()]

    def changeEvent(self, event):
        """The drawings have the color of the text beside them, also when the system turns dark in the evening."""
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self._draw()

    def _draw(self):
        for row, name in enumerate(self._names[:self.count()]):
            icon = QIcon()
            for mode, color in ((QIcon.Mode.Normal, self.palette().text()), (QIcon.Mode.Selected, self.palette().highlightedText())):
                image = QPixmap()
                image.loadFromData(f'''<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" stroke-width="2"
                    stroke="{color.color().name()}" stroke-linecap="round" stroke-linejoin="round">{SYMBOLS[name]}</svg>'''.encode(), "SVG")
                icon.addPixmap(image, mode)
            self.item(row).setIcon(icon)
