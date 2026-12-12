"""Readable event cards in an independently scrollable side panel."""
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea
from blackout_tracker.services.event_journal import describe_day
from blackout_tracker.power.regions import REGIONS
from blackout_tracker.power.schedule import KYIV_TIMEZONE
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
        self.scroll_revision = 0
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
        self.cards = QVBoxLayout()
        content.addLayout(self.cards)
        self.cards.setSpacing(10)
        self.cards.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.history.setWidget(self.body)
        layout.addWidget(self.history, 1)
        self.history.verticalScrollBar().valueChanged.connect(self.load_older)

    def load_older(self, value):
        if not self.events or not self.isVisible() or value == 0 or value != self.history.verticalScrollBar().maximum():
            return
        start = self.cards.count()
        for event in self.events[start:start + self.PAGE_SIZE]:
            self.cards.addWidget(self.event_card(event))

    def trim_cards(self, count):
        while self.cards.count() > count:
            widget = self.cards.takeAt(self.cards.count() - 1).widget()
            widget.hide()
            widget.deleteLater()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.scroll_revision += 1
        self.history.verticalScrollBar().setValue(0)
        self.trim_cards(self.PAGE_SIZE)

    def toggle_help(self, expanded):
        if expanded:
            self.history.verticalScrollBar().setValue(0)
        self.help_panel.set_expanded(expanded)

    def refresh(self, journal):
        self.error.setText(journal.error)
        self.error.setVisible(bool(journal.error))
        # Journal entries are append-only. Keep references, newest first, without copying their schedules.
        events = list(reversed(journal.events))
        if self.events == events:
            return
        scrollbar = self.history.verticalScrollBar()
        previous, self.events = self.events, events
        self.caption.setText(f'Подій: {len(events)}')
        self.clear_button.setEnabled(bool(events))
        self.scroll_revision += 1
        if not events:
            scrollbar.setValue(0)
            self.trim_cards(0)
            self.cards.addWidget(text_label('Подій ще немає. Тут з’являться зміни графіка, тривоги та відбої.',
                                           'color: #c0ccdc; font-size: 13px; padding: 10px 0px;'))
            return

        # Reuse loaded cards when new records arrive, including at the 500-entry limit.
        added = next((i for i, item in enumerate(events) if previous and item is previous[0]), None)
        if added is None:
            scrollbar.setValue(0)
            self.trim_cards(0)
            for event in events[:self.PAGE_SIZE]:
                self.cards.addWidget(self.event_card(event))
            return

        old_value = scrollbar.value()
        limit = self.cards.count() + added if old_value else max(self.PAGE_SIZE, self.cards.count())
        self.trim_cards(max(0, min(limit, len(events)) - added))
        anchor = self.cards.itemAt(0).widget() if old_value and self.cards.count() else None
        old_y = anchor.y() if anchor else 0
        for index, event in enumerate(events[:min(added, limit)]):
            card = self.event_card(event)
            self.cards.insertWidget(index, card)
            card.show()
        if not anchor:
            return
        self.body.layout().activate()
        revision = self.scroll_revision
        def restore_position():
            if revision == self.scroll_revision:
                scrollbar.setValue(old_value + anchor.y() - old_y)
        QTimer.singleShot(0, self, restore_position)

    def event_card(self, event):
        card = QFrame()
        card.setObjectName('eventCard')
        card.setStyleSheet('#eventCard { background: #34465e; border: 1px solid #526985; border-radius: 9px; }')
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(8)
        timestamp = datetime.fromisoformat(event['time']).astimezone(KYIV_TIMEZONE)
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
                started = datetime.fromisoformat(event['started_at'].replace('Z', '+00:00')).astimezone(KYIV_TIMEZONE)
                layout.addWidget(text_label('Початок за джерелом: ' + started.strftime('%d.%m %H:%M'), 'color: #c0ccdc; font-size: 12px;'))
            layout.addWidget(text_label(event['description'], 'color: #9fb5d0; font-size: 11px;'))
            return card
        color = '#ffbd78' if event['after']['status'] == 'emergency' else '#86e9cf'
        layout.addWidget(text_label(event['title'], f'color: {color}; font-size: 15px; font-weight: 600;'))
        region = REGIONS.get(event['region'], event['region'])
        date = datetime.fromisoformat(event['date']).strftime('%d.%m.%Y')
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
