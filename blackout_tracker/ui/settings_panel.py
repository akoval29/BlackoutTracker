from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.theme import DIVIDER_COLOR, GRADIENT_DIVIDER_STYLE, JOURNAL_SCROLLBAR_STYLE, WIDGET_SCALE_SLIDER_STYLE
import sys
from PySide6.QtCore import Signal, Qt, QSize, QEvent
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QWheelEvent
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QCheckBox, QSpinBox, QSizePolicy, QTabBar, QButtonGroup, QSlider, QScrollArea, QComboBox, QApplication, QGraphicsOpacityEffect
import blackout_tracker.windows_autostart as autostart
from blackout_tracker.ui.side_selector import SideSelector
from blackout_tracker.regions import DEFAULT_REGION, REGIONS, groups_for, valid_group
from blackout_tracker.audio import play_warning, play_message, load_registry
from blackout_tracker.settings import SOUND_MESSAGES
from blackout_tracker.air_alert_audio import SCENARIO_LABELS, THREAT_LABELS, play_scenario
from blackout_tracker.version import VERSION
from blackout_tracker.settings import WIDGET_STYLES, TOAST_TYPES, TOAST_POSITIONS, normalize_toasts
from blackout_tracker.locations import children, location_path
from blackout_tracker.ui.air_alert_card import AirAlertCard
from blackout_tracker.ui.collapsible_panel import CollapsiblePanel
from blackout_tracker.ui.tab_transition import TabTransition
from blackout_tracker.ui.duration_input import DurationInput


class SettingsPanel(QWidget):
    saved = Signal(dict)
    position_requested = Signal()
    toast_preview_requested = Signal(str)

    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(7)
        title = QLabel('Налаштування')
        title.setStyleSheet('font-size: 20px; font-weight: 600;')
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(title)
        self.tabs = QTabBar()
        self.tabs.setAccessibleName('Розділи налаштувань')
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self.tabs.setDrawBase(False)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.tabs.setStyleSheet(
            'QTabBar { background: transparent; }'
            'QTabBar::tab { color: #c0ccdc; background: transparent; font-size: 12px; '
            'padding: 7px 6px; border-bottom: 2px solid transparent; }'
            'QTabBar::tab:selected { color: #86e9cf; background: #304158; border-bottom-color: #86e9cf; }'
            'QTabBar::tab:hover { background: #34465e; }')
        for name in ('Моя локація', 'Віджет', 'Сповіщення', 'Звук', 'Оновлення', 'Про нас', 'Повідомити про баг'):
            self.tabs.addTab(name)
        header.addWidget(self.tabs, 1)
        layout.addLayout(header)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(line)
        self.root_layout = layout
        self.section_cards = {}
        self.section_scrolls = {}
        self.section_headers = {}

        def section(name, order):
            card = QFrame()
            card.setObjectName('settingsSection')
            card.setStyleSheet('#settingsSection { background: #304158; border: 1px solid #4a607c; border-radius: 10px; }')
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(10)
            if order not in (0, 1, 4):
                header = QHBoxLayout()
                label = QLabel(name)
                label.setStyleSheet('color: #e4edf9; font-size: 14px; font-weight: 600;')
                header.addWidget(label)
                card_layout.addLayout(header)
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
            self.root_layout.addWidget(card, 1)
            card.setVisible(order == self.tabs.currentIndex())
            return body

        layout = section('Місце перебування', 0)
        location_layout = layout
        columns = QHBoxLayout()
        columns.setSpacing(18)
        location_layout.addLayout(columns)
        alerts_column = QVBoxLayout()
        alerts_column.setSpacing(10)
        alerts_column.setAlignment(Qt.AlignmentFlag.AlignTop)
        power_column = QVBoxLayout()
        power_column.setSpacing(10)
        power_column.setAlignment(Qt.AlignmentFlag.AlignTop)
        columns.addLayout(alerts_column, 1)
        columns.addLayout(power_column, 1)
        layout = alerts_column
        alert_heading = QLabel('Повітряні тривоги')
        alert_heading.setStyleSheet('color: #e4edf9; font-size: 13px; font-weight: 600;')
        layout.addWidget(alert_heading)
        location_hint = QLabel('Оберіть область, район і громаду перебування.')
        location_hint.setWordWrap(True)
        location_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        self.location_selectors = []
        for level, label in enumerate(('Область / місто', 'Район', 'Громада')):
            selector = SideSelector(label, self)
            selector.setAccessibleName(f'{label} для повітряних тривог')
            selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            selector.currentIndexChanged.connect(lambda _, depth=level: self.location_changed(depth))
            selector.currentTextChanged.connect(selector.setToolTip)
            self.location_selectors.append(selector)
            layout.addWidget(selector)
        layout.addWidget(location_hint)
        self.air_alert_card = AirAlertCard()
        self.location_note = self.air_alert_card.details
        self.location_note.setWordWrap(True)
        self.location_note.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(self.air_alert_card)
        self.region_selector = SideSelector('Регіон графіка', self)
        self.region_selector.setAccessibleName('Регіон графіка відключень')
        for key, title in REGIONS.items():
            self.region_selector.addItem(title, key)
        self.region_selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.region_selector.currentTextChanged.connect(self.region_selector.setToolTip)
        self.region_selector.setToolTip(self.region_selector.currentText())
        self.queue_selector = SideSelector('Черга відключень', self)
        self.queue_selector.addItems(groups_for(DEFAULT_REGION))
        self.queue_selector.setAccessibleName('Черга відключень електроенергії')
        self.queue_selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout = power_column
        power_heading = QLabel('Електропостачання')
        power_heading.setStyleSheet('color: #e4edf9; font-size: 13px; font-weight: 600;')
        layout.addWidget(power_heading)
        layout.addWidget(self.region_selector)
        layout.addWidget(self.queue_selector)
        queue_hint = QLabel('Оберіть чергу для вашої адреси. Її можна дізнатися у постачальника електроенергії.')
        queue_hint.setWordWrap(True)
        queue_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(queue_hint)
        def update_group(title):
            frame = QFrame()
            frame.setObjectName('updateGroup')
            frame.setStyleSheet('#updateGroup { background: #2b394c; border: 1px solid #4a607c; border-radius: 8px; }')
            body = QVBoxLayout(frame)
            body.setContentsMargins(12, 12, 12, 12)
            body.setSpacing(10)
            body.setAlignment(Qt.AlignmentFlag.AlignTop)
            heading = QLabel(title)
            heading.setWordWrap(True)
            heading.setStyleSheet('color: #e4edf9; font-size: 13px; font-weight: 600;')
            body.addWidget(heading)
            return frame, body

        graph_updates, layout = update_group('Оновлення графіків відключень')
        graph_hint = QLabel('Планові інтервали та інформація про екстрені відключення оновлюються разом.')
        graph_hint.setWordWrap(True)
        graph_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(graph_hint)
        row = QHBoxLayout()
        row.setSpacing(4)
        refresh_label = QLabel('Оновлювати кожні')
        refresh_label.setStyleSheet('font-size: 12px;')
        row.addWidget(refresh_label)
        self.interval = DurationInput()
        self.interval.setRange(1, 30)
        self.interval.setToolTip('Інтервал у хвилинах: введіть число або змініть стрілками клавіатури.')
        self.interval.setSuffix(' хв')
        self.interval.setKeyboardTracking(False)
        self.interval.setFixedWidth(52)
        self.interval.setStyleSheet('font-size: 12px;')
        row.addWidget(self.interval)
        self.refresh_button = QPushButton('Зараз')
        self.refresh_button.setFixedWidth(88)
        checkmark = QPixmap(16, 16)
        checkmark.fill(Qt.GlobalColor.transparent)
        painter = QPainter(checkmark)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#5ee0af'), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(3, 8, 6, 11)
        painter.drawLine(6, 11, 13, 4)
        painter.end()
        self.refresh_success_icon = QIcon(checkmark)
        self.refresh_button.setIconSize(QSize(16, 16))
        self.set_refresh_status('idle')
        row.addWidget(self.refresh_button)
        layout.addLayout(row)
        layout = location_layout
        privacy_note = QLabel('Інформація про ваше місце знаходження є конфіденційною.')
        privacy_note.setWordWrap(True)
        privacy_note.setStyleSheet('color: #c0ccdc; font-size: 11px;')
        layout.addStretch(1)
        privacy_line = QFrame()
        privacy_line.setFixedHeight(1)
        privacy_line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(privacy_line)
        layout.addWidget(privacy_note)

        layout = section('Віджет', 1)
        self.widget_display = SideSelector('Показувати', self)
        for title, key in [('Віджет', 'widget'), ('Кнопку на панелі завдань', 'taskbar'), ('Обидва варіанти', 'both')]:
            self.widget_display.addItem(title, key)
        layout.addWidget(self.widget_display)
        taskbar_hint = QLabel('Експериментально: таймер на кнопці видно, коли Windows показує підписи програм. Стиль і масштаб застосовуються до віджета.')
        taskbar_hint.setWordWrap(True)
        taskbar_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(taskbar_hint)
        self.widget_options = CollapsiblePanel()
        layout.addWidget(self.widget_options)
        layout = self.widget_options.body
        self.topmost = QCheckBox('Показувати віджет поверх усіх вікон')
        self.widget_style = SideSelector('Оформлення', self)
        for key, title in WIDGET_STYLES.items():
            self.widget_style.addItem(title, key)
        self.position = SideSelector('Розташування віджета', self)
        self.position.setPlaceholderText('Довільна позиція')
        self.position.menu_columns = 3
        for title, key in [('Верх-ліво', 'top-left'), ('Верх-центр', 'top'), ('Верх-право', 'top-right'),
                           ('Низ-ліво', 'bottom-left'), ('Низ-центр', 'bottom'), ('Низ-право', 'bottom-right')]:
            self.position.addItem(title, key)
        appearance_row = QHBoxLayout()
        appearance_row.setSpacing(10)
        for selector in (self.widget_style, self.position):
            selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            appearance_row.addWidget(selector, 1)
        layout.addLayout(appearance_row)
        self.position.activated.connect(lambda _: self.position_requested.emit())
        self.widget_scale_label = QLabel()
        layout.addWidget(self.widget_scale_label)
        self.widget_scale = QSlider(Qt.Orientation.Horizontal)
        self.widget_scale.setStyleSheet(WIDGET_SCALE_SLIDER_STYLE)
        self.widget_scale.setMinimumHeight(32)
        self.widget_scale.setRange(75, 200)
        self.widget_scale.setSingleStep(5)
        self.widget_scale.setPageStep(25)
        self.widget_scale.setAccessibleName('Розмір віджета')
        self.widget_scale.valueChanged.connect(
            lambda value: self.widget_scale_label.setText(f'Розмір віджета: {value}%'))
        layout.addWidget(self.widget_scale)
        widget_hint = QLabel('Клік відкриває або приховує головне вікно. Перетягніть віджет для зміни позиції. Хрестик при наведенні приховує віджет.')
        widget_hint.setWordWrap(True)
        widget_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(widget_hint)
        widget_divider = QFrame()
        widget_divider.setFixedHeight(1)
        widget_divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(widget_divider)
        layout.addWidget(self.topmost)
        self.widget_display.currentIndexChanged.connect(self.sync_widget_options)

        layout = section('Звукові попередження', 3)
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
            separator = QHBoxLayout()
            separator.setContentsMargins(0, 10, 0, 4)
            separator.setSpacing(10)
            for index in range(2):
                line = QFrame()
                line.setFixedHeight(1)
                start, end = ('transparent', DIVIDER_COLOR) if index == 0 else (DIVIDER_COLOR, 'transparent')
                line.setStyleSheet('border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, '
                                  f'stop:0 {start}, stop:1 {end});')
                separator.addWidget(line, 1)
                if index == 0:
                    label = QLabel(title)
                    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    label.setStyleSheet(f'color: {DIVIDER_COLOR}; font-size: 12px; font-weight: 600;')
                    separator.addWidget(label)
            audio_layout.addLayout(separator)
            content = QVBoxLayout()
            audio_layout.addLayout(content)
            return content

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
            preview.clicked.connect(lambda checked=False, value=minutes: play_warning(value, self.selected_audio_language()))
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
            if message_id == 'audio.sound_check':
                label.setText(label.text() + ' (при запуску програми)')
            elif message_id == 'audio.disabled':
                label.setToolTip('Останнє підтвердження попередньою мовою при переході в беззвучний режим.')
            row.addWidget(checkbox)
            row.addWidget(label, 1)
            self.sound_controls[key] = checkbox
            checkbox.toggled.connect(self.changed)
            preview = QPushButton('Прослухати')
            preview.setStyleSheet('font-size: 12px; padding: 7px;')
            preview.setFixedWidth(96)
            preview.clicked.connect(lambda checked=False, ident=message_id: self.preview_message(ident))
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
            button.clicked.connect(lambda checked=False: self.preview_scenario(scenario, threats))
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
        startup, layout = update_group('Запуск програми')
        self.autostart = QCheckBox('Запускати разом із Windows')
        self.autostart.setToolTip('Після входу у Windows — одразу в трей. Після переміщення папки увімкніть опцію повторно. Якщо Windows вимкнула автозапуск, перевірте Диспетчер завдань.')
        layout.addWidget(self.autostart)
        self.autostart_error = QLabel()
        self.autostart_error.setWordWrap(True)
        self.autostart_error.setStyleSheet('color: #f6ad55; font-size: 12px;')
        self.autostart_error.hide()
        layout.addWidget(self.autostart_error)
        self.autostart.toggled.connect(self.change_autostart)
        startup_hint = QLabel('Після входу у Windows програма працюватиме в треї.')
        startup_hint.setWordWrap(True)
        startup_hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(startup_hint)
        updates_layout = section('Оновлення', 4)
        self.updates_grid = QGridLayout()
        self.updates_grid.setSpacing(12)
        self.updates_grid.setColumnStretch(0, 1)
        self.updates_grid.setColumnStretch(1, 1)
        self.updates_grid.setRowStretch(0, 1)
        self.updates_grid.setRowStretch(1, 1)
        updates_layout.addLayout(self.updates_grid)
        app_updates, layout = update_group('Оновлення програми')
        self.updates_grid.addWidget(app_updates, 0, 0)
        self.updates_grid.addWidget(graph_updates, 0, 1)
        self.updates_grid.addWidget(startup, 1, 1)
        self.auto_updates = QCheckBox('Перевіряти автоматично')
        self.auto_updates.setToolTip('Перевірка GitHub при запуску та кожні 6 годин. Завантаження — лише після вашого кліку.')
        layout.addWidget(self.auto_updates)
        self.update_status = QLabel(f'Версія {VERSION}. Завантаження й перезапуск — лише після вашого кліку.')
        self.update_status.setWordWrap(True)
        self.update_status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.update_status)
        self.update_notes = QLabel()
        self.update_notes.setWordWrap(True)
        self.update_notes.setTextFormat(Qt.TextFormat.PlainText)
        self.update_notes.hide()
        layout.addWidget(self.update_notes)
        self.update_button = QPushButton('Перевірити оновлення')
        layout.addWidget(self.update_button)
        alert_updates, layout = update_group('Оновлення повітряних тривог')
        self.updates_grid.addWidget(alert_updates, 1, 0)
        alert_status = QLabel('Перевірка кожні 15 секунд через спільний серверний кеш. '
                              'Джерело: Alerts.in.ua. Можливі затримки оновлення даних.')
        alert_status.setWordWrap(True)
        alert_status.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(alert_status)
        self.auto_alert_updates = QCheckBox('Оновлювати автоматично')
        self.auto_alert_updates.setToolTip('Автоматично перевіряти стан тривог кожні 15 секунд.')
        layout.addWidget(self.auto_alert_updates)
        self.alert_update_button = QPushButton('Перевірити зараз')
        self.alert_update_button.setToolTip('Отримати стан тривог зі спільного кешу сервера.')
        layout.addWidget(self.alert_update_button)
        layout = section(f'BlackoutTracker · {VERSION}', 5)
        about = QLabel(
            '<p><b>Безкоштовний помічник для планування дня зі світлом.</b><br>'
            'Portable-застосунок для Windows із відкритим кодом. Користування безкоштовне; '
            'встановлювати Python чи інші компоненти не потрібно.</p>'
            '<p><b>Проєкт та автор</b><br>'
            'BlackoutTracker розвиває <a href="https://github.com/akoval29">akoval29</a>. '
            'Код і нові версії доступні в '
            '<a href="https://github.com/akoval29/BlackoutTracker">репозиторії на GitHub</a>. '
            'Є ідея або знайшли помилку? '
            '<a href="https://github.com/akoval29/BlackoutTracker/issues">Напишіть у розділі Issues</a>.</p>'
            '<p><b>Як це працює</b><br>'
            'Оберіть регіон і чергу: програма періодично перевіряє графік, показує відлік '
            'до наступної події та зберігає зміни в журналі. Є віджет і звукові попередження. '
            'Після закриття вікна програма продовжує працювати в треї. '
            'Усі години — за Києвом; налаштування, кеш і журнал зберігаються локально.</p>'
            '<p><b>Джерело даних і подяка</b><br>'
            'Графіки надходять із відкритого проєкту '
            '<a href="https://github.com/uapowerguardkit/outage-data-ua">outage-data-ua</a> '
            '(раніше Baskerville42/outage-data-ua). Він збирає дані з публічних сторінок постачальників. '
            'Дякуємо Alexander Tartmin, зазначеному в '
            '<a href="https://github.com/uapowerguardkit/outage-data-ua/blob/main/LICENSE">ліцензії проєкту</a>, '
            'та всім його учасникам за відкриті дані.</p>'
            '<p><b>Що варто знати</b><br>'
            'Графік — це план, а не вимірювання наявності електрики. Під час екстрених відключень '
            'він може не діяти. Без інтернету показується збережений графік; застарілі дані позначаються. '
            'Знак ∞ означає, що час наступної події невідомий, а не гарантію безперервного світла.</p>')
        about.setWordWrap(True)
        about.setTextFormat(Qt.TextFormat.RichText)
        about.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        about.setOpenExternalLinks(True)
        about.setStyleSheet('font-size: 13px; color: #d5dfed;')
        # Keep links readable on the dark panel without changing other labels.
        about.setText(about.text().replace('<a href=', '<a style="color: #86e9cf;" href='))
        self.about_scroll = self.section_scrolls[5]
        layout.addWidget(about)
        layout = section('Спливаючі сповіщення', 2)
        self.toasts_enabled = QCheckBox('Увімкнено')
        self.toasts_enabled.setAccessibleName('Увімкнути всі спливаючі сповіщення')
        self.section_headers[2].addStretch()
        self.section_headers[2].addWidget(self.toasts_enabled)
        self.toasts_enabled.toggled.connect(self.changed)
        note = QLabel('Виберіть, які повідомлення показувати та як довго. '
                      'Час відраховується після появи. Звуки налаштовуються окремо у вкладці «Звук».')
        note.setWordWrap(True)
        note.setStyleSheet('color: #c0ccdc; font-size: 12px;')
        layout.addWidget(note)
        self.toast_controls = {}
        self.toast_rows = {}
        self.toast_previews = {}
        self.toast_row_effects = {}
        self.toast_content = self.section_scrolls[2].widget()
        self.toast_content_effect = QGraphicsOpacityEffect(self.toast_content)
        self.toast_content_effect.setOpacity(0.4)
        self.toast_content.setGraphicsEffect(self.toast_content_effect)
        for index, (kind, title) in enumerate(TOAST_TYPES.items()):
            if index:
                divider = QFrame()
                divider.setFixedHeight(1)
                divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
                layout.addWidget(divider)
            row = QHBoxLayout()
            row.setSpacing(10)
            enabled = QCheckBox()
            enabled.setAccessibleName(f'Показувати: {title}')
            enabled.setToolTip(f'Показувати: {title}')
            row.addWidget(enabled, 0, Qt.AlignmentFlag.AlignTop)
            content = QWidget()
            body = QVBoxLayout(content)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(3)
            controls = QHBoxLayout()
            heading = QLabel(title)
            heading.setWordWrap(True)
            controls.addWidget(heading, 1)
            controls.addWidget(QLabel('Тривалість'))
            seconds = DurationInput()
            seconds.setRange(3, 30)
            seconds.setSuffix(' с')
            seconds.setAccessibleName(f'Тривалість: {title}')
            seconds.setStyleSheet('QSpinBox { min-height: 22px; padding: 1px 4px; }')
            controls.addWidget(seconds)
            preview = QPushButton('Приклад')
            preview.setStyleSheet('QPushButton { padding: 4px 12px; }')
            preview.setAccessibleName(f'Переглянути приклад: {title}')
            enabled.setFixedHeight(max(preview.sizeHint().height(), seconds.sizeHint().height()))
            preview.clicked.connect(lambda checked=False, value=kind: self.toast_preview_requested.emit(value))
            controls.addWidget(preview)
            body.addLayout(controls)
            if kind in ('air_raid', 'all_clear'):
                hint = QLabel('Для вибраної локації, за актуальними даними Alerts.in.ua.')
                hint.setWordWrap(True)
                hint.setStyleSheet('color: #c0ccdc; font-size: 12px;')
                body.addWidget(hint)
            effect = QGraphicsOpacityEffect(content)
            effect.setOpacity(0.4)
            content.setGraphicsEffect(effect)
            self.toast_row_effects[kind] = effect
            self.toast_rows[kind] = content
            self.toast_previews[kind] = preview
            row.addWidget(content, 1)
            layout.addLayout(row)
            enabled.toggled.connect(self.sync_toast_controls)
            enabled.toggled.connect(self.changed)
            seconds.valueChanged.connect(self.changed)
            self.toast_controls[kind] = (enabled, seconds)
        self.toast_position = SideSelector('Розташування сповіщень', self)
        self.toast_position.menu_columns = 3
        for value, label in TOAST_POSITIONS.items():
            self.toast_position.addItem(label, value)
        self.toast_position.currentIndexChanged.connect(self.changed)
        layout.addWidget(self.toast_position)
        toast_divider = QFrame()
        toast_divider.setFixedHeight(1)
        toast_divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(toast_divider)
        self.toast_topmost = QCheckBox('Поверх усіх вікон')
        self.toast_topmost.toggled.connect(self.changed)
        display_row = QHBoxLayout()
        display_row.addWidget(QLabel('Відображення'), 1)
        display_row.addWidget(self.toast_topmost)
        layout.addLayout(display_row)
        self.toasts_enabled.toggled.connect(self.sync_toast_controls)
        from blackout_tracker.ui.bug_report_panel import BugReportPanel
        layout = section('Повідомити про баг', 6)
        self.bug_report = BugReportPanel(self)
        layout.addWidget(self.bug_report)
        layout = self.root_layout
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color: #f6ad55;')
        self.error.hide()
        layout.addWidget(self.error)
        self.tab_transition = TabTransition(self)
        self.current_tab = self.tabs.currentIndex()
        self.tabs.currentChanged.connect(self.select_tab)
        self.load(preferences)
        self.region_selector.currentIndexChanged.connect(self.region_changed)
        for signal in (self.queue_selector.currentTextChanged, self.interval.valueChanged,
                       self.position.currentIndexChanged, self.widget_display.currentIndexChanged, self.widget_style.currentIndexChanged, self.widget_scale.valueChanged, self.topmost.toggled, self.notify_5.toggled, self.notify_10.toggled, self.auto_updates.toggled, self.auto_alert_updates.toggled):
            signal.connect(self.changed)
        self.audio_language_group.buttonToggled.connect(self.audio_mode_changed)
        self.sync_audio_controls()
        # Wheel input scrolls the page, including when a control has focus.
        for control in self.findChildren(QWidget):
            if not isinstance(control, (QComboBox, QSpinBox, QSlider)):
                continue
            control.installEventFilter(self)
            if isinstance(control, QSpinBox):
                control.lineEdit().installEventFilter(self)
        self.tabs.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel:
            viewport = self.section_scrolls[self.tabs.currentIndex()].viewport()
            wheel = QWheelEvent(viewport.mapFromGlobal(event.globalPosition()), event.globalPosition(),
                                event.pixelDelta(), event.angleDelta(), event.buttons(),
                                event.modifiers(), event.phase(), event.inverted(), event.source())
            QApplication.sendEvent(viewport, wheel)
            event.accept()
            return True
        return super().eventFilter(watched, event)

    def sync_toast_controls(self, *_):
        master = self.toasts_enabled.isChecked()
        self.toast_content.setEnabled(master)
        self.toast_content_effect.setEnabled(not master)
        if not master:
            self.toast_position.menu.dismiss(animated=False)
        for kind, (enabled, seconds) in self.toast_controls.items():
            self.toast_rows[kind].setEnabled(enabled.isChecked())
            self.toast_row_effects[kind].setEnabled(master and not enabled.isChecked())

    def selected_audio_language(self):
        button = self.audio_language_group.checkedButton()
        return button.property('language') if button else 'ua'

    def sync_widget_options(self, *_):
        expanded = self.widget_display.currentData() != 'taskbar'
        if not expanded:
            for selector in self.widget_options.findChildren(SideSelector):
                selector.menu.dismiss(animated=False)
        self.widget_options.set_expanded(expanded, animate=not self.loading and self.section_cards[1].isVisible())

    def sync_audio_controls(self):
        enabled = self.selected_audio_language() != 'none'
        self.audio_content.setEnabled(enabled)
        self.audio_content_effect.setEnabled(not enabled)

    def audio_mode_changed(self, _button, checked):
        if checked:
            self.sync_audio_controls()
            self.changed()

    def fill_locations(self, depth, parent=None, selected=None):
        selector = self.location_selectors[depth]
        blocked = selector.blockSignals(True)
        try:
            selector.clear()
            selector.addItem('Не обрано' if depth == 0 else 'Не уточнювати', None)
            rows = children(parent) if depth == 0 or parent else []
            for row in rows:
                selector.addItem(row['name'], row['uid'])
            selector.setCurrentIndex(max(0, selector.findData(selected)))
            selector.setEnabled(depth == 0 or bool(rows))
            selector.setToolTip(selector.currentText())
        finally:
            selector.blockSignals(blocked)

    def location_changed(self, depth):
        for next_depth in range(depth + 1, 3):
            self.fill_locations(next_depth, self.location_selectors[next_depth - 1].currentData())
        self.changed()

    def selected_location(self):
        return next((s.currentData() for s in reversed(self.location_selectors) if s.currentData()), None)

    def preview_scenario(self, scenario_id, threats=()):
        try:
            play_scenario(scenario_id, self.selected_audio_language(), threats)
        except (OSError, ValueError, KeyError, RuntimeError):
            self.error.setText('Не вдалося відтворити аудіо.')
            self.error.show()

    def preview_message(self, message_id):
        try:
            play_message(message_id, self.selected_audio_language())
        except (OSError, ValueError, KeyError, RuntimeError):
            self.error.setText('Не вдалося відтворити аудіо.')
            self.error.show()


    def dismiss_selector_menus(self, *_):
        # Popups must not float over a different page or a scrolled-away control.
        for selector in self.findChildren(SideSelector):
            selector.menu.dismiss(animated=False)

    def select_tab(self, index):
        self.dismiss_selector_menus()
        previous = self.current_tab
        old_card = self.section_cards[previous]
        animate = self.isVisible() and previous != index
        before = None
        if animate:
            # A rapid second click continues from the image currently on screen.
            before = (self.tab_transition.grab() if self.tab_transition.isVisible()
                      else old_card.grab())
        self.tab_transition.finish()
        for order, card in self.section_cards.items():
            card.setVisible(order == index)
        self.current_tab = index
        self.root_layout.invalidate()
        self.root_layout.activate()
        if animate:
            card = self.section_cards[index]
            self.tab_transition.start(before, card.grab(), card.geometry(),
                                      1 if index > previous else -1)

    def resizeEvent(self, event):
        if hasattr(self, 'tab_transition'):
            self.tab_transition.finish()
        super().resizeEvent(event)

    def hideEvent(self, event):
        if hasattr(self, 'tab_transition'):
            self.tab_transition.finish()
        super().hideEvent(event)

    def set_refresh_status(self, status):
        text, color = {
            'idle': ('Зараз', '#f2f6fc'),
            'loading': ('Оновлення…', '#c0ccdc'),
            'success': ('Оновлено', '#5ee0af'),
            'error': ('Помилка', '#f87171'),
        }[status]
        self.refresh_button.setText(text)
        self.refresh_button.setIcon(self.refresh_success_icon if status == 'success' else QIcon())
        self.refresh_button.setStyleSheet(f'font-size: 12px; padding: 9px 4px; color: {color};')
        self.refresh_button.setToolTip('Оновити графік зараз')

    def refresh_autostart(self):
        self.autostart.blockSignals(True)
        try:
            self.autostart.setChecked(autostart.is_enabled())
            self.autostart.setEnabled(sys.platform == 'win32')
            self.autostart_error.hide()
        except OSError as exc:
            self.autostart.setEnabled(False)
            self.autostart_error.setText(f'Не вдалося перевірити автозапуск: {exc}')
            self.autostart_error.show()
        finally:
            self.autostart.blockSignals(False)

    def change_autostart(self, enabled):
        if self.loading:
            return
        try:
            autostart.set_enabled(enabled)
        except OSError as exc:
            self.refresh_autostart()
            self.autostart_error.setText(f'Не вдалося змінити автозапуск: {exc}')
            self.autostart_error.show()
        else:
            self.refresh_autostart()

    def region_changed(self, *_):
        group = self.queue_selector.currentText()
        region = self.region_selector.currentData()
        self.loading = True
        try:
            self.queue_selector.clear()
            self.queue_selector.addItems(groups_for(region))
            self.queue_selector.setCurrentText(valid_group(region, group))
        finally:
            self.loading = False
        self.changed()

    def changed(self, *_):
        if not self.loading:
            self.saved.emit(self.values())

    def load(self, preferences):
        self.refresh_autostart()
        self.loading = True
        try:
            path = location_path(preferences.get('alert_location_uid'))
            for depth in range(3):
                parent = path[depth - 1] if depth and depth <= len(path) else None
                self.fill_locations(depth, parent, path[depth] if depth < len(path) else None)
            self.region_selector.blockSignals(True)
            self.region_selector.setCurrentIndex(self.region_selector.findData(preferences['region']))
            self.region_selector.blockSignals(False)
            self.queue_selector.clear()
            self.queue_selector.addItems(groups_for(preferences['region']))
            self.queue_selector.setCurrentText(preferences['group'])
            self.topmost.setChecked(preferences['overlay_topmost'])
            self.load_overlay_position(preferences)
            self.widget_display.setCurrentIndex(self.widget_display.findData(preferences.get('overlay_display', 'widget')))
            self.widget_style.setCurrentIndex(self.widget_style.findData(preferences.get('overlay_style', 'gradient')))
            self.widget_scale.setValue(preferences.get('overlay_scale', 100))
            self.widget_scale_label.setText(f'Розмір віджета: {self.widget_scale.value()}%')
            self.interval.setValue(preferences['refresh_minutes'])
            for key, checkbox in self.sound_controls.items():
                checkbox.setChecked(preferences.get(key, False))
            self.legacy_audio_fragments = dict(preferences.get('audio_fragments', {}))
            self.legacy_alert_switches = {key: preferences.get(key, True) for key in ('notify_air_raid', 'notify_all_clear')}
            for key, checkbox in self.scenario_controls.items():
                checkbox.setChecked(preferences.get('audio_scenarios', {}).get(key, True))
            for key, checkbox in self.threat_controls.items():
                checkbox.setChecked(preferences.get('audio_threats', {}).get(key, True))
            self.notify_5.setChecked(preferences['notify_5_minutes'])
            self.notify_10.setChecked(preferences['notify_10_minutes'])
            self.audio_language_buttons.get(preferences.get('audio_language'), self.audio_language_buttons['ua']).setChecked(True)
            self.sync_audio_controls()
            self.auto_updates.setChecked(preferences.get('check_updates', True))
            self.auto_alert_updates.setChecked(preferences.get('auto_alert_updates', True))
            self.toast_position.setCurrentIndex(self.toast_position.findData(preferences.get('toast_position', 'bottom-right')))
            self.toast_topmost.setChecked(preferences.get('toast_topmost', True))
            self.toasts_enabled.setChecked(preferences.get('toasts_enabled', True))
            for kind, config in normalize_toasts(preferences.get('toasts')).items():
                enabled, seconds = self.toast_controls[kind]
                enabled.setChecked(config['enabled'])
                seconds.setValue(config['seconds'])
            self.sync_toast_controls()
            self.sync_widget_options()
            self.error.clear()
            self.error.hide()
        finally:
            self.loading = False

    def load_overlay_position(self, preferences):
        self.last_overlay_preset = preferences['overlay_position']
        blocked = self.position.blockSignals(True)
        try:
            self.position.setCurrentIndex(-1 if preferences.get('overlay_coordinates') is not None
                                          else self.position.findData(self.last_overlay_preset))
        finally:
            self.position.blockSignals(blocked)
        for index, button in enumerate(self.position.menu.buttons):
            button.setChecked(index == self.position.currentIndex())

    def values(self):
        return {**{key: checkbox.isChecked() for key, checkbox in self.sound_controls.items()}, 'toast_position': self.toast_position.currentData(),
                **self.legacy_alert_switches,
                'audio_fragments': self.legacy_audio_fragments,
                'audio_scenarios': {key: checkbox.isChecked() for key, checkbox in self.scenario_controls.items()},
                'audio_threats': {key: checkbox.isChecked() for key, checkbox in self.threat_controls.items()},
                'toasts_enabled': self.toasts_enabled.isChecked(),
                'toast_topmost': self.toast_topmost.isChecked(),
                'toasts': {kind: {'enabled': enabled.isChecked(), 'seconds': seconds.value()}
                           for kind, (enabled, seconds) in self.toast_controls.items()},
                'alert_location_uid': self.selected_location(), 'region': self.region_selector.currentData(), 'group': self.queue_selector.currentText(), 'overlay_topmost': self.topmost.isChecked(),
                'refresh_minutes': self.interval.value(), 'notify_5_minutes': self.notify_5.isChecked(),
                'notify_10_minutes': self.notify_10.isChecked(), 'overlay_position': self.position.currentData() or self.last_overlay_preset,
                'audio_language': self.selected_audio_language(), 'check_updates': self.auto_updates.isChecked(),
                'auto_alert_updates': self.auto_alert_updates.isChecked(),
                'overlay_scale': self.widget_scale.value(), 'overlay_style': self.widget_style.currentData(),
                'overlay_display': self.widget_display.currentData()}

