"""Build the widget page controls and signal connections."""
from blackout_tracker.ui.theme import SETTINGS_CAPTION_STYLE
from blackout_tracker.ui.components.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.theme import WIDGET_SCALE_SLIDER_STYLE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QButtonGroup, QSlider, QSizePolicy
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.core.settings import WIDGET_STYLES, AIR_VARIANTS
from blackout_tracker.ui.components.collapsible_panel import CollapsiblePanel
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.core.resources import ASSETS_DIRECTORY
from blackout_tracker.ui.widgets.widget_style_preview import WidgetStylePreview, widget_style_snapshots
from blackout_tracker.ui.widgets.taskbar_preview import TaskbarPreview
from blackout_tracker.ui.settings_pages.page_layout import section, group, switch_row, inline_choices

def build_style_choices(self, layout):
    for key, title in WIDGET_STYLES.items():
        self.widget_style.addItem(title, key)
    self.position = SideSelector('Розташування віджета', self)
    self.position.setPlaceholderText('Довільна позиція')
    self.position.menu_columns = 3
    for title, key in [('Верх-ліво', 'top-left'), ('Верх-центр', 'top'), ('Верх-право', 'top-right'),
                       ('Низ-ліво', 'bottom-left'), ('Низ-центр', 'bottom'), ('Низ-право', 'bottom-right')]:
        self.position.addItem(title, key)
    self.widget_style.hide()
    style_grid = QGridLayout()
    style_grid.setSpacing(8)
    self.widget_style_buttons = QButtonGroup(self)
    self.widget_air_indicator = ToggleSwitch('Індикатор повітряної тривоги')
    snapshots = widget_style_snapshots([*WIDGET_STYLES, *AIR_VARIANTS.values()])
    for index, (key, title) in enumerate(WIDGET_STYLES.items()):
        button = WidgetStylePreview(title, snapshots[key])
        self.widget_style_buttons.addButton(button, index)
        style_grid.addWidget(button, index // 3, index % 3)
        style_grid.setColumnStretch(index % 3, 1)
    self.widget_style_buttons.idClicked.connect(self.widget_style.setCurrentIndex)
    self.widget_style.currentIndexChanged.connect(
        lambda index: self.widget_style_buttons.button(index).setChecked(True) if index >= 0 else None)
    self.widget_style_buttons.button(self.widget_style.currentIndex()).setChecked(True)
    layout.addLayout(style_grid)
    switch_row(layout, 'Індикатор повітряної тривоги', self.widget_air_indicator, compact=True)

    def refresh_previews(enabled):
        for index, key in enumerate(WIDGET_STYLES):
            button = self.widget_style_buttons.button(index)
            button.snapshot = snapshots[AIR_VARIANTS[key] if enabled else key]
            button.update()

    self.widget_air_indicator.toggled.connect(refresh_previews)


def build_widget_page(self):
    layout = section(self, 'Віджет', 1)
    widget_layout = layout
    widget_heading = self.section_headers[1]
    widget_heading.setSpacing(8)
    display_heading = widget_heading.itemAt(0).widget()
    display_heading.setText('Режим показу')
    self.widget_display = SideSelector('Показувати', self)
    for title, key in [('Віджет', 'widget'), ('Кнопку на панелі завдань', 'taskbar'), ('Обидва варіанти', 'both')]:
        self.widget_display.addItem(title, key)
    self.widget_display_buttons, _ = inline_choices(
        self, widget_heading, self.widget_display, ['Віджет', 'Панель завдань', 'Обидва варіанти'])
    for index, button in enumerate(self.widget_display_buttons.buttons()):
        button.setMinimumHeight(30)
        button.setStyleSheet('QPushButton { font-size: 12px; padding: 4px 10px; }')
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setFixedWidth(button.sizeHint().width())
        widget_heading.itemAt(1).layout().setColumnStretch(index, 0)
    widget_heading.addSpacing(12)
    widget_heading.addStretch(1)
    self.widget_help_button = QPushButton('Довідка')
    self.widget_help_button.setCheckable(True)
    self.widget_help_button.setAccessibleName('Показати або приховати довідку про віджет')
    self.widget_help_button.setStyleSheet('QPushButton { padding: 4px 12px; font-size: 12px; }')
    widget_heading.addWidget(self.widget_help_button)
    self.widget_help = CollapsiblePanel()
    self.widget_help_text = QLabel()
    self.widget_help_text.setTextFormat(Qt.TextFormat.MarkdownText)
    self.widget_help_text.setText((ASSETS_DIRECTORY / 'widget-readme.md').read_text(encoding='utf-8'))
    self.widget_help_text.setWordWrap(True)
    self.widget_help_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    self.widget_help_text.setStyleSheet('color: #c0ccdc; font-size: 12px; padding: 8px;')
    self.widget_help.body.addWidget(self.widget_help_text)
    layout.addWidget(self.widget_help)
    self.widget_help.set_expanded(False, animate=False)
    self.widget_help_button.toggled.connect(self.widget_help.set_expanded)
    widget_heading.addSpacing(6)
    widget_heading.addWidget(self.widget_toggle)
    self.widget_options = CollapsiblePanel()
    layout.addWidget(self.widget_options)
    self.taskbar_example = CollapsiblePanel()
    layout.addWidget(self.taskbar_example)
    group(self.taskbar_example.body, 'Приклад на панелі завдань')
    self.taskbar_example.body.addWidget(TaskbarPreview())
    hint = QLabel('Кнопка BT показує час до вимкнення або відновлення світла за графіком. '
                  'Натисніть її, щоб відкрити основне вікно.')
    hint.setWordWrap(True)
    self.taskbar_example.body.addWidget(hint)
    captions = QLabel('Якщо видно лише значок BT, увімкніть підписи кнопок панелі завдань у Windows.')
    captions.setWordWrap(True)
    captions.setStyleSheet(SETTINGS_CAPTION_STYLE)
    self.taskbar_example.body.addWidget(captions)
    self.taskbar_example.set_expanded(False, animate=False)
    for panel in (self.widget_options, self.taskbar_example):
        panel.animation.finished.connect(self.finish_widget_collapse)
    layout = self.widget_options.body
    group(layout, 'Оформлення')
    self.topmost = ToggleSwitch('Показувати віджет поверх усіх вікон')
    self.widget_style = SideSelector('Оформлення', self)
    self.widget_style.label = ''
    build_style_choices(self, layout)
    sliders = QGridLayout()
    sliders.setHorizontalSpacing(20)
    sliders.setVerticalSpacing(2)
    layout.addLayout(sliders)

    def percentage_slider(column, title, minimum, maximum):
        label = QLabel()
        label.setStyleSheet('font-size: 12px;')
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setStyleSheet(WIDGET_SCALE_SLIDER_STYLE)
        slider.setMinimumHeight(32)
        slider.setTracking(False)
        slider.setRange(minimum, maximum)
        slider.setSingleStep(5)
        slider.setPageStep(25)
        slider.setAccessibleName(title)
        label.setBuddy(slider)
        def show_value(value):
            label.setText(f'{title}: {value}%')
        slider.valueChanged.connect(show_value)
        slider.sliderMoved.connect(show_value)
        slider.setValue(100)
        sliders.setColumnStretch(column, 1)
        sliders.addWidget(label, 0, column)
        sliders.addWidget(slider, 1, column)
        return slider

    self.widget_scale = percentage_slider(0, 'Розмір віджета', 75, 200)
    self.widget_opacity = percentage_slider(1, 'Прозорість', 10, 100)
    self.widget_opacity.setToolTip('100% — звичайний вигляд. Менше значення робить віджет прозорішим.')
    self.widget_opacity.sliderMoved.connect(self.opacity_preview_requested)
    group(layout, 'Розташування')
    self.position_buttons, self.sync_position_buttons = inline_choices(self, layout, self.position, directions=True)
    self.custom_position_note = QLabel('Довільна позиція — віджет переміщено вручну.')
    self.custom_position_note.setWordWrap(True)
    self.custom_position_note.setStyleSheet(SETTINGS_CAPTION_STYLE)
    layout.addWidget(self.custom_position_note)
    self.position.currentIndexChanged.connect(lambda index: self.custom_position_note.setVisible(index < 0))
    self.position.activated.connect(lambda _: self.position_requested.emit())
    switch_row(layout, 'Поверх усіх вікон', self.topmost, compact=True)
    widget_layout.addStretch(1)
    self.widget_display.currentIndexChanged.connect(self.sync_widget_options)

