"""Build the updates page as four compact, full-width cards."""
from blackout_tracker.ui.theme import SETTINGS_CAPTION_STYLE
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.components.activity import RefreshButton
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QHBoxLayout, QFrame, QLabel
from blackout_tracker.core.version import VERSION
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.theme import GRADIENT_DIVIDER_STYLE
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES, ALERT_REFRESH_SECONDS
from blackout_tracker.ui.settings_pages.page_layout import section, CONTROL_HEADING_STYLE


def create_update_controls(self):
    # Background jobs publish their state before the page has been opened.
    self.auto_schedule_updates = ToggleSwitch('Оновлювати графіки автоматично')
    self.schedule_last_update = QLabel()
    self.refresh_button = RefreshButton()
    self.refresh_button.setToolTip('Оновити графік зараз')
    self.set_last_update('schedule', None)
    self.auto_alert_updates = ToggleSwitch('Оновлювати повітряні тривоги автоматично')
    self.alert_last_update = QLabel()
    self.alert_update_button = RefreshButton()
    self.alert_update_button.setToolTip('Отримати стан тривог зі спільного кешу сервера.')
    self.set_last_update('alerts', None)
    self.auto_updates = ToggleSwitch('Перевіряти оновлення програми автоматично')
    self.auto_updates.setToolTip('Перевірка при запуску та кожні 6 годин. При збої — кожні 10 хвилин. Завантаження — лише після вашого кліку.')
    self.update_status = QLabel(f'Поточна версія: {VERSION}')
    self.update_status.setTextFormat(Qt.TextFormat.PlainText)
    self.update_button = QPushButton('Перевірити оновлення')
    self.update_notes = QLabel()
    self.update_notes.setTextFormat(Qt.TextFormat.PlainText)
    self.update_notes.hide()
    self.autostart_error = QLabel()
    self.autostart_error.hide()
    self.update_notes.setWordWrap(True)
    self.update_notes.setStyleSheet('color: #aebfd3; font-size: 11px;')


def build_updates_page(self):
    updates_layout = section(self, 'Оновлення', 4)
    self.updates_grid = QGridLayout()
    self.updates_grid.setSpacing(10)
    self.updates_grid.setColumnStretch(0, 1)
    updates_layout.addLayout(self.updates_grid)
    updates_layout.addStretch(1)

    def card(index, title, caption, control):
        frame = QFrame()
        frame.setObjectName('updateGroup')
        frame.setStyleSheet('#updateGroup { background: #2b394c; border: 1px solid #4a607c; border-radius: 8px; }')
        body = QVBoxLayout(frame)
        body.setContentsMargins(12, 8, 12, 10)
        body.setSpacing(7)
        header = QHBoxLayout()
        heading = QLabel(title)
        heading.setStyleSheet(CONTROL_HEADING_STYLE)
        header.addWidget(heading, 1)
        hint = QLabel(caption)
        hint.setStyleSheet(SETTINGS_CAPTION_STYLE)
        header.addWidget(hint)
        header.addWidget(control)
        body.addLayout(header)
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        body.addWidget(divider)
        self.updates_grid.addWidget(frame, index, 0)
        return body

    def detail(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet('color: #aebfd3; font-size: 11px;')
        return label

    def action(body, label, button):
        row = QHBoxLayout()
        label.setWordWrap(True)
        label.setStyleSheet('color: #dcebe9; font-size: 13px;')
        row.addWidget(label, 1)
        button.setMinimumWidth(174)
        button.setStyleSheet('QPushButton { font-size: 12px; padding: 6px 10px; }'
                            'QPushButton:disabled { color: #c0ccdc; }')
        row.addWidget(button)
        body.addLayout(row)

    body = card(0, 'Графіки відключень', 'Автооновлення', self.auto_schedule_updates)
    action(body, self.schedule_last_update, self.refresh_button)
    self.schedule_frequency = detail(f'У реальному часі. Без потоку — кожні {SCHEDULE_REFRESH_MINUTES} хв. Час за Києвом.')
    body.addWidget(self.schedule_frequency)

    body = card(1, 'Повітряні тривоги', 'Автооновлення', self.auto_alert_updates)
    action(body, self.alert_last_update, self.alert_update_button)
    self.alert_frequency = detail(f'У реальному часі. Без потоку — кожні {ALERT_REFRESH_SECONDS} с. Дані Alerts.in.ua можуть надходити із затримкою.')
    body.addWidget(self.alert_frequency)

    body = card(2, 'Оновлення програми', 'Автоперевірка', self.auto_updates)
    action(body, self.update_status, self.update_button)
    body.addWidget(self.update_notes)
    body.addWidget(detail('Перевірка при запуску та кожні 6 год · Встановлення — після вашого кліку.'))

    self.autostart = ToggleSwitch('Запускати разом із Windows')
    self.autostart.setToolTip('Після входу у Windows — одразу в трей. Після переміщення папки увімкніть опцію повторно. Якщо Windows вимкнула автозапуск, перевірте Диспетчер завдань.')
    body = card(3, 'Запуск програми', 'Разом із Windows', self.autostart)
    body.addWidget(detail('Після входу у Windows програма працюватиме в треї.'))
    self.autostart_error.setWordWrap(True)
    self.autostart_error.setStyleSheet('color: #f6ad55; font-size: 12px;')
    body.addWidget(self.autostart_error)
    self.autostart.toggled.connect(self.change_autostart)
