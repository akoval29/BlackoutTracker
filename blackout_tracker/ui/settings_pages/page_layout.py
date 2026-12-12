"""Shared layout primitives for settings pages."""
from blackout_tracker.ui.theme import SETTINGS_CAPTION_STYLE
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.theme import DIVIDER_COLOR, GRADIENT_DIVIDER_STYLE, JOURNAL_SCROLLBAR_STYLE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QSizePolicy, QButtonGroup, QScrollArea
from blackout_tracker.ui.components.side_selector import direction_icon

CONTROL_HEADING_STYLE = 'color: #86e9cf; font-size: 14px; font-weight: 600;'

def section(self, name, order):
    card = QFrame()
    card.setObjectName('settingsSection')
    card.setStyleSheet('#settingsSection { background: #304158; border: 1px solid #4a607c; border-radius: 10px; }')
    card_layout = QVBoxLayout(card)
    card_layout.setContentsMargins(12, 12, 12, 12)
    card_layout.setSpacing(10)
    if order not in (0, 4):
        header = QHBoxLayout()
        header.setSpacing(8)
        label = QLabel(name)
        label.setStyleSheet(CONTROL_HEADING_STYLE if order in (1, 2, 3, 5, 6)
                           else 'color: #e4edf9; font-size: 14px; font-weight: 600;')
        if order in (1, 2, 3, 5, 6):
            label.setMinimumHeight(30)
        header.addWidget(label)
        card_layout.addLayout(header)
        if order in (1, 2, 3, 5, 6):
            divider = QFrame()
            divider.setFixedHeight(1)
            divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
            card_layout.addWidget(divider)
        self.section_headers[order] = header
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setStyleSheet('QScrollArea { background: transparent; border: none; }' + JOURNAL_SCROLLBAR_STYLE)
    scroll.verticalScrollBar().setSingleStep(32)
    scroll.verticalScrollBar().valueChanged.connect(self.dismiss_selector_menus)
    scroll.setAccessibleName(name)
    content = QWidget()
    content.setStyleSheet('background: transparent;')
    body = QVBoxLayout(content)
    body.setContentsMargins(0, 0, 8, 0)
    body.setSpacing(10)
    body.setAlignment(Qt.AlignmentFlag.AlignTop)
    scroll.setWidget(content)
    card_layout.addWidget(scroll, 1)
    self.section_scrolls[order] = scroll
    self.section_cards[order] = card
    self.root_layout.insertWidget(self.root_layout.indexOf(self.error), card, 1)
    card.setVisible(order == self.tabs.currentIndex())
    return body

def footer(body, *widgets):
    body.addStretch(1)
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
    body.addWidget(line)
    for widget in widgets:
        widget.setStyleSheet(SETTINGS_CAPTION_STYLE)
        body.addWidget(widget)

def group(body, title, help_text=None):
    heading = QHBoxLayout()
    heading.setContentsMargins(0, 4, 0, 2)
    heading.setSpacing(10)
    def line(start, end):
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet('border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, '
                             f'stop:0 {start}, stop:1 {end});')
        heading.addWidget(divider, 1)
    line('transparent', DIVIDER_COLOR)
    label = QLabel(title)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet(f'color: {DIVIDER_COLOR}; font-size: 12px; font-weight: 600;')
    heading.addWidget(label)
    if help_text:
        info = QPushButton('ⓘ')
        info.setFixedSize(26, 26)
        info.setStyleSheet('QPushButton { background: transparent; border: none; padding: 0; color: #aabbd0; }')
        info.setToolTip(help_text)
        info.setAccessibleName(help_text)
        from PySide6.QtWidgets import QToolTip
        info.clicked.connect(lambda: QToolTip.showText(info.mapToGlobal(info.rect().bottomLeft()), help_text, info))
        heading.addWidget(info)
    line(DIVIDER_COLOR, 'transparent')
    body.addLayout(heading)
    return heading

def switch_row(body, title, control, compact=False):
    row = QHBoxLayout()
    row.setSpacing(8)
    label = QLabel(title)
    label.setWordWrap(True)
    label.setStyleSheet('font-size: 12px;')
    label.setBuddy(control)
    row.addWidget(label, 0 if compact else 1)
    row.addWidget(control)
    if compact:
        row.addStretch(1)
    body.addLayout(row)

def inline_choices(self, body, selector, titles=None, directions=False):
    # Retain the selector's data/signals as the shared preference model.
    selector.hide()
    grid = QGridLayout()
    grid.setSpacing(8)
    buttons = QButtonGroup(self)
    for index in range(selector.count()):
        title = titles[index] if titles else selector.itemText(index)
        button = QPushButton(title)
        button.setCheckable(True)
        button.setAccessibleName(f'{selector.accessibleName()}: {selector.itemText(index)}')
        button.setMinimumHeight(34)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setStyleSheet('QPushButton { font-size: 12px; padding: 6px 4px; }')
        if directions:
            button.setIcon(direction_icon(selector.itemData(index)))
        buttons.addButton(button, index)
        grid.addWidget(button, index // 3, index % 3)
        grid.setColumnStretch(index % 3, 1)

    def sync(*_):
        buttons.setExclusive(False)
        for index, button in enumerate(buttons.buttons()):
            button.setChecked(index == selector.currentIndex())
        buttons.setExclusive(True)

    def choose(index):
        selector.setCurrentIndex(index)
        selector.activated.emit(index)

    buttons.idClicked.connect(choose)
    selector.currentIndexChanged.connect(sync)
    sync()
    body.addLayout(grid)
    return buttons, sync
