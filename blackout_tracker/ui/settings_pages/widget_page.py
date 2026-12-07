"""Build the widget page controls and signal connections."""
from blackout_tracker.ui.styled_button import StyledButton as QPushButton
from blackout_tracker.ui.theme import WIDGET_SCALE_SLIDER_STYLE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QButtonGroup, QSlider
from blackout_tracker.ui.side_selector import SideSelector
from blackout_tracker.settings import WIDGET_STYLES
from blackout_tracker.ui.collapsible_panel import CollapsiblePanel
from blackout_tracker.ui.toggle_switch import ToggleSwitch
from blackout_tracker.resources import ASSETS_DIRECTORY
from blackout_tracker.ui.widget_style_preview import WidgetStylePreview, widget_style_snapshots
from blackout_tracker.ui.settings_pages.page_layout import section, group, switch_row, inline_choices

def build_widget_page(self):
    layout = section(self, 'Віджет', 1)
    widget_layout = layout
    widget_heading = self.section_headers[1]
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
    self.widget_toggle = ToggleSwitch('Увімкнути або вимкнути віджет')
    widget_heading.addWidget(self.widget_toggle)
    self.widget_display = SideSelector('Показувати', self)
    for title, key in [('Віджет', 'widget'), ('Кнопку на панелі завдань', 'taskbar'), ('Обидва варіанти', 'both')]:
        self.widget_display.addItem(title, key)
    group(layout, 'Відображення')
    self.widget_display_buttons, _ = inline_choices(self, 
        layout, self.widget_display, ['Віджет', 'Панель завдань', 'Обидва варіанти'])
    self.widget_options = CollapsiblePanel()
    layout.addWidget(self.widget_options)
    layout = self.widget_options.body
    group(layout, 'Оформлення')
    self.topmost = ToggleSwitch('Показувати віджет поверх усіх вікон')
    self.widget_style = SideSelector('Оформлення', self)
    self.widget_style.label = ''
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
    snapshots = widget_style_snapshots(WIDGET_STYLES)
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
    self.widget_scale_label = QLabel()
    self.widget_scale_label.setStyleSheet('font-size: 12px;')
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
    group(layout, 'Розташування')
    self.position_buttons, self.sync_position_buttons = inline_choices(self, layout, self.position, directions=True)
    self.custom_position_note = QLabel('Довільна позиція — віджет переміщено вручну.')
    self.custom_position_note.setWordWrap(True)
    self.custom_position_note.setStyleSheet('color: #c0ccdc; font-size: 11px;')
    layout.addWidget(self.custom_position_note)
    self.position.currentIndexChanged.connect(lambda index: self.custom_position_note.setVisible(index < 0))
    self.position.activated.connect(lambda _: self.position_requested.emit())
    switch_row(layout, 'Поверх усіх вікон', self.topmost, compact=True)
    widget_layout.addStretch(1)
    self.widget_display.currentIndexChanged.connect(self.sync_widget_options)

