"""Build the audio page controls and signal connections."""
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.components.styled_button import BUTTON_STYLE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSlider, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QSizePolicy, QButtonGroup, QGraphicsOpacityEffect
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.ui.theme import WIDGET_SCALE_SLIDER_STYLE
from blackout_tracker.audio.player import play_warning, load_registry, intro_options
from blackout_tracker.core.settings import SOUND_MESSAGES
from blackout_tracker.alerts.audio import SCENARIO_LABELS, THREAT_LABELS
from blackout_tracker.ui.settings_pages.page_layout import section, group
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel


class VolumeSlider(QSlider):
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(100)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


def build_audio_page(self):
    layout = section(self, 'Звукові сповіщення', 3)
    language_row = QHBoxLayout()
    language_row.setSpacing(6)
    self.audio_language_group = QButtonGroup(self)
    self.audio_language_group.setExclusive(True)
    self.audio_language_buttons = {}
    for label, language in [('Українська', 'ua'), ('English', 'en'), ('Deutsch', 'de'), ('Без звуку', 'none')]:
        button = QPushButton(label)
        button.setCheckable(True)
        button.setProperty('language', language)
        button.setAccessibleName(f'Мова аудіо: {label}')
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setStyleSheet(
            'QPushButton { font-size: 12px; padding: 8px; }')
        self.audio_language_group.addButton(button)
        self.audio_language_buttons[language] = button
        if language == 'none':
            button.hide()
        else:
            language_row.addWidget(button)
    self.section_headers[3].addLayout(language_row)
    self.section_headers[3].addSpacing(12)
    self.section_headers[3].addStretch(1)
    self.audio_help_button = QPushButton('Довідка')
    self.audio_help_button.setCheckable(True)
    self.audio_help_button.setAccessibleName('Показати або приховати довідку про звук')
    self.audio_help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
    self.section_headers[3].addWidget(self.audio_help_button)
    self.audio_enabled = ToggleSwitch('Увімкнути або вимкнути звук')
    self.audio_enabled.setToolTip('Увімкнути або вимкнути звук')
    self.last_audio_language = 'ua'
    self.audio_enabled.toggled.connect(self.toggle_audio_enabled)
    self.section_headers[3].addWidget(self.audio_enabled)
    self.audio_help = CollapsiblePanel()
    help_text = QLabel(
        '<p><b>Як увімкнути звук</b><br>'
        'Виберіть мову вгорі й увімкніть потрібні події у списку. Перемикач праворуч вимикає звук і зберігає ваш вибір. Якщо ввімкнено підтвердження вимкнення звуку, ви почуєте його востаннє перед тишею.</p>'
        '<p><b>Гучність BT</b><br>'
        'Повзунок змінює гучність усіх звуків BT, зокрема прикладів і сповіщень про тривоги. '
        'Гучність Windows залишається без змін. Подвійне клацання по повзунку повертає 100%.</p>'
        '<p><b>Як змінити початковий сигнал</b><br>'
        'Натисніть «Обрати інший звук». Якщо кілька сповіщень надходять разом або з перервою до двох секунд, сигнал звучить лише на початку серії. Під час ручного прослуховування кожен приклад має свій вступ. Щоб чути лише голос, виберіть «Нічого».</p>'
        '<p><b>Як перевірити звучання</b><br>'
        '«Прослухати» біля сигналу відтворює тільки його, а біля події — приклад повідомлення. Щоб перервати приклад, натисніть «Зупинити». Деякі записи доступні лише українською.</p>'
        '<p><b>Про що повідомляє BT</b><br>'
        'Нагадування про світло залежать від графіка. BT не перевіряє, чи є світло вдома. Для вибраної локації можна ввімкнути повідомлення про тривогу, відбій, нові загрози та перерви в оновленні даних.</p>'
        '<p><b>Як залишити тільки текст</b><br>'
        'Вимкніть звук і виберіть події у вкладці «Сповіщення». Текстові повідомлення працюють окремо від звукових.</p>')
    help_text.setWordWrap(True)
    help_text.setStyleSheet('color: #c0ccdc; font-size: 12px; padding: 8px;')
    self.audio_help.body.addWidget(help_text)
    layout.addWidget(self.audio_help)
    self.audio_help.set_expanded(False, animate=False)
    self.audio_help_button.toggled.connect(self.audio_help.set_expanded)
    self.audio_content = QWidget()
    self.audio_content_effect = QGraphicsOpacityEffect(self.audio_content)
    self.audio_content_effect.setOpacity(0.4)
    self.audio_content.setGraphicsEffect(self.audio_content_effect)
    layout.addWidget(self.audio_content)
    layout = QVBoxLayout(self.audio_content)
    layout.setContentsMargins(0, 0, 0, 0)
    audio_layout = layout

    def audio_group(title):
        group(audio_layout, title)
        content = QVBoxLayout()
        audio_layout.addLayout(content)
        return content

    volume_row = QHBoxLayout()
    volume_row.setSpacing(10)
    volume_title = QLabel('Гучність BT')
    volume_title.setStyleSheet('font-size: 12px;')
    self.audio_volume = VolumeSlider(Qt.Orientation.Horizontal)
    self.audio_volume.setRange(0, 100)
    self.audio_volume.setAccessibleName('Гучність BT')
    self.audio_volume.setToolTip('Подвійне клацання повертає гучність до 100%')
    self.audio_volume.setStyleSheet(WIDGET_SCALE_SLIDER_STYLE)
    self.audio_volume.setCursor(Qt.CursorShape.PointingHandCursor)
    volume_title.setBuddy(self.audio_volume)
    self.audio_volume_value = QLabel()
    self.audio_volume_value.setStyleSheet('color: #a2f5de; font-size: 12px; font-weight: 600;')
    self.audio_volume_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    self.audio_volume_value.setFixedWidth(self.audio_volume_value.fontMetrics().horizontalAdvance('100%') + 6)
    self.audio_volume.valueChanged.connect(lambda value: self.audio_volume_value.setText(f'{value}%'))
    self.audio_volume.setValue(100)
    volume_row.addWidget(volume_title)
    volume_row.addWidget(self.audio_volume, 1)
    volume_row.addWidget(self.audio_volume_value)
    audio_layout.addLayout(volume_row)

    intro_layout = QVBoxLayout()
    audio_layout.addLayout(intro_layout)
    intro_row = QHBoxLayout()
    intro_label = QLabel('Аудіосповіщення починаються зі звуку:')
    intro_label.setStyleSheet('font-size: 12px;')
    intro_row.addWidget(intro_label)
    self.audio_intro = SideSelector('Вступ', self)
    self.audio_intro.label = ''
    self.audio_intro.display_text = 'Обрати інший звук'
    intro_label.setBuddy(self.audio_intro)
    self.audio_intro.setAccessibleName('Обрати початок аудіосповіщень')
    for ident, title in intro_options().items():
        self.audio_intro.addItem(title, ident)
    self.audio_intro_value = QLabel(self.audio_intro.currentText())
    self.audio_intro_value.setTextFormat(Qt.TextFormat.PlainText)
    self.audio_intro_value.setStyleSheet('color: #a2f5de; font-size: 12px; font-weight: 600;')
    self.audio_intro.currentTextChanged.connect(self.audio_intro_value.setText)
    intro_row.addWidget(self.audio_intro_value)
    self.audio_intro.setCursor(Qt.CursorShape.PointingHandCursor)
    self.audio_intro.setStyleSheet(
        BUTTON_STYLE.replace('QPushButton', 'QComboBox') +
        'QComboBox { font-size: 12px; padding: 7px 12px; }')
    self.audio_intro.setFixedWidth(self.audio_intro.fontMetrics().horizontalAdvance('Обрати інший звук') + 30)
    self.audio_intro.setToolTip('Обрати звук на початку аудіосповіщень')
    intro_row.addWidget(self.audio_intro)
    intro_row.addStretch(1)
    self.intro_preview = QPushButton('Прослухати')
    self.intro_preview.setFixedWidth(96)
    self.intro_preview.setStyleSheet('font-size: 12px; padding: 7px;')
    self.intro_preview.clicked.connect(lambda: self.toggle_preview(self.intro_preview, self.preview_intro))
    intro_row.addWidget(self.intro_preview)
    intro_layout.addLayout(intro_row)
    layout = audio_group('Графік та екстрені відключення')
    power_layout = layout
    self.notify_10 = QCheckBox(load_registry()['messages']['power.outage_in_10_minutes']['translations']['ua']['text'])
    self.notify_5 = QCheckBox(load_registry()['messages']['power.outage_in_5_minutes']['translations']['ua']['text'])
    self.audio_previews = {}
    for checkbox, minutes in ((self.notify_10, 10), (self.notify_5, 5)):
        sound_row = QHBoxLayout()
        label = QLabel(checkbox.text())
        label.setWordWrap(True)
        label.mouseReleaseEvent = lambda event, control=checkbox: control.click() if control.isEnabled() and event.button() == Qt.MouseButton.LeftButton else None
        checkbox.setAccessibleName(checkbox.text())
        checkbox.setText('')
        sound_row.addWidget(checkbox)
        sound_row.addWidget(label, 1)
        preview = QPushButton('Прослухати')
        preview.setStyleSheet('font-size: 12px; padding: 7px;')
        preview.setFixedWidth(96)
        preview.clicked.connect(lambda checked=False, value=minutes, button=preview: self.toggle_preview(button, lambda: play_warning(value, self.selected_audio_language(), intro_id=self.audio_intro.currentData())))
        self.audio_previews[minutes] = preview
        sound_row.addWidget(preview)
        layout.addLayout(sound_row)
    alert_layout = audio_group('Тривоги')
    app_layout = audio_group('Програма')
    data_layout = audio_group('Доступність даних про тривоги')
    self.message_previews = {}
    self.sound_controls = {}
    for key, message_id in SOUND_MESSAGES.items():
        if message_id in ('alert.air_raid', 'alert.air_raid_ended'):
            continue
        layout = power_layout if message_id.startswith('power.') else alert_layout if message_id.startswith('alert.') else data_layout if message_id.startswith('data.') else app_layout
        row = QHBoxLayout()
        checkbox = QCheckBox()
        label = QLabel(load_registry()['messages'][message_id]['translations']['ua']['text'])
        label.setWordWrap(True)
        label.mouseReleaseEvent = lambda event, control=checkbox: control.click() if control.isEnabled() and event.button() == Qt.MouseButton.LeftButton else None
        checkbox.setAccessibleName(label.text())
        row.addWidget(checkbox)
        row.addWidget(label, 1)
        self.sound_controls[key] = checkbox
        checkbox.toggled.connect(self.changed)
        preview = QPushButton('Прослухати')
        preview.setStyleSheet('font-size: 12px; padding: 7px;')
        preview.setFixedWidth(96)
        preview.clicked.connect(lambda checked=False, ident=message_id, button=preview: self.toggle_preview(button, lambda: self.preview_message(ident)))
        self.message_previews[message_id] = preview
        row.addWidget(preview)
        layout.addLayout(row)
    self.scenario_controls = {}
    self.scenario_previews = {}
    self.threat_controls = {}
    self.threat_previews = {}

    def scenario_row(target, ident, title, controls, previews, scenario, threats=()):
        row = QHBoxLayout()
        checkbox = QCheckBox()
        label = QLabel(title)
        label.setWordWrap(True)
        label.mouseReleaseEvent = lambda event: checkbox.click() if checkbox.isEnabled() and event.button() == Qt.MouseButton.LeftButton else None
        checkbox.setAccessibleName(title)
        checkbox.toggled.connect(self.changed)
        controls[ident] = checkbox
        row.addWidget(checkbox)
        row.addWidget(label, 1)
        button = QPushButton('Прослухати')
        button.setFixedWidth(96)
        button.setStyleSheet('font-size: 12px; padding: 7px;')
        button.clicked.connect(lambda checked=False: self.toggle_preview(button, lambda: self.preview_scenario(scenario, threats)))
        previews[ident] = button
        row.addWidget(button)
        target.addLayout(row)

    for ident, title in SCENARIO_LABELS.items():
        scenario_row(alert_layout, ident, title, self.scenario_controls, self.scenario_previews,
                     ident, ('drones',) if ident == 'new_threats' else ())
    threat_layout = audio_group('Варіанти повідомлень про загрози')
    for ident, title in THREAT_LABELS.items():
        scenario_row(threat_layout, ident, title, self.threat_controls, self.threat_previews,
                     'new_threats', (ident,))
