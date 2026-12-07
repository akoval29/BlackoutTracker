"""Build the audio page controls and signal connections."""
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QSizePolicy, QButtonGroup, QGraphicsOpacityEffect
from blackout_tracker.ui.side_selector import SideSelector
from blackout_tracker.notification_audio import play_warning, load_registry, intro_options
from blackout_tracker.settings import SOUND_MESSAGES
from blackout_tracker.air_alert_audio import SCENARIO_LABELS, THREAT_LABELS
from blackout_tracker.ui.settings_pages.page_layout import section, group

def build_audio_page(self):
    layout = section(self, 'Звукові попередження', 3)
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
        language_row.addWidget(button)
    self.section_headers[3].addStretch(1)
    self.section_headers[3].addLayout(language_row)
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

    intro_layout = audio_group('Початок аудіоповідомлень')
    intro_row = QHBoxLayout()
    self.audio_intro = SideSelector('Вступ', self)
    self.audio_intro.setAccessibleName('Звук на початку аудіоповідомлень')
    for ident, title in intro_options().items():
        self.audio_intro.addItem(title, ident)
    intro_row.addWidget(self.audio_intro, 1)
    self.intro_preview = QPushButton('Прослухати')
    self.intro_preview.setFixedWidth(96)
    self.intro_preview.setStyleSheet('font-size: 12px; padding: 7px;')
    self.intro_preview.clicked.connect(lambda: self.toggle_preview(self.intro_preview, self.preview_intro))
    intro_row.addWidget(self.intro_preview)
    intro_layout.addLayout(intro_row)
    intro_hint = QLabel('Обраний вступ звучить один раз перед кожним повідомленням або сценарієм.')
    intro_hint.setWordWrap(True)
    intro_hint.setStyleSheet('color: #9baac0; font-size: 12px;')
    intro_layout.addWidget(intro_hint)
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
    pending = QLabel('Сповіщення за актуальними даними Alerts.in.ua для вибраної локації.')
    pending.setWordWrap(True)
    pending.setStyleSheet('color: #9baac0; font-size: 12px;')
    alert_layout.addWidget(pending)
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
        if message_id == 'audio.disabled':
            label.setToolTip('Останнє підтвердження попередньою мовою при переході в беззвучний режим.')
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
    note = QLabel('Типи загроз додаються до початку тривоги або зміни рівня. Нові загрози можуть звучати окремо. Приклад загального сценарію нових загроз — безпілотники.')
    note.setWordWrap(True)
    note.setStyleSheet('color: #9baac0; font-size: 12px;')
    threat_layout.addWidget(note)
    for ident, title in THREAT_LABELS.items():
        scenario_row(threat_layout, ident, title, self.threat_controls, self.threat_previews,
                     'new_threats', (ident,))
    layout = audio_layout
    hint = QLabel('Сповіщення про електрику працюють за графіком. Увімкніть потрібні повідомлення; кнопка «Прослухати» відтворює обраний запис.')
    hint.setWordWrap(True)
    hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
    layout.addWidget(hint)
