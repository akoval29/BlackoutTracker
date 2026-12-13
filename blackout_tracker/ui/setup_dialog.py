"""First-run preferences. Only application startup writes the completed selection."""
from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDialog, QToolButton,
                               QFrame, QStackedWidget, QGraphicsOpacityEffect, QScrollArea, QSizePolicy)

from blackout_tracker.core.resources import ASSETS_DIRECTORY, load_app_icon
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.platform_windows import autostart
from blackout_tracker.power.regions import groups_for, region_for_location, default_operator, operators_for
from blackout_tracker.ui.components.location_selection import LOCATION_LABELS, fill_location_selector, selected_location
from blackout_tracker.ui.components.styled_button import StyledButton
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.theme import GRADIENT_DIVIDER_STYLE, JOURNAL_SCROLLBAR_STYLE


def note(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet('font-size: 13px; color: #bdcfe4;')
    return label


class SetupSelector(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isEnabled():
            with QPainter(self) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(QColor('#86e9cf'), 1.6))
                x, y = self.width() - 18, self.height() // 2
                painter.drawLine(x - 4, y - 2, x, y + 2)
                painter.drawLine(x, y + 2, x + 4, y - 2)


def selector(title):
    field = SetupSelector()
    field.setAccessibleName(title)
    field.setCursor(Qt.CursorShape.PointingHandCursor)
    field.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    field.setStyleSheet('QComboBox {padding: 7px 30px 7px 12px;} QComboBox:disabled {color: #8296ac;}')
    field.currentTextChanged.connect(field.setToolTip)
    return field


class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Перше налаштування BlackoutTracker')
        self.setWindowIcon(load_app_icon())
        self.resize(630, min(682, self.screen().availableGeometry().height() - 60))
        self.setMinimumWidth(510)
        self.defaults = normalize_settings({})
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(26, 26))
        header.addWidget(logo)
        title = QLabel('BlackoutTracker')
        title.setStyleSheet('font-size: 19px; font-weight: 600;')
        header.addWidget(title, 1)
        self.progress = note('')
        header.addWidget(self.progress)
        root.addLayout(header)
        steps = QHBoxLayout()
        self.steps = []
        for i, text in enumerate(('Локація', 'Сповіщення')):
            label = QLabel(f'{i+1}   {text}')
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            steps.addWidget(label, 1)
            self.steps.append(label)
        root.addLayout(steps)

        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self.fade = QGraphicsOpacityEffect(self.pages)
        self.pages.setGraphicsEffect(self.fade)
        self.animation = QPropertyAnimation(self.fade, b'opacity', self)
        self.animation.setDuration(180)
        self.animation.setStartValue(.4)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.back_button = StyledButton('Назад')
        self.next_button = StyledButton('Далі')
        self.next_button.setStyleSheet(
            'QPushButton:enabled { background: #286257; border-color: #75ddbf; font-weight: 600; }'
            'QPushButton:enabled:hover { background: #347668; }')
        for button in (self.back_button, self.next_button):
            button.setMinimumWidth(105)
            button.setAutoDefault(False)
        self.next_button.setDefault(True)
        self.back_button.clicked.connect(self.back)
        self.next_button.clicked.connect(self.accept)
        navigation = QHBoxLayout()
        navigation.addWidget(self.back_button)
        navigation.addStretch()
        navigation.addWidget(self.next_button)
        root.addLayout(navigation)
        self.location_page()
        self.notifications_page()
        self.show_step(0)

    def page(self, title, description):
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.verticalScrollBar().setStyleSheet(JOURNAL_SCROLLBAR_STYLE)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        card = QFrame()
        card.setObjectName('card')
        scroll.setWidget(card)
        self.pages.addWidget(scroll)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(9)
        heading = QLabel(title)
        heading.setStyleSheet('font-size: 18px; font-weight: 600; color: #96efd5;')
        layout.addWidget(heading)
        layout.addWidget(note(description))
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(line)
        return layout

    def location_page(self):
        layout = self.page('Де ви живете?', 'Оберіть область або місто для тривог і графіків. Район і громаду можна не уточнювати.')
        self.location_selectors = []
        self.operator_selector = selector('Оператор електромереж')
        self.queue_selector = selector('Черга відключень')
        for depth, title in enumerate(LOCATION_LABELS):
            field = selector(title)
            fill_location_selector(field, depth)
            field.currentIndexChanged.connect(lambda _, level=depth: self.location_changed(level))
            self.location_selectors.append(field)
        self.region_selector = self.location_selectors[0]
        self.region_selector.setItemText(0, 'Оберіть область або місто')
        self.region_selector.setToolTip(self.region_selector.currentText())
        for field in [*self.location_selectors, self.operator_selector, self.queue_selector]:
            row = QHBoxLayout()
            label = QLabel(field.accessibleName())
            label.setFixedWidth(164)
            label.setBuddy(field)
            row.addWidget(label)
            row.addWidget(field, 1)
            layout.addLayout(row)
        self.coverage_note = note('Для цієї території графіків поки немає. Можна продовжити без черги й отримувати сповіщення про тривоги.')
        layout.addWidget(self.coverage_note)
        self.queue_note = note('Оберіть чергу для своєї адреси. Її можна знайти на сайті оператора електромереж.')
        layout.addWidget(self.queue_note)
        layout.addStretch()
        layout.addWidget(note('Ваш вибір зберігається на цьому комп’ютері.'))
        self.operator_selector.currentIndexChanged.connect(self.update_groups)
        self.queue_selector.currentIndexChanged.connect(self.validate_location)
        self.update_operators()

    def selected_location(self):
        return selected_location(self.location_selectors)

    def selected_region(self):
        return region_for_location(self.selected_location())

    def location_changed(self, depth):
        for level in range(depth + 1, len(self.location_selectors)):
            fill_location_selector(self.location_selectors[level], level, self.location_selectors[level-1].currentData())
        if depth == 0:
            self.update_operators()

    def update_operators(self):
        region = self.selected_region()
        field = self.operator_selector
        field.blockSignals(True)
        field.clear()
        for operator in operators_for(region):
            field.addItem(operator['name'], operator['key'])
        field.setCurrentIndex(field.findData(default_operator(region)))
        if not field.count():
            field.setPlaceholderText('—')
        field.blockSignals(False)
        field.setToolTip(field.currentText())
        field.setEnabled(bool(field.count()))
        self.coverage_note.setVisible(bool(self.selected_location()) and not region)
        self.queue_note.setVisible(bool(region))
        self.update_groups()

    def update_groups(self):
        region = self.selected_region()
        self.queue_selector.clear()
        self.queue_selector.addItem('Оберіть чергу' if region else '—', '')
        for queue in groups_for(region, self.operator_selector.currentData()):
            self.queue_selector.addItem(queue, queue)
        self.queue_selector.setEnabled(bool(region))
        self.validate_location()

    def validate_location(self):
        ready = bool(self.selected_location() and (not self.selected_region() or self.queue_selector.currentData()))
        self.next_button.setEnabled(ready)
        return ready

    def notifications_page(self):
        layout = self.page('Що увімкнути?', 'Цей вибір можна змінити в налаштуваннях.')
        layout.addStretch(1)

        def option(title, description, checked, illustration=None):
            box = ToggleSwitch(title)
            box.setChecked(checked)
            box.setAccessibleDescription(description)
            caption = QToolButton()
            caption.setText(title)
            caption.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            caption.setCursor(Qt.CursorShape.PointingHandCursor)
            caption.setStyleSheet('QToolButton {background: transparent; border: none; padding: 0;'
                                  'font-size: 16px; font-weight: 600;} QToolButton:hover {color: #96efd5;}')
            caption.clicked.connect(box.click)
            row = QHBoxLayout()
            row.setSpacing(5)
            row.addWidget(box)
            row.addWidget(caption)
            row.addStretch()
            details = QVBoxLayout()
            details.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            details.setSpacing(5)
            details.addLayout(row)
            hint = note(description)
            hint.setContentsMargins(box.width() + 10, 0, 0, 0)
            details.addWidget(hint)
            if not illustration:
                layout.addLayout(details)
                return box
            picture = QLabel()
            picture.setFixedSize(108, 76)
            icon = QIcon(str(ASSETS_DIRECTORY / illustration))
            picture.setPixmap(icon.pixmap(picture.size(), self.devicePixelRatioF()))
            content = QHBoxLayout()
            content.setSpacing(14)
            content.addLayout(details, 1)
            content.addWidget(picture)
            layout.addLayout(content)
            layout.addStretch(2)
            return box

        self.toasts = option('Текстові сповіщення', 'На екрані з’являтимуться повідомлення про відключення й повітряні тривоги.',
                             self.defaults['toasts_enabled'], 'setup-text.svg')
        self.sound = option('Звукові сповіщення', 'Програма озвучуватиме повідомлення українською.',
                            self.defaults['audio_language'] != 'none', 'setup-sound.svg')
        self.enabled = option('Увімкнути віджет', 'На екрані з’явиться таймер з індикатором повітряної тривоги.',
                              self.defaults['overlay_enabled'], 'setup-widget.svg')

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(GRADIENT_DIVIDER_STYLE)
        layout.addWidget(divider)
        description = 'Після входу у Windows програма запускатиметься в треї.'
        try:
            self.initial_autostart = autostart.is_enabled()
        except OSError:
            self.initial_autostart = None
            description = 'Не вдалося перевірити автозапуск. Спробуйте пізніше в налаштуваннях.'
        available = self.initial_autostart is not None and autostart.winreg is not None
        self.autostart = option('Запускати разом із Windows', description, available)
        self.autostart.setEnabled(available)

    def apply_autostart(self):
        checked = self.autostart.isChecked()
        if self.autostart.isEnabled() and checked != self.initial_autostart:
            autostart.set_enabled(checked)

    def show_step(self, index):
        self.pages.setCurrentIndex(index)
        self.pages.currentWidget().verticalScrollBar().setValue(0)
        self.progress.setText(f'Крок {index + 1} із 2')
        for i, label in enumerate(self.steps):
            color = '#86e9cf' if i <= index else '#98adc5'
            edge = '#75ddbf' if i == index else '#40556d'
            label.setStyleSheet(f'color: {color}; border-bottom: 2px solid {edge}; padding-bottom: 9px; font-weight: 600;')
        self.back_button.setText('Назад' if index else 'Скасувати')
        self.next_button.setText('Готово' if index == 1 else 'Далі')
        self.validate_location()
        self.animation.stop()
        if self.isVisible():
            self.animation.start()
        else:
            self.fade.setOpacity(1.0)

    def back(self):
        if self.pages.currentIndex():
            self.show_step(self.pages.currentIndex() - 1)
        else:
            self.reject()

    def accept(self):
        if not self.validate_location():
            return
        if self.pages.currentIndex() == 0:
            self.show_step(1)
            return
        super().accept()

    def values(self):
        group_id = self.queue_selector.currentData() or ''
        prefs = dict(region=self.selected_region(), alert_location_uid=self.selected_location(),
                     operator=self.operator_selector.currentData() or '', group=group_id,
                     overlay_air_indicator=self.defaults['overlay_air_indicator'],
                     toasts_enabled=self.toasts.isChecked(), overlay_enabled=self.enabled.isChecked(),
                     audio_language=self.defaults['audio_language'] if self.sound.isChecked() else 'none')
        return normalize_settings(prefs, group_id)
