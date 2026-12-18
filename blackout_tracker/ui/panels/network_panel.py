"""Connection diagnostics using the settings panel's cards and controls."""
from blackout_tracker.ui.components.activity import Spinner
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QScrollArea, QFrame, QGraphicsOpacityEffect, QSizePolicy
from blackout_tracker.ui.components.styled_button import StyledButton
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.components.duration_input import DurationInput
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel
from blackout_tracker.services.network_monitor import STATES
from blackout_tracker.ui.theme import JOURNAL_SCROLLBAR_STYLE, GRADIENT_DIVIDER_STYLE, DIVIDER_COLOR


class NetworkPanel(QWidget):
    enabled_changed = Signal(bool)
    schedule_changed = Signal(int)

    def __init__(self, monitor, parent=None):
        super().__init__(parent)
        self.monitor = monitor
        self.setStyleSheet('NetworkPanel { background: #2b394c; }')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel('Перевірка інтернет з’єднання')
        title.setWordWrap(True)
        title.setStyleSheet('font-size: 20px; font-weight: 600;')
        header.addWidget(title, 1)
        self.refresh_button = StyledButton('Перевірити зараз')
        self.refresh_spinner = Spinner(self.refresh_button)
        self.refresh_button.setMinimumHeight(34)
        self.refresh_button.setStyleSheet('QPushButton { font-size: 12px; padding: 6px 12px; }')
        self.refresh_button.clicked.connect(lambda: monitor.refresh(detailed=True))
        self.help_button = StyledButton('Довідка')
        self.help_button.setCheckable(True)
        self.help_button.setAccessibleName('Показати або приховати довідку про перевірку інтернету')
        self.help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
        header.addWidget(self.help_button, 0, Qt.AlignmentFlag.AlignTop)
        self.enabled_switch = ToggleSwitch('Увімкнути моніторинг з’єднання')
        header.addWidget(self.enabled_switch, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(line)
        card = QFrame()
        card.setObjectName('networkSection')
        card.setStyleSheet('#networkSection { background: #304158; border: 1px solid #4a607c; border-radius: 10px; }')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(10)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet('QScrollArea { background: transparent; border: none; }' + JOURNAL_SCROLLBAR_STYLE)
        self.scroll.verticalScrollBar().setSingleStep(32)
        body = QWidget()
        body.setStyleSheet('background: transparent;')
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 8, 0)
        rows.setSpacing(10)
        rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.help_panel = CollapsiblePanel()
        rows.addWidget(self.help_panel)
        self.description = QLabel('Якщо графік або дані про тривоги не оновлюються, тут можна перевірити, '
                                  'чи працює інтернет на цьому комп’ютері та чи доступні сервіси BT.')
        self.description.setWordWrap(True)
        self.description.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        self.help_panel.body.addWidget(self.description)
        details = QLabel(
            '**Як перевірити з’єднання**\n\n'
            'Увімкніть перемикач угорі й натисніть «Перевірити зараз». BT також перевіряє з’єднання '
            'автоматично, навіть коли вікно приховане. Зазвичай між перевірками минає 60 секунд. '
            'Ви можете вибрати інтервал від 5 до 3600 секунд. Поки надходять свіжі дані Firebase, BT може пропустити до чотирьох планових перевірок поспіль. '
            'Якщо Google і Cloudflare не відповіли, BT повторить перевірку через 5 секунд. '
            'Після другої невдачі BT зачекає ще 5 секунд і перевірить з’єднання втретє. '
            'Поки інтернету немає, BT перевіряє зв’язок кожні 10 секунд або частіше, '
            'якщо ви обрали коротший інтервал. Коли зв’язок повернеться, BT одразу '
            'оновить графік і дані про тривоги, якщо для них увімкнено автооновлення.\n\n'
            '**Що означає колір індикатора**\n\n'
            '- **Зелений** — обидва сайти доступні й DNS працює.\n'
            '- **Жовтий** — доступ обмежений або потрібна повторна перевірка.\n'
            '- **Червоний** — інтернет недоступний за результатами трьох перевірок поспіль.\n'
            '- **Сірий** — перевірки вимкнено або результату ще немає.\n\n'
            '**Як знайти причину проблеми**\n\n'
            '- **Локальна мережа** показує, чи підключений комп’ютер до мережі та чи відповідає роутер. '
            'Деякі роутери не відповідають на перевірку, навіть коли інтернет працює.\n'
            '- **Інтернет** показує, чи може комп’ютер знайти адресу сайту за назвою (DNS) '
            'і підключитися до Cloudflare та Google. Число в мілісекундах показує час відповіді, '
            'а не швидкість завантаження.\n'
            '- **Сервіси BT** показують, чи вдалося отримати графік і дані про тривоги. '
            'Якщо сайти доступні, а один із сервісів не відповідає, проблема може бути в самому сервісі.')
        details.setTextFormat(Qt.TextFormat.MarkdownText)
        details.setWordWrap(True)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        self.help_panel.body.addWidget(details)
        notification_note = QLabel('Повідомлення про зміни з’єднання налаштуйте у вкладках «Сповіщення» та «Звук».')
        notification_note.setWordWrap(True)
        notification_note.setStyleSheet('color: #c0ccdc; font-size: 11px;')
        self.help_panel.body.addWidget(notification_note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color: #ffbd78; font-size: 12px;')
        self.error.hide()
        rows.addWidget(self.error)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        status_row = self.status_row = QHBoxLayout()
        status_row.setSpacing(12)
        status_row.addWidget(self.summary, 1)
        self.controls = QWidget()
        controls = QVBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(10)
        self.interval = DurationInput()
        self.interval.setRange(5, 3600)
        self.interval.setSuffix(' с')
        self.interval.setKeyboardTracking(False)
        self.interval.setAccessibleName('Інтервал перевірки з’єднання в секундах')
        self.interval.setToolTip('Від 5 секунд до 1 години')
        self.interval.setFixedWidth(90)
        self.interval.setStyleSheet(
            'QSpinBox:disabled { color: #7f91a8; background: #2c3b50; border-color: #41546d; }'
            'QSpinBox QLineEdit:disabled { color: #7f91a8; background: transparent; }')
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel('Інтервал перевірки')
        label.setWordWrap(True)
        label.setStyleSheet('QLabel { font-size: 12px; } QLabel:disabled { color: #7f91a8; }')
        label.setBuddy(self.interval)
        row.addWidget(label)
        row.addWidget(self.interval)
        row.addWidget(self.refresh_button)
        controls.addLayout(row)
        status_row.addWidget(self.controls)
        rows.addLayout(status_row)
        self.results = QWidget()
        results = QVBoxLayout(self.results)
        results.setContentsMargins(0, 0, 0, 0)
        results.setSpacing(10)
        self.results_effect = QGraphicsOpacityEffect(self.results)
        self.results.setGraphicsEffect(self.results_effect)
        self.rows = {}
        self.status_labels = {}
        for heading, items in (
            ('Локальна мережа', [('adapter', 'Підключення'), ('router', 'Роутер / шлюз')]),
            ('Інтернет', [('dns', 'Системний DNS'), ('cloudflare', 'Cloudflare · HTTPS'), ('google', 'Google · HTTPS')]),
            ('Сервіси BT', [('schedule', 'Графіки відключень'), ('alerts', 'Повітряні тривоги')]),
        ):
            group = QHBoxLayout()
            group.setSpacing(10)
            for start, end in (('transparent', DIVIDER_COLOR), (DIVIDER_COLOR, 'transparent')):
                line = QFrame()
                line.setFixedHeight(1)
                line.setStyleSheet('border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, '
                                  f'stop:0 {start}, stop:1 {end});')
                group.addWidget(line, 1)
                if start == 'transparent':
                    label = QLabel(heading)
                    label.setStyleSheet(f'color: {DIVIDER_COLOR}; font-size: 12px; font-weight: 600;')
                    group.addWidget(label)
            results.addLayout(group)
            table = QFrame()
            table.setObjectName('networkTable')
            table.setStyleSheet('#networkTable { background: #2b394c; border: 1px solid #40536b; border-radius: 6px; }')
            grid = QGridLayout(table)
            grid.setContentsMargins(1, 1, 1, 1)
            grid.setSpacing(0)
            grid.setColumnStretch(0, 2)
            grid.setColumnStretch(1, 3)
            for index, (key, name) in enumerate(items):
                background = '#304158' if index % 2 else '#2b394c'
                border = 'border-bottom: 1px solid #40536b;' if index < len(items) - 1 else ''
                style = f'font-size: 12px; padding: 6px 8px; background: {background}; {border}'
                name_label = QLabel(name)
                name_label.setWordWrap(True)
                name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                name_label.setStyleSheet('color: #d5dfed; border-right: 1px solid #40536b; ' + style)
                grid.addWidget(name_label, index, 0)
                label = QLabel()
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                label.setAccessibleName(name + ': результат перевірки')
                cell = QWidget()
                cell.setObjectName('networkResultCell')
                cell.setStyleSheet(f'#networkResultCell {{ background: {background}; {border} }}')
                cell_layout = QHBoxLayout(cell)
                cell_layout.setContentsMargins(8, 6, 8, 6)
                cell_layout.setSpacing(12)
                cell_layout.addWidget(label, 1)
                status_label = QLabel()
                status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                status_label.setAccessibleName(name + ': статус')
                cell_layout.addWidget(status_label)
                grid.addWidget(cell, index, 1)
                self.rows[key] = (name, label)
                self.status_labels[key] = status_label
            results.addWidget(table)
        rows.addWidget(self.results)
        note = QLabel('Щоб оновити графік або дані про тривоги вручну, відкрийте вкладку «Оновлення». '
                      'За станом інтернету не можна визначити, чи є світло. Час указано за Києвом.')
        note.setWordWrap(True)
        note.setStyleSheet('color: #c0ccdc; font-size: 11px;')
        self.help_panel.body.addWidget(note)
        self.help_panel.set_expanded(False, animate=False)
        self.help_button.toggled.connect(self.help_panel.set_expanded)
        self.scroll.setWidget(body)
        card_layout.addWidget(self.scroll, 1)
        layout.addWidget(card, 1)
        self.enabled_switch.toggled.connect(self.enabled_changed.emit)
        self.interval.valueChanged.connect(self.emit_schedule)
        monitor.changed.connect(self.present)
        self.present()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Preserve readable text on small screens while keeping the usual drawer in one row.
        direction = QHBoxLayout.Direction.LeftToRight if self.width() >= 580 else QHBoxLayout.Direction.TopToBottom
        self.status_row.setDirection(direction)

    def emit_schedule(self, *_):
        self.schedule_changed.emit(self.interval.value())

    def set_row(self, key, status, detail):
        name, label = self.rows[key]
        symbol = {'ok': 'ОК', 'fail': '!', 'warn': '!', 'info': '—'}.get(status, '…')
        color = {'ok': '#86e9cf', 'fail': '#ffbd78', 'warn': '#ffbd78'}.get(status, '#c0ccdc')
        status_label = self.status_labels[key]
        if label.text() == detail and status_label.text() == symbol:
            return
        label.setText(detail)
        status_label.setText(symbol)
        for item in (label, status_label):
            item.setStyleSheet(f'color: {color}; font-size: 12px; background: transparent;')
        label.setToolTip(name + ': ' + detail)

    def present(self):
        monitor = self.monitor
        for widget, value in ((self.enabled_switch, monitor.enabled), (self.interval, monitor.interval_seconds)):
            blocked = widget.blockSignals(True)
            widget.setValue(value) if widget is self.interval else widget.setChecked(value)
            widget.blockSignals(blocked)
        self.controls.setEnabled(monitor.enabled)
        self.interval.setEnabled(monitor.enabled)
        self.results.setEnabled(monitor.enabled)
        self.results_effect.setOpacity(1 if monitor.enabled else 0.4)
        _, color, title = STATES[monitor.state]
        checked = monitor.checked.strftime('%H:%M:%S') if monitor.checked else 'ще немає'
        if not monitor.enabled:
            text = 'Моніторинг вимкнено. Увімкніть перемикач, щоб перевіряти з’єднання.'
        else:
            text = f'{title}\nОстання перевірка: {checked}' + (' · Оновлення…' if monitor.busy else '')
        self.summary.setText(text)
        self.summary.setStyleSheet(f'color: {color}; font-size: 12px;')
        self.refresh_button.setEnabled(monitor.enabled and not monitor.busy)
        self.refresh_spinner.set_busy(monitor.enabled and monitor.busy)
        for key in ('adapter', 'router', 'dns', 'cloudflare', 'google'):
            result = monitor.results.get(key, {})
            fallback = 'Вимкнено' if not monitor.enabled else 'Перевіряємо…' if monitor.busy else 'Натисніть «Перевірити зараз»'
            self.set_row(key, result.get('status'), result.get('detail', fallback))
            if key == 'router' and result.get('checked_at'):
                self.rows[key][1].setToolTip(result['detail'] + '\nПеревірено: ' + result['checked_at'])
