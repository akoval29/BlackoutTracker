from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
import math
from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QEvent
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QRegion
from blackout_tracker.ui.components.panel_animation import create_panel_animation, arrange_reveal
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QWidget, QScrollArea,
    QGridLayout, QStylePainter, QStyleOptionComboBox, QStyle)


def direction_icon(position):
    position = {'top-center': 'top', 'bottom-center': 'bottom'}.get(position, position)
    dx, dy = {'top-left': (-1, -1), 'top': (0, -1), 'top-right': (1, -1),
              'bottom-left': (-1, 1), 'bottom': (0, 1), 'bottom-right': (1, 1)}[position]
    length = math.hypot(dx, dy)
    dx, dy = dx / length, dy / length
    image = QPixmap(16, 16)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor('#f2f6fc'), 1.5))
    tip = QPointF(8 + dx * 6, 8 + dy * 6)
    painter.drawLine(QPointF(8 - dx * 5, 8 - dy * 5), tip)
    for side in (-1, 1):
        painter.drawLine(tip, QPointF(tip.x() - dx * 4 + side * dy * 3,
                                     tip.y() - dy * 4 - side * dx * 3))
    painter.end()
    return QIcon(image)


class SelectorPopup(QFrame):
    def __init__(self, selector):
        super().__init__(selector, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.selector = selector
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName('choiceCanvas')
        self.setStyleSheet('#choiceCanvas { background: transparent; }')
        self.clip = QFrame(self)
        self.clip.setObjectName('choiceMenu')
        self.clip.setStyleSheet('#choiceMenu { background: #2b394c; border: 1px solid #60758f; border-top-left-radius: 14px; }')
        self.scroll = QScrollArea(self.clip)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.buttons = []
        self.target = QRect()
        self.closing = False
        self.reveal = 0.0
        self.reveal_start = 0.0
        self.reveal_end = 0.0
        self.panel_animation = create_panel_animation(self, self.animate_panel)
        self.panel_animation.finished.connect(self.finished)

    def open_choices(self):
        selector = self.selector
        panel = selector.panel
        owner = panel.window()
        # Settings can be reparented into a scrolled page after construction.
        # Bind the native popup to the final window before using global geometry.
        if self.parentWidget() is not owner:
            self.setParent(owner, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        main = getattr(owner, 'main_panel', panel)
        anchor = getattr(owner, 'drawer_clip', panel)
        main_top = main.mapToGlobal(QPoint()).y()
        area = anchor.screen().availableGeometry()
        height_limit = max(1, min(main.height(), area.height()))
        row_height = 36
        rows = max(1, (height_limit - 24) // row_height)
        columns = max(1, math.ceil(selector.count() / rows))
        cell_width = max(76, max((selector.fontMetrics().horizontalAdvance(selector.itemText(i))
                                  for i in range(selector.count())), default=80) + (48 if getattr(selector, "menu_columns", None) else 28))
        edge = anchor.mapToGlobal(QPoint()).x()
        available_width = max(1, edge - area.left())
        columns = min(columns, max(1, available_width // cell_width))
        if getattr(selector, 'menu_columns', None):
            columns = selector.menu_columns
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(4)
        self.buttons = []
        for index in range(selector.count()):
            button = QPushButton(selector.itemText(index))
            if getattr(selector, 'menu_columns', None):
                button.setIcon(direction_icon(selector.itemData(index)))
            button.setCheckable(True)
            button.setChecked(index == selector.currentIndex())
            button.setFixedHeight(32)
            button.setStyleSheet('QPushButton { padding: 4px 8px; font-size: 12px; }')
            button.clicked.connect(lambda checked=False, i=index: self.choose(i))
            grid.addWidget(button, index // columns, index % columns)
            self.buttons.append(button)
        for column in range(columns):
            grid.setColumnStretch(column, 1)
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.scroll.setWidget(body)
        height = min(height_limit, math.ceil(selector.count() / columns) * row_height + 24)
        width = min(area.width(), columns * cell_width + 12)
        # On narrow screens the menu stays usable through scrolling.
        width = min(width, available_width) if available_width >= 76 else min(width, area.width())
        x = max(area.left(), edge - width)
        y = selector.mapToGlobal(QPoint()).y()
        y = max(area.top(), main_top, min(y, main_top + main.height() - height, area.bottom() - height + 1))
        self.target = QRect(x, y, width, height)
        self.panel_animation.stop()
        self.closing = False
        self.reveal_start = self.reveal if self.isVisible() else 0.0
        self.reveal_end = width
        # Keep the native canvas fixed, exactly as for the main side panels.
        self.setGeometry(self.target)
        self.animate_panel(0.0)
        self.show()
        # Native window creation can apply an owner's default placement.
        # Reassert the screen-space target before the first visible frame.
        self.setGeometry(self.target)
        self.panel_animation.setStartValue(0.0)
        self.panel_animation.setEndValue(1.0)
        self.panel_animation.start()

    def showEvent(self, event):
        super().showEvent(event)
        QApplication.instance().installEventFilter(self.selector)

    def hideEvent(self, event):
        QApplication.instance().removeEventFilter(self.selector)
        super().hideEvent(event)

    def choose(self, index):
        self.selector.setCurrentIndex(index)
        self.selector.activated.emit(index)
        self.dismiss()

    def dismiss(self, animated=True):
        if not self.isVisible():
            return
        self.panel_animation.stop()
        self.closing = True
        if not animated:
            self.hide()
            return
        self.reveal_start = self.reveal
        self.reveal_end = 0.0
        self.panel_animation.setStartValue(0.0)
        self.panel_animation.setEndValue(1.0)
        self.panel_animation.start()

    def finished(self):
        if self.closing:
            self.hide()

    def animate_panel(self, progress):
        self.reveal = self.reveal_start + (self.reveal_end - self.reveal_start) * progress
        visible = arrange_reveal(self.clip, self.scroll, self.target.width(), 0,
                                 self.target.width(), self.target.height(), self.reveal)
        # Exclude unrevealed space from both painting and native mouse input.
        region = self.clip.mask().translated(self.clip.pos()) if visible else QRegion(-1, -1, 1, 1)
        self.setMask(region)

    def visible_geometry(self):
        return QRect(self.clip.mapToGlobal(QPoint()), self.clip.size())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)


class SideSelector(QComboBox):
    """Labelled selector with an animated, height-limited choice grid."""

    def __init__(self, label, panel):
        super().__init__(panel)
        self.label = label
        self.display_text = None
        self.panel = panel
        self.menu = SelectorPopup(self)
        self.setAccessibleName(label)
        self.setStyleSheet('QComboBox { font-size: 12px; padding: 9px 7px; }')

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        value = self.currentText() if self.currentIndex() >= 0 else self.placeholderText()
        option.currentText = self.display_text if self.display_text is not None else (f'{self.label}: {value}' if self.label else value)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.showPopup()
            event.accept()
        else:
            super().mousePressEvent(event)

    def showPopup(self):
        if self.menu.isVisible() and not self.menu.closing:
            self.menu.dismiss()
        else:
            self.menu.open_choices()

    def hidePopup(self):
        self.menu.dismiss()
        super().hidePopup()

    def eventFilter(self, watched, event):
        if self.menu.isVisible():
            if event.type() == QEvent.Type.MouseButtonPress:
                point = event.globalPosition().toPoint()
                own_rect = QRect(self.mapToGlobal(QPoint()), self.size())
                if not self.menu.visible_geometry().contains(point) and not own_rect.contains(point):
                    self.menu.dismiss()
            elif event.type() in (QEvent.Type.Hide, QEvent.Type.Move, QEvent.Type.Resize):
                if watched in (self.panel, self.panel.window(), getattr(self.panel.window(), 'main_panel', None),
                               getattr(self.panel.window(), 'drawer_clip', None)):
                    self.menu.dismiss(animated=False)
        return super().eventFilter(watched, event)
