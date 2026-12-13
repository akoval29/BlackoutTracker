"""Settings navigation, preference binding and preview actions."""
from blackout_tracker.ui.theme import GRADIENT_DIVIDER_STYLE
import sys
from PySide6.QtCore import Signal, Qt, QEvent, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QSpinBox, QSizePolicy, QTabBar, QSlider, QComboBox, QApplication
import blackout_tracker.platform_windows.autostart as autostart
from blackout_tracker.ui.components.side_selector import SideSelector
from blackout_tracker.power.regions import REGIONS, groups_for, region_for_location, default_operator, operators_for
from blackout_tracker.audio.player import play_message, play_intro, get_player
from blackout_tracker.alerts.audio import play_scenario
from blackout_tracker.core.settings import normalize_toasts
from blackout_tracker.alerts.locations import location_path
from blackout_tracker.ui.components.location_selection import fill_location_selector, selected_location
from blackout_tracker.ui.components.tab_transition import TabTransition
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES
from blackout_tracker.power.schedule import parse_timestamp, KYIV_TIMEZONE
from blackout_tracker.ui.settings_pages.location_page import build_location_page
from blackout_tracker.ui.settings_pages.widget_page import build_widget_page
from blackout_tracker.ui.settings_pages.audio_page import build_audio_page
from blackout_tracker.ui.settings_pages.updates_page import build_updates_page, create_update_controls
from blackout_tracker.ui.settings_pages.about_page import build_about_page
from blackout_tracker.ui.settings_pages.toast_page import build_toast_page

from blackout_tracker.ui.components.toggle_switch import ToggleSwitch


class SettingsPanel(QWidget):
    saved = Signal(dict)
    position_requested = Signal()
    opacity_preview_requested = Signal(int)
    volume_preview_requested = Signal(int)
    toast_preview_requested = Signal(str)

    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.slider_save = QTimer(self, singleShot=True, interval=250)
        self.slider_save.timeout.connect(self.changed)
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
        self.tabs.setCursor(Qt.CursorShape.PointingHandCursor)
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
        for name in ('Моя локація', 'Віджет', 'Сповіщення', 'Звук', 'Оновлення', 'Про нас'):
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

        self._preferences = dict(preferences)
        self._alert_view = None
        self.report_collector = None
        self.preview_player = None
        self.widget_toggle = ToggleSwitch('Увімкнути або вимкнути віджет')
        create_update_controls(self)
        # Keep pending controls owned and invisible until their layouts adopt them.
        self._pending = QWidget(self)
        self._pending.hide()
        for control in (self.widget_toggle, self.auto_schedule_updates, self.auto_alert_updates,
                        self.auto_updates, self.update_button, self.refresh_button, self.alert_update_button,
                        self.schedule_last_update, self.alert_last_update, self.update_status,
                        self.update_notes, self.autostart_error):
            control.setParent(self._pending)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color: #f6ad55;')
        self.error.hide()
        layout.addWidget(self.error)
        self.tab_transition = TabTransition(self)
        self.current_tab = self.tabs.currentIndex()
        self.tabs.currentChanged.connect(self.select_tab)
        self.tabs.installEventFilter(self)
        self.load(preferences)
        for control in (self.auto_schedule_updates, self.auto_alert_updates, self.auto_updates):
            control.toggled.connect(self.changed)

    def ensure_page(self, index):
        if index in self.section_cards:
            return
        builders = (build_location_page, build_widget_page, build_toast_page, build_audio_page,
                    build_updates_page, build_about_page)
        self.loading = True
        try:
            builders[index](self)
            self._load_page(index, self._preferences)
        finally:
            self.loading = False
        if index == 0:
            self.operator_selector.currentIndexChanged.connect(self.operator_changed)
            self.queue_selector.currentTextChanged.connect(self.changed)
            if self._alert_view:
                self._show_alert(*self._alert_view)
        elif index == 1:
            for signal in (self.position.currentIndexChanged, self.widget_display.currentIndexChanged,
                           self.widget_style.currentIndexChanged, self.widget_air_indicator.toggled, self.topmost.toggled):
                signal.connect(self.changed)
            for slider in (self.widget_scale, self.widget_opacity):
                slider.valueChanged.connect(self.slider_changed)
        elif index == 3:
            buttons = [self.intro_preview, *self.audio_previews.values(), *self.message_previews.values(),
                       *self.scenario_previews.values(), *self.threat_previews.values()]
            self.preview_buttons = {str(id(button)): button for button in buttons}
            for button in buttons:
                button.setCheckable(True)
            self.audio_volume.valueChanged.connect(self.volume_changed)
            self.notify_5.toggled.connect(self.changed)
            self.notify_10.toggled.connect(self.changed)
            self.audio_intro.currentIndexChanged.connect(self.sync_audio_controls)
            self.audio_intro.currentIndexChanged.connect(self.changed)
            self.audio_language_group.buttonToggled.connect(self.audio_mode_changed)
        # Wheel input scrolls the page, including when a control has focus.
        for control in self.findChildren(QWidget):
            if not isinstance(control, (QComboBox, QSpinBox, QSlider)):
                continue
            control.installEventFilter(self)
            if isinstance(control, QSpinBox):
                control.lineEdit().installEventFilter(self)

    def setVisible(self, visible):
        if visible and self.isWindow():
            self.ensure_page(self.tabs.currentIndex())
        super().setVisible(visible)

    def showEvent(self, event):
        self.ensure_page(self.tabs.currentIndex())
        super().showEvent(event)

    def present_alert(self, status, location, text, color):
        view = (status, location, text, color)
        if view != self._alert_view:
            self._alert_view = view
            if 0 in self.section_cards:
                self._show_alert(*view)

    def _show_alert(self, status, location, text, color):
        self.location_note.setTextFormat(Qt.TextFormat.PlainText)
        self.location_note.setText(text)
        self.location_note.setStyleSheet(f'color: {color}; font-size: 12px;')
        self.air_alert_card.present(status, location, text)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel:
            self.ensure_page(self.tabs.currentIndex())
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

    def finish_widget_collapse(self):
        if self.sender().endValue() == 0:
            self.sync_widget_options()

    def sync_widget_options(self, *_):
        mode = self.widget_display.currentData()
        if mode == 'taskbar':
            for selector in self.widget_options.findChildren(SideSelector):
                selector.menu.dismiss(animated=False)
        animate = not self.loading and self.section_cards[1].isVisible()
        panels = ((self.widget_options, mode != 'taskbar'),
                  (self.taskbar_example, mode != 'widget'))
        # On rapid clicks, always resolve the next panel from the latest selection.
        for panel, wanted in panels:
            if not wanted:
                panel.set_expanded(False, animate=animate)
        if any(not wanted and panel.reveal > 0 for panel, wanted in panels):
            return
        for panel, wanted in panels:
            if wanted:
                panel.set_expanded(True, animate=animate)

    def sync_audio_controls(self, *_):
        enabled = self.selected_audio_language() != 'none'
        if enabled:
            self.last_audio_language = self.selected_audio_language()
        blocked = self.audio_enabled.blockSignals(True)
        self.audio_enabled.setChecked(enabled)
        self.audio_enabled.blockSignals(blocked)
        self.audio_content.setEnabled(enabled)
        self.audio_content_effect.setEnabled(not enabled)
        self.intro_preview.setEnabled(enabled and self.audio_intro.currentData() != 'none')
        from blackout_tracker.audio.catalog import load_registry
        for ident, button in self.message_previews.items():
            available = self.selected_audio_language() in load_registry()['messages'][ident]['translations']
            button.setEnabled(enabled and available)
            button.setToolTip('' if available else 'Запис доступний лише українською; переклади додамо пізніше.')
        if not enabled and self.preview_player is not None:
            self.preview_player.cancel_tag(self.preview_player.PREVIEW_TAG)

    def audio_mode_changed(self, _button, checked):
        if checked:
            self.sync_audio_controls()
            self.changed()

    def toggle_audio_enabled(self, enabled):
        language = self.last_audio_language if enabled else 'none'
        self.audio_language_buttons[language].setChecked(True)

    def fill_locations(self, depth, parent=None, selected=None):
        fill_location_selector(self.location_selectors[depth], depth, parent, selected)

    def location_changed(self, depth):
        for next_depth in range(depth + 1, 3):
            self.fill_locations(next_depth, self.location_selectors[next_depth - 1].currentData())
        region = region_for_location(self.selected_location())
        if region != self._power_region:
            self.region_changed()
        else:
            self.changed()

    def selected_location(self):
        return selected_location(self.location_selectors)

    def preview_state_changed(self, key, state):
        button = self.preview_buttons.get(key)
        if button is not None:
            button.setChecked(state != 'stopped')
            button.setText('■ Зупинити' if state == 'playing' else 'Очікує…' if state == 'queued' else 'Прослухати')
            button.setAccessibleName(button.text())

    def toggle_preview(self, button, start):
        if self.selected_audio_language() == 'none':
            button.setChecked(False)
            return
        if self.preview_player is None:
            self.preview_player = get_player()
            self.preview_player.preview_changed.connect(self.preview_state_changed)
        try:
            self.preview_player.preview(str(id(button)), start)
        except (OSError, ValueError, KeyError, RuntimeError):
            self.error.setText('Не вдалося відтворити аудіо.')
            self.error.show()

    def preview_scenario(self, scenario_id, threats=()):
        try:
            play_scenario(scenario_id, self.selected_audio_language(), threats, intro_id=self.audio_intro.currentData())
        except (OSError, ValueError, KeyError, RuntimeError):
            self.error.setText('Не вдалося відтворити аудіо.')
            self.error.show()

    def preview_intro(self):
        try:
            play_intro(self.audio_intro.currentData(), self.selected_audio_language())
        except (OSError, ValueError, KeyError, RuntimeError):
            self.error.setText('Не вдалося відтворити вступний звук.')
            self.error.show()

    def preview_message(self, message_id):
        try:
            play_message(message_id, self.selected_audio_language(), intro_id=self.audio_intro.currentData())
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
        self.ensure_page(index)
        if index == 5 and previous != index:
            self.about_tabs.setCurrentIndex(1)
            self.about_scroll.verticalScrollBar().setValue(0)
        old_card = self.section_cards.get(previous)
        animate = old_card is not None and self.isVisible() and previous != index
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
        self.flush_slider_save()
        if hasattr(self, 'tab_transition'):
            self.tab_transition.finish()
        super().hideEvent(event)

    def set_last_update(self, kind, value):
        label = self.schedule_last_update if kind == 'schedule' else self.alert_last_update
        if hasattr(label, '_last_timestamp') and label._last_timestamp == value:
            return
        label._last_timestamp = value
        try:
            date = parse_timestamp(value).astimezone(KYIV_TIMEZONE)
            text = date.strftime('%d.%m.%Y %H:%M:%S')
        except (ValueError, TypeError, AttributeError):
            text = 'ще немає даних'
        label.setText('Оновлено: '
                      f'<span style="font-size: 13px; font-weight: 600; color: #a2f5de;">{text}</span>')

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

    def fill_operators(self, region, selected=None):
        self.operator_selector.blockSignals(True)
        self.operator_selector.clear()
        for operator in operators_for(region):
            self.operator_selector.addItem(operator['name'], operator['key'])
        self.operator_selector.setCurrentIndex(self.operator_selector.findData(selected or default_operator(region)))
        self.operator_selector.setEnabled(bool(operators_for(region)))
        self.power_coverage_note.setVisible(region not in REGIONS)
        self.operator_selector.blockSignals(False)

    def fill_queues(self, region, selected=''):
        self.queue_selector.blockSignals(True)
        self.queue_selector.clear()
        self.queue_selector.addItem('Оберіть чергу', '')
        for queue in groups_for(region, self.operator_selector.currentData()):
            self.queue_selector.addItem(queue, queue)
        self.queue_selector.setCurrentIndex(max(0, self.queue_selector.findData(selected)))
        self.queue_selector.setEnabled(region in REGIONS)
        self.queue_selector.blockSignals(False)

    def region_changed(self, *_):
        region = region_for_location(self.selected_location())
        self._power_region = region
        self.fill_operators(region)
        self.fill_queues(region)
        self.changed()

    def operator_changed(self, *_):
        self.fill_queues(region_for_location(self.selected_location()))
        self.changed()

    def volume_changed(self, value):
        if not self.loading:
            self.volume_preview_requested.emit(value)
            self.slider_changed()

    def slider_changed(self, *_):
        if not self.loading:
            self.slider_save.start()

    def flush_slider_save(self):
        if self.slider_save.isActive():
            self.changed()

    def changed(self, *_):
        if not self.loading:
            self.slider_save.stop()
            self.saved.emit(self.values())

    def load(self, preferences):
        self._preferences = dict(preferences)
        self.loading = True
        try:
            self.widget_toggle.setChecked(preferences.get('overlay_enabled', True))
            self.auto_schedule_updates.setChecked(preferences.get('auto_schedule_updates', True))
            self.auto_updates.setChecked(preferences.get('check_updates', True))
            self.auto_alert_updates.setChecked(preferences.get('auto_alert_updates', True))
            for index in self.section_cards:
                self._load_page(index, preferences)
            self.error.clear()
            self.error.hide()
        finally:
            self.loading = False

    def _load_page(self, index, preferences):
        if index == 0:
            path = location_path(preferences.get('alert_location_uid'))
            for depth in range(3):
                parent = path[depth - 1] if depth and depth <= len(path) else None
                self.fill_locations(depth, parent, path[depth] if depth < len(path) else None)
            self._power_region = region_for_location(self.selected_location())
            self.fill_operators(preferences['region'], preferences.get('operator'))
            self.fill_queues(preferences['region'], preferences['group'])
        elif index == 1:
            self.topmost.setChecked(preferences['overlay_topmost'])
            self.widget_air_indicator.setChecked(preferences.get('overlay_air_indicator', False))
            self.load_overlay_position(preferences)
            self.widget_display.setCurrentIndex(self.widget_display.findData(preferences.get('overlay_display', 'widget')))
            self.widget_style.setCurrentIndex(self.widget_style.findData(preferences.get('overlay_style', 'gradient')))
            self.widget_scale.setValue(preferences.get('overlay_scale', 100))
            self.widget_opacity.setValue(preferences.get('overlay_opacity', 100))
            self.sync_widget_options()
        elif index == 2:
            self.toast_position.setCurrentIndex(self.toast_position.findData(preferences.get('toast_position', 'bottom-right')))
            self.toast_topmost.setChecked(preferences.get('toast_topmost', True))
            self.toasts_enabled.setChecked(preferences.get('toasts_enabled', True))
            for kind, config in normalize_toasts(preferences.get('toasts')).items():
                enabled, seconds = self.toast_controls[kind]
                enabled.setChecked(config['enabled'])
                seconds.setValue(config['seconds'])
            self.sync_toast_controls()
        elif index == 3:
            for key, checkbox in self.sound_controls.items():
                checkbox.setChecked(preferences.get(key, False))
            self.audio_volume.setValue(preferences.get('audio_volume', 100))
            self.audio_intro.setCurrentIndex(max(0, self.audio_intro.findData(preferences.get('audio_intro', 'pop'))))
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
        elif index == 4:
            self.refresh_autostart()

    def load_overlay_position(self, preferences):
        self._preferences.update(overlay_position=preferences['overlay_position'],
                                 overlay_coordinates=preferences.get('overlay_coordinates'))
        if 1 not in self.section_cards:
            return
        self.last_overlay_preset = preferences['overlay_position']
        blocked = self.position.blockSignals(True)
        try:
            self.position.setCurrentIndex(-1 if preferences.get('overlay_coordinates') is not None
                                          else self.position.findData(self.last_overlay_preset))
        finally:
            self.position.blockSignals(blocked)
        for index, button in enumerate(self.position.menu.buttons):
            button.setChecked(index == self.position.currentIndex())
        self.sync_position_buttons()
        self.custom_position_note.setVisible(self.position.currentIndex() < 0)

    def values(self):
        # Unopened pages retain the original values, including unknown future keys.
        result = dict(self._preferences)
        result.update({
            'refresh_minutes': SCHEDULE_REFRESH_MINUTES,
            'auto_schedule_updates': self.auto_schedule_updates.isChecked(),
            'check_updates': self.auto_updates.isChecked(),
            'auto_alert_updates': self.auto_alert_updates.isChecked(),
        })
        if 0 in self.section_cards:
            result.update({
                'alert_location_uid': self.selected_location(),
                'region': region_for_location(self.selected_location()),
                'group': self.queue_selector.currentData() or '',
                'operator': self.operator_selector.currentData() or '',
            })
        if 1 in self.section_cards:
            result.update({
                'overlay_topmost': self.topmost.isChecked(),
                'overlay_air_indicator': self.widget_air_indicator.isChecked(),
                'overlay_position': self.position.currentData() or self.last_overlay_preset,
                'overlay_coordinates': None if self.position.currentIndex() >= 0 else result.get('overlay_coordinates'),
                'overlay_scale': self.widget_scale.value(),
                'overlay_opacity': self.widget_opacity.value(),
                'overlay_style': self.widget_style.currentData(),
                'overlay_display': self.widget_display.currentData(),
            })
        if 2 in self.section_cards:
            result.update({
                'toast_position': self.toast_position.currentData(),
                'toasts_enabled': self.toasts_enabled.isChecked(),
                'toast_topmost': self.toast_topmost.isChecked(),
                'toasts': {kind: {'enabled': enabled.isChecked(), 'seconds': seconds.value()} for kind, (enabled, seconds) in self.toast_controls.items()},
            })
        if 3 in self.section_cards:
            result.update({
                **{key: checkbox.isChecked() for key, checkbox in self.sound_controls.items()},
                **self.legacy_alert_switches,
                'audio_fragments': self.legacy_audio_fragments,
                'audio_scenarios': {key: checkbox.isChecked() for key, checkbox in self.scenario_controls.items()},
                'audio_threats': {key: checkbox.isChecked() for key, checkbox in self.threat_controls.items()},
                'notify_5_minutes': self.notify_5.isChecked(),
                'notify_10_minutes': self.notify_10.isChecked(),
                'audio_volume': self.audio_volume.value(),
                'audio_intro': self.audio_intro.currentData(),
                'audio_language': self.selected_audio_language(),
            })
        return result
