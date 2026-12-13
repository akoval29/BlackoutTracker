"""Selectable snapshots rendered by the actual countdown widget."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy
from blackout_tracker.ui.widgets.countdown_widget import CountdownWidget


def widget_style_snapshots(styles):
    widget = CountdownWidget(preview=True)
    try:
        snapshots = {}
        for style in styles:
            widget.air_indicator.present('active' if style in ('air_capsule', 'air_card') else 'clear')
            widget.present('До відключення', '01:24:36', '#5ee0af', style=style)
            snapshots[style] = widget.grab()
        return snapshots
    finally:
        widget.deleteLater()


class WidgetStylePreview(QAbstractButton):
    def __init__(self, title, snapshot, parent=None):
        super().__init__(parent)
        self.snapshot = snapshot
        self.setCheckable(True)
        self.setAccessibleName(f'Оформлення віджета: {title}')
        self.setToolTip(title)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setBrush(QColor('#284e49' if self.isChecked() else '#26364a'))
        edge = '#72e0bd' if self.isChecked() else '#536780'
        if self.hasFocus() or self.underMouse():
            edge = '#c6fff0'
        painter.setPen(QPen(QColor(edge), 2 if self.isChecked() or self.hasFocus() else 1))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)
        size = self.snapshot.deviceIndependentSize()
        ratio = min(1.0, max(1, self.width() - 16) / size.width(), (self.height() - 16) / size.height())
        target = QRectF(0, 0, size.width() * ratio, size.height() * ratio)
        target.moveCenter(QRectF(self.rect()).center())
        painter.drawPixmap(target, self.snapshot, QRectF(self.snapshot.rect()))
