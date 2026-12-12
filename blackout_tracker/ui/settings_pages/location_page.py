"""Build the location page controls and signal connections."""
from blackout_tracker.ui.theme import SETTINGS_HINT_STYLE, SETTINGS_CAPTION_STYLE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.power.regions import DEFAULT_REGION, groups_for
from blackout_tracker.ui.components.location_selection import LOCATION_LABELS
from blackout_tracker.ui.widgets.air_alert_card import AirAlertCard
from blackout_tracker.ui.settings_pages.page_layout import section, footer

def build_location_page(self):
    layout = section(self, 'Місце перебування', 0)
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
    location_hint = QLabel('Спільна локація для тривог і графіків. Район та громада уточнюють територію тривог.')
    location_hint.setWordWrap(True)
    location_hint.setStyleSheet(SETTINGS_HINT_STYLE)
    self.location_selectors = []
    def location_field(body, selector):
        field = QVBoxLayout()
        field.setSpacing(4)
        caption = QLabel(selector.label)
        caption.setStyleSheet('color: #aabbd0; font-size: 11px;')
        caption.setBuddy(selector)
        selector.label = ''
        selector.setStyleSheet('QComboBox { color: #e4edf9; font-size: 12px; '
                              'font-weight: 600; padding: 9px 7px; }')
        field.addWidget(caption)
        field.addWidget(selector)
        body.addLayout(field)

    for level, label in enumerate(LOCATION_LABELS):
        selector = SideSelector(label, self)
        selector.setAccessibleName(f'{label} для тривог і графіків')
        selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        selector.currentIndexChanged.connect(lambda _, depth=level: self.location_changed(depth))
        selector.currentTextChanged.connect(selector.setToolTip)
        self.location_selectors.append(selector)
        location_field(layout, selector)
    layout.addWidget(location_hint)
    self.air_alert_card = AirAlertCard()
    self.location_note = self.air_alert_card.details
    self.location_note.setWordWrap(True)
    self.location_note.setStyleSheet(SETTINGS_HINT_STYLE)
    layout.addWidget(self.air_alert_card)
    self.region_selector = self.location_selectors[0]
    self._power_region = None
    self.operator_selector = SideSelector('Оператор електромереж', self)
    self.operator_selector.setAccessibleName('Оператор електромереж')
    self.operator_selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    self.operator_selector.currentTextChanged.connect(self.operator_selector.setToolTip)
    self.queue_selector = SideSelector('Черга відключень', self)
    self.queue_selector.addItems(groups_for(DEFAULT_REGION))
    self.queue_selector.setAccessibleName('Черга відключень електроенергії')
    self.queue_selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    layout = power_column
    location_field(layout, self.operator_selector)
    location_field(layout, self.queue_selector)
    self.power_coverage_note = QLabel('Графіки для цієї території поки недоступні. Тривоги працюють для обраної локації.')
    self.power_coverage_note.setWordWrap(True)
    self.power_coverage_note.setStyleSheet('color: #ffd18c; font-size: 12px;')
    layout.addWidget(self.power_coverage_note)
    queue_hint = QLabel('Оберіть чергу для вашої адреси. Її можна дізнатися у постачальника електроенергії.')
    queue_hint.setWordWrap(True)
    queue_hint.setStyleSheet(SETTINGS_HINT_STYLE)
    layout.addWidget(queue_hint)
    layout = location_layout
    privacy_note = QLabel('Інформація про ваше місце знаходження є конфіденційною.')
    privacy_note.setWordWrap(True)
    privacy_note.setStyleSheet(SETTINGS_CAPTION_STYLE)
    footer(layout, privacy_note)

