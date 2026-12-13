"""Build the toast page controls and signal connections."""
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGraphicsOpacityEffect
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.core.settings import TOAST_TYPES, TOAST_POSITIONS
from blackout_tracker.ui.components.duration_input import DurationInput
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.settings_pages.page_layout import section, group, switch_row, inline_choices

def build_toast_page(self):
    layout = section(self, 'Текстові сповіщення', 2)
    self.toasts_enabled = ToggleSwitch('Увімкнути всі спливаючі сповіщення')
    self.toasts_enabled.setAccessibleName('Увімкнути всі спливаючі сповіщення')
    self.section_headers[2].addStretch()
    self.toast_help_button = QPushButton('Довідка')
    self.toast_help_button.setCheckable(True)
    self.toast_help_button.setAccessibleName('Показати або приховати довідку про текстові сповіщення')
    self.toast_help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
    self.section_headers[2].addWidget(self.toast_help_button)
    self.section_headers[2].addWidget(self.toasts_enabled)
    self.toasts_enabled.toggled.connect(self.changed)
    self.toast_controls = {}
    self.toast_rows = {}
    self.toast_previews = {}
    self.toast_row_effects = {}
    self.toast_help = CollapsiblePanel()
    help_text = QLabel(
        '<p><b>Для чого потрібні сповіщення</b><br>'
        'Короткі повідомлення з’являються на екрані, навіть коли вікно BT приховане або звук вимкнено. Наприклад, нагадування за 5 хвилин до планового відключення допоможе вчасно зберегти роботу.</p>'
        '<p><b>Як вибрати події</b><br>'
        'Увімкніть перемикач угорі, а в списку залиште потрібні події. Можна стежити за графіком, екстреними відключеннями, тривогами й відбоями, новими загрозами, доступністю даних про тривоги, з’єднанням з інтернетом і виходом нових версій BT. Звук налаштуйте окремо у вкладці «Звук».</p>'
        '<p><b>Як перевірити вигляд</b><br>'
        'У розділі «Розташування» виберіть місце на екрані. Для кожної події задайте тривалість показу від 3 до 30 секунд і натисніть «Приклад». Щоб дочитати повідомлення, затримайте на ньому курсор. Відведіть курсор, щоб відлік продовжився, або натисніть ×, щоб закрити повідомлення.</p>'
        '<p><b>Що варто знати</b><br>'
        'Час відключення й відновлення світла взято з графіка. Фактичний час може відрізнятися. '
        'BT окремо повідомляє, коли не вдається оновити графік або дані про тривоги. Інтернет при цьому може працювати. '
        'Перерва в оновленні даних про тривоги не означає відбій.</p>')
    help_text.setWordWrap(True)
    help_text.setStyleSheet('color: #c0ccdc; font-size: 12px; padding: 8px;')
    self.toast_help.body.addWidget(help_text)
    layout.addWidget(self.toast_help)
    self.toast_help.set_expanded(False, animate=False)

    def toggle_help(expanded):
        if expanded:
            self.section_scrolls[2].verticalScrollBar().setValue(0)
        self.toast_help.set_expanded(expanded)

    self.toast_help_button.toggled.connect(toggle_help)
    self.toast_content = QWidget()
    layout.addWidget(self.toast_content)
    layout = QVBoxLayout(self.toast_content)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    self.toast_content_effect = QGraphicsOpacityEffect(self.toast_content)
    self.toast_content_effect.setOpacity(0.4)
    self.toast_content.setGraphicsEffect(self.toast_content_effect)
    events = QVBoxLayout()
    events.setSpacing(6)
    layout.addLayout(events)
    for kind, title in TOAST_TYPES.items():
        row = QHBoxLayout()
        row.setSpacing(8)
        enabled = ToggleSwitch()
        enabled.setAccessibleName(f'Показувати: {title}')
        enabled.setToolTip(f'Показувати: {title}')
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(3)
        controls = QHBoxLayout()
        heading = QLabel(title)
        heading.setWordWrap(True)
        controls.addWidget(heading, 1)
        heading.setStyleSheet('font-size: 12px;')
        seconds = DurationInput()
        seconds.setKeyboardTracking(False)
        seconds.setRange(3, 30)
        seconds.setSuffix(' с')
        seconds.setFixedWidth(64)
        seconds.setToolTip('Тривалість показу: від 3 до 30 секунд після появи повідомлення')
        seconds.setAccessibleName(f'Тривалість: {title}')
        seconds.setStyleSheet('QSpinBox { min-height: 22px; padding: 1px 4px; }')
        controls.addWidget(seconds)
        preview = QPushButton('Приклад')
        preview.setStyleSheet('QPushButton { font-size: 12px; padding: 7px; }')
        preview.setAccessibleName(f'Переглянути приклад: {title}')
        preview.setFixedWidth(96)
        preview.clicked.connect(lambda checked=False, value=kind: self.toast_preview_requested.emit(value))
        controls.addWidget(preview)
        body.addLayout(controls)
        effect = QGraphicsOpacityEffect(content)
        effect.setOpacity(0.4)
        content.setGraphicsEffect(effect)
        self.toast_row_effects[kind] = effect
        self.toast_rows[kind] = content
        self.toast_previews[kind] = preview
        row.addWidget(enabled)
        row.addWidget(content, 1)
        events.addLayout(row)
        enabled.toggled.connect(self.sync_toast_controls)
        enabled.toggled.connect(self.changed)
        seconds.valueChanged.connect(self.changed)
        self.toast_controls[kind] = (enabled, seconds)
    group(layout, 'Розташування')
    self.toast_position = SideSelector('Розташування', self)
    self.toast_position.setParent(self.toast_content)
    self.toast_position.menu_columns = 3
    for value, label in TOAST_POSITIONS.items():
        self.toast_position.addItem(label, value)
    self.toast_position.currentIndexChanged.connect(self.changed)
    self.toast_position_buttons, _ = inline_choices(self, layout, self.toast_position, directions=True)
    self.toast_topmost = ToggleSwitch('Показувати сповіщення поверх усіх вікон')
    self.toast_topmost.toggled.connect(self.changed)
    switch_row(layout, 'Поверх усіх вікон', self.toast_topmost, compact=True)
    layout.addStretch(1)
    self.toasts_enabled.toggled.connect(self.sync_toast_controls)
