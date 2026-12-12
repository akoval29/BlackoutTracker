"""Readable event cards in an independently scrollable side panel."""
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel
from bisect import bisect_right
from PySide6.QtCore import Qt, QTimer, Signal, QEvent
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea
from blackout_tracker.services.event_journal import describe_day, event_date, event_time
from blackout_tracker.power.regions import REGIONS
from blackout_tracker.ui.theme import GRADIENT_DIVIDER_STYLE, JOURNAL_SCROLLBAR_STYLE


def text_label(text, style):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setStyleSheet(style)
    return label


class EventJournalPanel(QWidget):
    clear_requested = Signal()
    PAGE_SIZE = 20

    def __init__(self):
        super().__init__()
        self.events = None
        self.loaded = 0
        self.visible_cards = {}
        self.heights = {}
        self.card_width = None
        self.rendering = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)
        title = QLabel('Журнал подій')
        title.setStyleSheet('font-size: 20px; font-weight: 600;')
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(title)
        self.caption = QLabel('Подій: 0')
        self.caption.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        header.addWidget(self.caption)
        header.addStretch()
        self.help_button = QPushButton('Довідка')
        self.help_button.setCheckable(True)
        self.help_button.setAccessibleName('Показати або приховати довідку про журнал подій')
        self.help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
        header.addWidget(self.help_button)
        self.clear_button = QPushButton('Очистити журнал')
        self.clear_button.setStyleSheet('font-size: 12px; padding: 6px 8px;')
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.setEnabled(False)
        self.clear_button.clicked.connect(self.clear_requested.emit)
        header.addWidget(self.clear_button)
        layout.addLayout(header)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(line)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color: #f6ad55; font-size: 12px;')
        layout.addWidget(self.error)
        self.history = QScrollArea()
        self.history.setWidgetResizable(True)
        self.history.setFrameShape(QFrame.Shape.NoFrame)
        self.history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.history.setStyleSheet('QScrollArea { background: transparent; border: none; }' + JOURNAL_SCROLLBAR_STYLE)
        self.history.verticalScrollBar().setSingleStep(32)
        self.history.setAccessibleName('Історія подій. Найновіші записи зверху')
        self.body = QWidget()
        self.body.setStyleSheet('background: transparent;')
        content = QVBoxLayout(self.body)
        content.setContentsMargins(0, 0, 8, 0)
        content.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.help_panel = CollapsiblePanel()
        help_text = QLabel(
            '<p><b>Як знайти пропущену подію</b><br>'
            f'Спочатку видно {self.PAGE_SIZE} найновіших записів. Прокрутіть список донизу, щоб побачити старіші події. '
            'Дата й час на картці показують, коли BT записав подію за київським часом. Під час перерви в оновленні даних програма може пропустити деякі події.</p>'
            '<p><b>Що змінилося в графіку</b><br>'
            'Перевірте регіон, чергу й дату графіка. Порівняйте «Було» та «Стало», щоб побачити, які години змінилися. Тут також видно, коли оголосили екстрені відключення або повернулися до графіка. Фактичний час відключення може відрізнятися від плану.</p>'
            '<p><b>Коли почалася тривога</b><br>'
            'У журналі є записи про тривоги й відбої для вибраної території. Якщо джерело вказало час початку тривоги, його видно окремо в картці.</p>'
            '<p><b>Як очистити історію</b><br>'
            'BT зберігає на цьому комп’ютері до 500 останніх записів. «Очистити журнал» видаляє всі записи. Нові події й далі з’являтимуться тут.</p>')
        help_text.setWordWrap(True)
        help_text.setStyleSheet('color: #c0ccdc; font-size: 12px; padding: 8px;')
        self.help_panel.body.addWidget(help_text)
        content.addWidget(self.help_panel)
        self.help_panel.set_expanded(False, animate=False)
        self.help_button.toggled.connect(self.toggle_help)
        self.empty = text_label('Подій ще немає. Тут з’являться зміни графіка, тривоги та відбої.',
                               'color: #c0ccdc; font-size: 13px; padding: 10px 0px;')
        content.addWidget(self.empty)
        self.list_body = QWidget()
        self.list_body.setFixedHeight(0)
        content.addWidget(self.list_body)
        self.history.setWidget(self.body)
        layout.addWidget(self.history, 1)
        self.history.viewport().installEventFilter(self)
        self.history.verticalScrollBar().valueChanged.connect(self.load_older)
        self.help_panel.animation.valueChanged.connect(self.render_cards)

    def load_older(self, value):
        if self.rendering or not self.events or not self.isVisible():
            return
        if value > 0 and value == self.history.verticalScrollBar().maximum():
            self.loaded = min(len(self.events), self.loaded + self.PAGE_SIZE)
        self.render_cards()

    def showEvent(self, event):
        super().showEvent(event)
        self.render_cards()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self, self.render_cards)
        return super().eventFilter(watched, event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.history.verticalScrollBar().setValue(0)
        self.loaded = min(self.PAGE_SIZE, len(self.events or ()))
        self.render_cards()

    def toggle_help(self, expanded):
        if expanded:
            self.history.verticalScrollBar().setValue(0)
        self.help_panel.set_expanded(expanded)

    def refresh(self, journal):
        self.error.setText(journal.error)
        self.error.setVisible(bool(journal.error))
        events = list(reversed(journal.events))
        if self.events == events:
            return
        previous, self.events = self.events, events
        self.caption.setText(f'Подій: {len(events)}')
        self.clear_button.setEnabled(bool(events))
        self.empty.setVisible(not events)
        scrollbar = self.history.verticalScrollBar()
        added = next((i for i, item in enumerate(events) if previous and item is previous[0]), None)
        offset = 0
        if added is None:
            self.loaded = min(len(events), self.PAGE_SIZE)
            self.heights.clear()
            for card in self.visible_cards.values():
                card.hide()
                card.deleteLater()
            self.visible_cards.clear()
            scrollbar.setValue(0)
        else:
            if scrollbar.value():
                offset = added
            self.loaded = min(len(events), max(self.PAGE_SIZE, self.loaded + offset))
            self.heights = {i + added: h for i, h in self.heights.items() if i + added < self.loaded}
            self.visible_cards = {i + added: card for i, card in self.visible_cards.items()}
        self.render_cards(offset=offset)

    def render_cards(self, *_args, offset=0):
        if self.rendering or self.events is None:
            return
        self.rendering = True
        try:
            self._layout_cards(offset)
        finally:
            self.rendering = False

    def _layout_cards(self, offset):
        # Keep native selectable labels, but create widgets only around the viewport.
        bar = self.history.verticalScrollBar()
        viewport = self.history.viewport()
        width = max(1, viewport.width() - 8)
        if width != self.card_width:
            self.card_width = width
            self.heights.clear()
        gap = 10
        positions = [0]
        for i in range(self.loaded):
            estimate = 130 if self.events[i].get('kind') == 'air_alert' else 180
            positions.append(positions[-1] + self.heights.get(i, estimate) + gap)
        top = bar.value() - self.list_body.y()
        first = max(0, bisect_right(positions, top + positions[min(offset, self.loaded)]) - 1)
        first = min(first, max(0, self.loaded - 1))
        start = max(0, first - 1)
        end = min(self.loaded, first + max(3, viewport.height() // 100 + 2))
        if not self.isVisible():
            start = end = 0
        for i in list(self.visible_cards):
            if not start <= i < end:
                card = self.visible_cards.pop(i)
                card.hide()
                card.deleteLater()
        shift = 0
        for i in range(start, end):
            card = self.visible_cards.get(i)
            if card is None:
                try:
                    card = self.event_card(self.events[i])
                except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
                    card = text_label('Запис журналу пошкоджено.', 'color: #ffbd78;')
                    card.setMinimumHeight(100)
                card.setParent(self.list_body)
                card.ensurePolished()
                self.visible_cards[i] = card
            if i not in self.heights:
                self.heights[i] = max(card.minimumSizeHint().height(), card.heightForWidth(width))
            height = self.heights[i]
            card.setGeometry(0, positions[i] + shift, width, height)
            card.show()
            shift += height + gap - (positions[i + 1] - positions[i])
        self.list_body.setFixedHeight(max(0, positions[-1] + shift - gap))
        self.body.layout().activate()
        if bar.value() and first < self.loaded and first in self.visible_cards:
            delta = self.visible_cards[first].y() - positions[first] + positions[offset]
            if delta:
                self.body.resize(self.body.width(), max(viewport.height(), self.body.sizeHint().height()))
                bar.setValue(bar.value() + delta)

    def event_card(self, event):
        card = QFrame()
        card.setObjectName('eventCard')
        card.setStyleSheet('#eventCard { background: #34465e; border: 1px solid #526985; border-radius: 9px; }')
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(8)
        timestamp = event_time(event['time'])
        row = QHBoxLayout()
        for value in (timestamp.strftime('%d.%m.%Y'), timestamp.strftime('%H:%M:%S')):
            row.addWidget(text_label(value, 'color: #c0ccdc; font-size: 12px;'))
        row.itemAt(1).widget().setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addLayout(row)
        if event.get('kind') == 'air_alert':
            color = '#ff9b9b' if event.get('toast_kind') == 'air_raid' else '#86e9cf'
            card.setStyleSheet('#eventCard { background: #2b3d53; border: 1px solid #526985; '
                              f'border-left: 3px solid {color}; border-radius: 9px; }}')
            layout.addWidget(text_label(event['title'], f'color: {color}; font-size: 15px; font-weight: 600;'))
            layout.addWidget(text_label(event['location_name'], 'color: #d5dfed; font-size: 13px;'))
            if event.get('started_at'):
                started = event_time(event['started_at'])
                layout.addWidget(text_label('Початок за джерелом: ' + started.strftime('%d.%m %H:%M'), 'color: #c0ccdc; font-size: 12px;'))
            layout.addWidget(text_label(event['description'], 'color: #9fb5d0; font-size: 11px;'))
            return card
        color = '#ffbd78' if event['after']['status'] == 'emergency' else '#86e9cf'
        layout.addWidget(text_label(event['title'], f'color: {color}; font-size: 15px; font-weight: 600;'))
        region = REGIONS.get(event['region'], event['region'])
        date = event_date(event['date']).strftime('%d.%m.%Y')
        layout.addWidget(text_label(f"{region} · Черга {event['group']}\nГрафік на {date}",
                                   'color: #d5dfed; font-size: 12px;'))
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(line)
        comparison = QHBoxLayout()
        comparison.setSpacing(12)
        for title, day, color in [('Було', event['before'], '#c0ccdc'), ('Стало', event['after'], '#f2f6fc')]:
            column = QVBoxLayout()
            column.setSpacing(6)
            column.setAlignment(Qt.AlignmentFlag.AlignTop)
            column.addWidget(text_label(title, 'color: #9fb5d0; font-size: 12px; font-weight: 600;'))
            column.addWidget(text_label(describe_day(day).replace('; ', '\n'), f'color: {color}; font-size: 13px;'))
            comparison.addLayout(column, 1)
        layout.addLayout(comparison)
        return card
