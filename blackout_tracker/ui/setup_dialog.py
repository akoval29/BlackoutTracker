from PySide6.QtWidgets import QVBoxLayout, QLabel, QComboBox, QDialog, QDialogButtonBox
from blackout_tracker.power.regions import DEFAULT_REGION, REGIONS, groups_for, region_for_location, location_for_region, default_operator, operators_for
from blackout_tracker.ui.components.location_selection import LOCATION_LABELS, fill_location_selector, selected_location


class SetupDialog(QDialog):
    def __init__(self, group, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Налаштування BlackoutTracker')
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        title = QLabel('Оберіть локацію та чергу')
        title.setStyleSheet('font-size: 24px; font-weight: 600;')
        layout.addWidget(title)
        self.location_selectors = []
        for depth, label in enumerate(LOCATION_LABELS):
            selector = QComboBox()
            selector.setAccessibleName(label + ' для тривог і графіків')
            fill_location_selector(selector, depth, selected=location_for_region(DEFAULT_REGION) if depth == 0 else None,
                                   parent=self.location_selectors[-1].currentData() if depth else None)
            selector.currentIndexChanged.connect(lambda _, level=depth: self.location_changed(level))
            self.location_selectors.append(selector)
            layout.addWidget(QLabel(label))
            layout.addWidget(selector)
        self.region_selector = self.location_selectors[0]
        note = QLabel('Одна локація для тривог і графіків. Район і громаду можна не уточнювати. Для графіка додатково оберіть оператора та чергу.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        source_note = QLabel('Графік може змінюватися й не підтверджує фактичну наявність світла.')
        source_note.setWordWrap(True)
        source_note.setObjectName('muted')
        layout.addWidget(source_note)
        self.operator_selector = QComboBox()
        layout.addWidget(QLabel('Оператор електромереж'))
        layout.addWidget(self.operator_selector)
        self.queue_selector = QComboBox()
        self.queue_selector.addItems(groups_for(DEFAULT_REGION))
        self.queue_selector.setCurrentText(group)
        self.queue_selector.setAccessibleName('Черга відключень')
        layout.addWidget(QLabel('Черга відключень для вашої адреси'))
        layout.addWidget(self.queue_selector)
        self.coverage_note = QLabel('Графіки для цієї території поки недоступні. Можна користуватися повітряними тривогами.')
        self.coverage_note.setWordWrap(True)
        layout.addWidget(self.coverage_note)
        self.operator_selector.currentIndexChanged.connect(self.update_groups)
        self.update_operators()
        self.queue_selector.setCurrentText(group)
        buttons = QDialogButtonBox()
        buttons.addButton('Зберегти', QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton('Скасувати', QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_location(self):
        return selected_location(self.location_selectors)

    def location_changed(self, depth):
        for next_depth in range(depth + 1, 3):
            fill_location_selector(self.location_selectors[next_depth], next_depth,
                                   self.location_selectors[next_depth - 1].currentData())
        if depth == 0:
            self.update_operators()

    def selected_region(self):
        return region_for_location(self.selected_location())

    def update_operators(self, *_):
        region = self.selected_region()
        self.operator_selector.blockSignals(True)
        self.operator_selector.clear()
        for operator in operators_for(region):
            self.operator_selector.addItem(operator['name'], operator['key'])
        self.operator_selector.setCurrentIndex(self.operator_selector.findData(default_operator(region)))
        self.operator_selector.blockSignals(False)
        self.operator_selector.setEnabled(bool(operators_for(region)))
        self.coverage_note.setVisible(region not in REGIONS)
        self.update_groups()

    def update_groups(self, *_):
        region = self.selected_region()
        self.queue_selector.clear()
        self.queue_selector.addItem('Оберіть чергу' if region else 'Графіки для цієї території недоступні', '')
        for queue in groups_for(region, self.operator_selector.currentData()):
            self.queue_selector.addItem(queue, queue)
        self.queue_selector.setEnabled(bool(region))
