"""How the window looks: like the system, unless the settings say something else."""

from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import QProxyStyle, QStyle

from nightfathom import themes


class Outlined(QProxyStyle):
    """Fusion in our own colors. It makes its outlines by darkening the background, and in front of black there is nothing left of them."""

    PARTS = (QStyle.PrimitiveElement.PE_IndicatorCheckBox, QStyle.PrimitiveElement.PE_PanelButtonCommand, QStyle.PrimitiveElement.PE_FrameGroupBox,
             QStyle.PrimitiveElement.PE_Frame)
    CONTROLS = (QStyle.ComplexControl.CC_SpinBox, QStyle.ComplexControl.CC_ComboBox)

    def drawPrimitive(self, part, option, painter, widget=None):
        super().drawPrimitive(part, option, painter, widget)
        if part in self.PARTS:
            self._outline(option, painter)

    def drawComplexControl(self, control, option, painter, widget=None):
        super().drawComplexControl(control, option, painter, widget)
        if control in self.CONTROLS:
            self._outline(option, painter)

    def _outline(self, option, painter):
        focus = option.state & QStyle.StateFlag.State_HasFocus
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen((option.palette.highlight() if focus else option.palette.mid()).color(), 2 if focus else 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
        painter.restore()


class Look:
    native = None                                        # name of the style that Qt chose for this system

    def __init__(self, app):
        self._app, self.system = app, None
        Look.native = Look.native or app.style().name()

    def update(self):
        name, scheme, role = themes.chosen(), Qt.ColorScheme, QPalette.ColorRole
        if name == "auto":
            self.system = themes.system_theme()
            # Qt misses some of the ways in which GNOME can be dark, and it does not try in Windows 10. It knows the contrast modes of Windows
            if self.system == "dark" or (self.system.startswith("contrast") and sys.platform != "win32"):
                name = self.system
        if self._app.style().name() != self.native:
            self._app.setStyle(self.native)
        self._app.setPalette(QPalette())
        self._app.styleHints().setColorScheme(scheme.Dark if name.endswith("dark") else scheme.Light if name.endswith("light") else scheme.Unknown)
        is_dark = self._app.palette().window().color().lightness() < 128
        if name == "auto" or not name.startswith("contrast") and is_dark == name.endswith("dark"):
            return                                       # the system can do it, and it looks most familiar
        palette, color = QPalette(), themes.THEMES[name]
        for key, roles in (("background", (role.Window, role.Base, role.AlternateBase, role.ToolTipBase, role.HighlightedText)),
                           ("tile", (role.Button,)), ("gray", (role.PlaceholderText,)), ("axis", (role.Mid, role.Dark, role.Light, role.Midlight)),
                           ("ink", (role.WindowText, role.Text, role.ButtonText, role.ToolTipText, role.BrightText)),
                           ("breath", (role.Highlight, role.Link, role.Accent))):
            for one in roles:
                palette.setColor(one, color[key])
        self._outlined = Outlined("Fusion")              # Qt does not keep it alive for Python
        self._app.setStyle(self._outlined)
        self._app.setPalette(palette)
