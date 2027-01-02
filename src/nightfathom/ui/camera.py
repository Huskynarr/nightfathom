"""Third page: align the camera, choose the part of the image that counts, take a test image while lying down."""

from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget

from nightfathom import status
from nightfathom.camera import GRID, CameraError, new_camera
from nightfathom.i18n import _, number
from nightfathom.settings import WHOLE_IMAGE, target_folder
from nightfathom.ui.tools import label

ROWS, COLUMNS = GRID
# Dark blue is close, almost white is far away, orange is no measurement. The same as in the command "preview"
STEPS = np.array([(8, 48, 107), (33, 113, 181), (107, 174, 214), (198, 219, 239), (247, 251, 255)], float)
NEAR_TO_FAR = np.stack([np.interp(np.linspace(0, 4, 256), np.arange(5), STEPS[:, i]) for i in range(3)], axis=1).astype(np.uint8)
NOTHING = (255, 201, 174)


def picture(depth: np.ndarray) -> QImage:
    """Depth image in mm as a colored picture."""
    valid = depth > 0
    low, high = np.percentile(depth[valid], [2, 98]) if valid.any() else (0, 1)
    pixels = NEAR_TO_FAR[np.clip((depth - float(low)) / max(high - low, 1) * 255, 0, 255).astype(np.uint8)]
    pixels[~valid] = NOTHING
    height, width = depth.shape
    return QImage(pixels.tobytes(), width, height, 3 * width, QImage.Format.Format_RGB888).copy()


class CameraThread(QThread):
    frame = Signal(object)
    failed = Signal(str)

    def run(self):
        camera = new_camera(live=True)
        try:
            camera.open()
            while not self.isInterruptionRequested():
                depth = camera.depth_image()
                if depth is not None and depth.any():
                    self.frame.emit(depth)
        except (CameraError, SystemExit) as error:
            self.failed.emit(str(error))
        finally:
            camera.close()


class DepthView(QWidget):
    """The depth image with the part that counts. Drag the mouse to choose another part."""

    area_chosen = Signal(tuple)

    def __init__(self):
        super().__init__()
        self._image, self._from, self._to, self.area, self.words = None, None, None, WHOLE_IMAGE, ""
        self.setMinimumSize(320, 288)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def sizeHint(self):
        return QSize(640, 576)

    def show_image(self, image: QImage | None):
        self._image = image
        self.update()

    def _frame(self) -> QRectF:
        """Where the image is: as large as possible, centered, 40 : 36."""
        size = QSize(COLUMNS, ROWS).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())

    def _cell(self, point: QPointF, up=False):
        frame = self._frame()
        x, y = (point.x() - frame.x()) / frame.width() * COLUMNS, (point.y() - frame.y()) / frame.height() * ROWS
        return min(max(int(x) + up, up), COLUMNS - 1 + up), min(max(int(y) + up, up), ROWS - 1 + up)

    def _dragged(self) -> tuple:
        """The part between the two ends of the mouse movement, in whole tiles."""
        left, right = sorted((self._from.x(), self._to.x()))
        top, bottom = sorted((self._from.y(), self._to.y()))
        return *self._cell(QPointF(left, top)), *self._cell(QPointF(right, bottom), up=True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._image:
            self._from = self._to = event.position()

    def mouseMoveEvent(self, event):
        if self._from:
            self._to = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        if not self._from:
            return
        self._to = event.position()
        area, self._from = self._dragged(), None
        if area[2] - area[0] >= 4 and area[3] - area[1] >= 4:                # a click is not a choice
            self.area = area
            self.area_chosen.emit(area)
        self.update()

    def paintEvent(self, _event):
        painter, frame = QPainter(self), self._frame()
        painter.fillRect(frame, self.palette().base())
        if self._image:
            painter.drawImage(frame, self._image)
            c0, r0, c1, r1 = self._dragged() if self._from else self.area
            w, h = frame.width() / COLUMNS, frame.height() / ROWS
            inside = QRectF(frame.x() + c0 * w, frame.y() + r0 * h, (c1 - c0) * w, (r1 - r0) * h)
            shade = QColor(0, 0, 0, 120)
            for part in (QRectF(frame.left(), frame.top(), frame.width(), inside.top() - frame.top()),
                         QRectF(frame.left(), inside.bottom(), frame.width(), frame.bottom() - inside.bottom()),
                         QRectF(frame.left(), inside.top(), inside.left() - frame.left(), inside.height()),
                         QRectF(inside.right(), inside.top(), frame.right() - inside.right(), inside.height())):
                painter.fillRect(part, shade)
            painter.setPen(QPen(QColor("white"), 2))
            painter.drawRect(inside.adjusted(1, 1, -1, -1))
        if self.words:
            font = painter.font()
            font.setPointSizeF(font.pointSizeF() * (4 if self._image else 1))
            painter.setFont(font)
            if self._image:                              # a countdown on top of the image
                painter.fillRect(frame, QColor(0, 0, 0, 90))
            painter.setPen(QColor("white") if self._image else self.palette().text().color())
            painter.drawText(frame.adjusted(20, 20, -20, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.words)


class Camera(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window, self._thread, self._shoot_at = window, None, None
        layout = QVBoxLayout(self)
        layout.addWidget(label(_("Camera"), 1.8, bold=True))
        layout.addWidget(label(_("The upper body should be in the middle, 1 to 2 m away and seen at an angle from above. Dark is close, orange is no "
                                 "measurement, and that is normal in the corners."), wrap=True))
        self.view = DepthView()
        self.view.area = window.s.area
        self.view.area_chosen.connect(lambda area: window.change(area=area))
        layout.addWidget(self.view, 1)
        self.distance = label(bold=True)
        self.area_text = label(wrap=True)
        row = QHBoxLayout()
        row.addWidget(self.distance)
        row.addWidget(self.area_text, 1)
        layout.addLayout(row)

        self.power = QPushButton(_("Start the camera"))
        self.power.clicked.connect(self._switch)
        self.whole = QPushButton(_("Use the whole image"))
        self.whole.clicked.connect(lambda: window.change(area=WHOLE_IMAGE))
        self.shoot = QPushButton(_("Test image in"))
        self.shoot.setToolTip(_("Time to lie down. You hear a sound when the image is taken, and it stays here until you look at it."))
        self.shoot.clicked.connect(self._countdown)
        self.seconds = QSpinBox(minimum=0, maximum=600, singleStep=10, value=60, suffix=" s")
        self.seconds.setAccessibleName(_("Seconds until the test image"))
        row = QHBoxLayout()
        for widget in (self.power, self.shoot, self.seconds):
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(self.whole)
        layout.addLayout(row)
        self._timer = QTimer(self, interval=200)
        self._timer.timeout.connect(self._tick)
        self.settings_changed()
        self._show_state(_("The camera is off."))

    # -------------------------------------------------------------- camera
    def _switch(self):
        self.stop() if self._thread else self.start()

    def start(self):
        if status.read():
            self._show_state(_("A night is running and needs the camera. Stop it first."))
            return
        self._show_state(_("The camera is starting …"))
        self._thread = CameraThread(self)
        self._thread.frame.connect(self._show)
        self._thread.failed.connect(self._failed)
        self._thread.start()
        self._timer.start()
        self.power.setText(_("Stop the camera"))

    def stop(self, text=None):
        thread, self._thread = self._thread, None
        if thread:
            thread.frame.disconnect()
            thread.requestInterruption()
            thread.wait(12000)
            thread.deleteLater()
        self._shoot_at = None
        self._timer.stop()
        self.power.setText(_("Start the camera"))
        if text is not None or not self.view._image:
            self._show_state(text or _("The camera is off."))
        else:
            self.view.words = ""                         # the last image stays
            self.view.update()

    def _failed(self, text):
        self.view.show_image(None)
        self.stop(text)

    def _show_state(self, text):
        self.view.show_image(None)
        self.view.words = text
        self.distance.setText("")

    def _show(self, depth):
        if not self._thread:                             # was still on its way when the camera was stopped
            return
        self._last = depth
        if not self._shoot_at:
            self.view.words = ""
        self.view.show_image(picture(depth))
        middle = depth[124:164, 140:180]
        middle = middle[middle > 0]
        self.distance.setText(_("Distance in the middle: {meters} m", meters=number(float(np.median(middle)) / 1000, 2) if middle.size else "–"))

    # -------------------------------------------------------------- test image
    def _countdown(self):
        if not self._thread:
            self.start()
        if self._thread:
            self._shoot_at = time.monotonic() + self.seconds.value()

    def _tick(self):
        if status.read():                                # started at the chosen time, and only one of the two can have the camera
            self.stop(_("The night has begun and needs the camera."))
        if not self._shoot_at:
            return
        left = self._shoot_at - time.monotonic()
        if left > 0:
            self.view.words = f"{left:.0f}"
            self.view.update()
        elif self.view._image:
            for pause in (0, 400):
                QTimer.singleShot(pause, QApplication.beep)
            self.stop()
            file = target_folder(self._window.s) / "depth.png"
            picture(self._last).scaled(960, 864).save(str(file))
            self.distance.setText(_("Test image saved: {file}", file=file))

    def hideEvent(self, event):
        """Another page: nobody is looking any more, and the night may need the camera."""
        super().hideEvent(event)
        if self._thread and not event.spontaneous():
            self.stop()

    # -------------------------------------------------------------- news from the window
    def settings_changed(self):
        self.view.area = self._window.s.area
        self.view.update()
        whole = self._window.s.area == WHOLE_IMAGE
        self.area_text.setText(_("The whole image counts. Drag the mouse over a part of it if something else moves beside the bed.") if whole else
                               _("Only the part inside the frame counts."))
        self.whole.setEnabled(not whole)

    def nights_changed(self, _nights):
        pass
