import os
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QScrollArea, QLabel
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.ui.panels.settings_panel import SettingsPanel


class SettingsTabsTests(unittest.TestCase):
    def test_style_previews_select_save_and_reload_without_showing_overlays(self):
        from blackout_tracker.core.settings import WIDGET_STYLES
        from blackout_tracker.ui.widgets.countdown_widget import CountdownWidget
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(1)
        saved = []
        panel.saved.connect(saved.append)
        try:
            self.assertTrue(panel.widget_style_buttons.button(0).isChecked())
            for index, style in enumerate(WIDGET_STYLES):
                button = panel.widget_style_buttons.button(index)
                self.assertFalse(button.snapshot.isNull())
                button.click()
                self.assertEqual(panel.values()['overlay_style'], style)
                panel.load(normalize_settings(panel.values()))
                self.assertTrue(button.isChecked())
                self.assertEqual(sum(b.isChecked() for b in panel.widget_style_buttons.buttons()), 1)
            self.assertEqual(saved[-1]['overlay_style'], list(WIDGET_STYLES)[-1])
            self.assertFalse(any(w.isVisible() for w in self.app.topLevelWidgets()
                                 if isinstance(w, CountdownWidget) and w.preview))
        finally:
            panel.deleteLater()

    def test_widget_indicator_migrates_both_sets_of_styles(self):
        from blackout_tracker.core.settings import AIR_VARIANTS, WIDGET_STYLES
        self.assertEqual(set(AIR_VARIANTS), set(WIDGET_STYLES))
        self.assertTrue(normalize_settings({})['overlay_air_indicator'])
        self.assertFalse(normalize_settings({'group': '6.1'})['overlay_air_indicator'])
        for base, variant in AIR_VARIANTS.items():
            for style, enabled in [(base, False), (variant, True)]:
                settings = normalize_settings({'overlay_style': style})
                self.assertEqual(settings['overlay_style'], base)
                self.assertEqual(settings['overlay_air_indicator'], enabled)
                self.assertEqual(normalize_settings(settings)['overlay_air_indicator'], enabled)

    def test_indicator_toggles_every_preview_without_changing_selection(self):
        panel = SettingsPanel(normalize_settings({'overlay_style': 'air_satellite'}))
        self.addCleanup(panel.deleteLater)
        panel.ensure_page(1)
        buttons = panel.widget_style_buttons.buttons()
        self.assertEqual(len(buttons), 6)
        original = [button.snapshot.cacheKey() for button in buttons]
        saved = []
        panel.saved.connect(saved.append)
        panel.widget_air_indicator.click()
        self.assertFalse(saved[-1]['overlay_air_indicator'])
        self.assertEqual(saved[-1]['overlay_style'], 'stripe')
        self.assertTrue(all(button.snapshot.cacheKey() != key for button, key in zip(buttons, original)))
        panel.widget_air_indicator.click()
        self.assertTrue(saved[-1]['overlay_air_indicator'])
        self.assertEqual([button.snapshot.cacheKey() for button in buttons], original)
        self.assertEqual(len(saved), 2)

    def test_inline_widget_choices_preserve_custom_position_and_preferences(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(1)
        requested = []
        panel.position_requested.connect(lambda: requested.append(True))
        try:
            panel.widget_display_buttons.button(1).click()
            self.assertEqual(panel.values()['overlay_display'], 'taskbar')
            self.assertTrue(panel.widget_options.isHidden())
            panel.widget_display_buttons.button(2).click()
            self.assertEqual(panel.values()['overlay_display'], 'both')
            panel.position_buttons.button(0).click()
            self.assertEqual(panel.values()['overlay_position'], 'top-left')
            self.assertEqual(len(requested), 1)
            panel.load_overlay_position({'overlay_position': 'top-left', 'overlay_coordinates': [100, 200]})
            self.assertFalse(any(button.isChecked() for button in panel.position_buttons.buttons()))
            self.assertFalse(panel.custom_position_note.isHidden())
            panel.position_buttons.button(0).click()
            self.assertEqual(len(requested), 2)
            self.assertTrue(panel.custom_position_note.isHidden())
            preferences = normalize_settings(panel.values())
            panel.load(preferences)
            self.assertTrue(panel.position_buttons.button(0).isChecked())
            self.assertTrue(panel.widget_display_buttons.button(2).isChecked())
        finally:
            panel.deleteLater()

    def test_switch_supports_keyboard_mouse_and_disabled_state(self):
        from PySide6.QtTest import QTest
        from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
        switch = ToggleSwitch('Поверх усіх вікон')
        switch.show()
        self.app.processEvents()
        try:
            changes = []
            switch.toggled.connect(changes.append)
            QTest.keyClick(switch, Qt.Key.Key_Space)
            self.assertTrue(switch.isChecked())
            QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=switch.rect().center())
            self.assertFalse(switch.isChecked())
            switch.setEnabled(False)
            QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=switch.rect().center())
            self.assertEqual(changes, [True, False])
            self.assertEqual(switch.accessibleName(), 'Поверх усіх вікон')
        finally:
            switch.close()
            switch.deleteLater()

    def test_toast_preferences_survive_reload(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(2)
        saved = []
        panel.saved.connect(saved.append)
        try:
            enabled, seconds = panel.toast_controls['schedule']
            seconds.setValue(15)
            enabled.setChecked(False)
            panel.toast_topmost.setChecked(False)
            panel.toast_position.setCurrentIndex(panel.toast_position.findData('top-left'))
            prefs = normalize_settings(panel.values())
            panel.load(prefs)
            self.assertEqual(saved[-1]['toasts']['schedule'], {'enabled': False, 'seconds': 15})
            self.assertFalse(panel.toast_topmost.isChecked())
            self.assertFalse(prefs['toast_topmost'])
            self.assertEqual(panel.toast_position.currentData(), 'top-left')
            self.assertEqual(prefs['toast_position'], 'top-left')
            self.assertEqual([panel.tabs.tabText(i) for i in range(panel.tabs.count())],
                             ['Моя локація', 'Віджет', 'Сповіщення', 'Звук', 'Оновлення', 'Про нас'])
            self.assertFalse(enabled.isChecked())
            self.assertFalse(seconds.isEnabled())
            self.assertTrue(panel.toast_controls['emergency'][0].isChecked())
        finally:
            panel.deleteLater()

    def test_toast_switches_disable_content_without_losing_values(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(2)
        try:
            enabled, seconds = panel.toast_controls['schedule']
            seconds.setValue(15)
            enabled.setChecked(False)
            self.assertTrue(enabled.isEnabled())
            self.assertFalse(panel.toast_rows['schedule'].isEnabled())
            self.assertFalse(panel.toast_previews['schedule'].isEnabled())
            self.assertTrue(panel.toast_row_effects['schedule'].isEnabled())
            panel.toasts_enabled.setChecked(False)
            self.assertTrue(panel.toasts_enabled.isEnabled())
            self.assertFalse(panel.toast_position.isEnabled())
            self.assertFalse(panel.toast_topmost.isEnabled())
            for checkbox, duration in panel.toast_controls.values():
                self.assertFalse(checkbox.isEnabled())
                self.assertFalse(duration.isEnabled())
            self.assertTrue(panel.toast_content_effect.isEnabled())
            panel.load(normalize_settings(panel.values()))
            panel.toasts_enabled.setChecked(True)
            self.assertFalse(enabled.isChecked())
            self.assertFalse(seconds.isEnabled())
            self.assertEqual(seconds.value(), 15)
            self.assertTrue(panel.toast_previews['emergency'].isEnabled())
            enabled.setChecked(True)
            self.assertTrue(seconds.isEnabled())
            self.assertTrue(panel.toast_previews['schedule'].isEnabled())
        finally:
            panel.deleteLater()

    def test_tab_transition_handles_interrupt_resize_and_hide(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.resize(1000, 500)
        panel.show()
        self.app.processEvents()
        saved = []
        panel.saved.connect(saved.append)
        try:
            geometry = panel.geometry()
            panel.tabs.setCurrentIndex(1)
            transition = panel.tab_transition
            self.assertTrue(transition.isVisible())
            self.assertEqual(transition.animation.duration(), 260)
            transition.animation.setCurrentTime(130)
            self.assertGreater(transition.progress, 0)
            self.assertLess(transition.progress, 1)
            panel.tabs.setCurrentIndex(2)
            self.assertTrue(transition.isVisible())
            self.assertEqual(panel.geometry(), geometry)
            transition.animation.setCurrentTime(260)
            self.assertFalse(transition.isVisible())
            self.assertTrue(panel.section_cards[2].isVisible())
            panel.tabs.setCurrentIndex(0)
            self.assertEqual(transition.direction, -1)
            panel.resize(1000, 450)
            self.assertFalse(transition.isVisible())
            panel.tabs.setCurrentIndex(5)
            panel.hide()
            self.assertFalse(transition.isVisible())
            self.assertEqual(saved, [])
        finally:
            panel.close()
            panel.deleteLater()

    def test_widget_options_animate_and_preserve_values(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(4)
        panel.tabs.setCurrentIndex(1)
        panel.resize(700, 450)
        panel.show()
        self.app.processEvents()
        try:
            options = panel.widget_options
            example = panel.taskbar_example
            natural = options.content.height()
            original = panel.values()
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('taskbar'))
            options.animation.setCurrentTime(130)
            self.app.processEvents()
            self.assertTrue(options.isVisible())
            self.assertTrue(example.isHidden())
            self.assertGreater(options.height(), 0)
            self.assertLess(options.height(), natural)
            self.assertEqual(options.content.height(), natural)
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('both'))
            options.animation.setCurrentTime(260)
            example.animation.setCurrentTime(260)
            self.assertTrue(example.isVisible())
            self.assertTrue(options.isVisible())
            self.assertEqual(options.reveal, 1)
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('taskbar'))
            options.animation.setCurrentTime(260)
            self.assertTrue(options.isHidden())
            self.assertEqual(options.height(), 0)
            panel.load(normalize_settings(panel.values()))
            self.assertTrue(options.isHidden())
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('widget'))
            example.animation.setCurrentTime(130)
            self.assertTrue(options.isHidden())
            example.animation.setCurrentTime(260)
            self.assertTrue(example.isHidden())
            options.animation.setCurrentTime(260)
            self.assertTrue(options.isVisible())
            for key in ('overlay_position', 'overlay_topmost', 'overlay_style', 'overlay_scale'):
                self.assertEqual(panel.values()[key], original[key])
            self.assertNotIn(4, panel.section_headers)
        finally:
            panel.close()
            panel.deleteLater()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_wheel_over_inputs_scrolls_page_without_changing_preferences(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(1)
        panel.ensure_page(2)
        panel.ensure_page(3)
        panel.resize(700, 220)
        panel.show()
        saved = []
        panel.saved.connect(saved.append)
        try:
            for index, controls in ((0, [panel.region_selector, panel.queue_selector]),
                                    (1, [panel.position, panel.widget_display, panel.widget_style,
                                         panel.widget_scale, panel.tabs])):
                panel.tabs.setCurrentIndex(index)
                scroll = panel.section_scrolls[index]
                filler = QLabel('Додаткові налаштування')
                filler.setMinimumHeight(500)
                scroll.widget().layout().addWidget(filler)
                self.app.processEvents()
                for control in controls:
                    for focused in (False, True):
                        control.setFocus() if focused else control.clearFocus()
                        scroll.verticalScrollBar().setValue(0)
                        before = panel.values()
                        local = QPointF(control.rect().center())
                        event = QWheelEvent(local, control.mapToGlobal(local), QPoint(), QPoint(0, -120),
                                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                            Qt.ScrollPhase.NoScrollPhase, False)
                        QApplication.sendEvent(control, event)
                        self.assertEqual(panel.values(), before)
                        self.assertEqual(panel.tabs.currentIndex(), index)
                        self.assertGreater(scroll.verticalScrollBar().value(), 0)
                self.assertEqual(saved, [])
        finally:
            panel.close()
            panel.deleteLater()

    def test_bug_report_is_fourth_about_tab_and_keeps_draft(self):
        panel = SettingsPanel(normalize_settings({}))
        self.addCleanup(panel.deleteLater)
        panel.report_collector = lambda: {'version': 'test'}
        panel.tabs.setCurrentIndex(5)
        tabs = panel.about_tabs
        self.assertEqual([tabs.tabText(i) for i in range(tabs.count())],
                         ['Про нас', 'На каву розробнику', 'Поділитися посиланням', 'Знайшли баг?'])
        report = panel.bug_report
        self.assertTrue(report.isHidden())
        tabs.setCurrentIndex(3)
        self.assertFalse(report.isHidden())
        report.description.setPlainText('Чернетка')
        report.collect_button.click()
        tabs.setCurrentIndex(2)
        self.assertTrue(report.isHidden())
        tabs.setCurrentIndex(3)
        self.assertEqual(report.description.toPlainText(), 'Чернетка')
        self.assertEqual(report.diagnostics, {'version': 'test'})
        self.assertTrue(report.isAncestorOf(report.help_button))

    def test_about_scrolls_only_text_at_different_panel_heights(self):
        panel = SettingsPanel(normalize_settings({}))
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        outer.setWidget(panel)
        outer.show()
        try:
            for width, height in ((700, 260), (700, 450), (380, 300)):
                outer.resize(width, height)
                panel.tabs.setCurrentIndex(1)
                self.app.processEvents()
                outer.verticalScrollBar().setValue(outer.verticalScrollBar().maximum())
                panel.tabs.setCurrentIndex(5)
                panel.about_tabs.setCurrentIndex(0)
                self.app.processEvents()
                self.app.processEvents()
                self.assertEqual(outer.verticalScrollBar().maximum(), 0)
                headings = [panel.tabs, panel.section_cards[5].findChild(QLabel)]
                positions = [widget.mapToGlobal(QPoint()) for widget in headings]
                bar = panel.about_scroll.verticalScrollBar()
                self.assertGreater(bar.maximum(), 0)
                bar.setValue(bar.maximum())
                self.app.processEvents()
                self.assertEqual([widget.mapToGlobal(QPoint()) for widget in headings], positions)
                self.assertEqual(outer.size().width(), width)
                self.assertEqual(outer.size().height(), height)
        finally:
            outer.close()
            outer.deleteLater()

    def test_all_tabs_scroll_only_overflow_and_keep_headings_fixed(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(0)
        panel.ensure_page(1)
        panel.ensure_page(2)
        panel.ensure_page(3)
        panel.ensure_page(4)
        panel.ensure_page(5)
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        outer.setWidget(panel)
        outer.show()
        overflow_tabs = set()
        try:
            for index, scroll in panel.section_scrolls.items():
                panel.tabs.setCurrentIndex(index)
                outer.resize(700, 200)
                self.app.processEvents()
                self.app.processEvents()
                headings = [panel.tabs]
                if index in panel.section_headers:
                    headings.append(panel.section_headers[index].itemAt(0).widget())
                positions = [widget.mapToGlobal(QPoint()) for widget in headings]
                bar = scroll.verticalScrollBar()
                if bar.maximum() > 0:
                    overflow_tabs.add(index)
                    self.assertTrue(bar.isVisible())
                self.assertEqual(outer.verticalScrollBar().maximum(), 0)
                bar.setValue(bar.maximum())
                self.app.processEvents()
                self.assertEqual([widget.mapToGlobal(QPoint()) for widget in headings], positions)
                outer.resize(700, 3000 if index == 3 else 1000)
                self.app.processEvents()
                self.app.processEvents()
                self.assertEqual(bar.maximum(), 0)
                self.assertFalse(bar.isVisible())
                self.assertEqual(outer.verticalScrollBar().maximum(), 0)
            self.assertTrue({1, 3, 5}.issubset(overflow_tabs))
        finally:
            outer.close()
            outer.deleteLater()

    def test_audio_language_persists_and_previews_do_not_change_it(self):
        panel = SettingsPanel(normalize_settings({'audio_language': 'de'}))
        panel.ensure_page(3)
        saved = []
        panel.saved.connect(saved.append)
        try:
            self.assertEqual(panel.selected_audio_language(), 'de')
            panel.audio_language_buttons['en'].click()
            self.assertEqual(saved[-1]['audio_language'], 'en')
            preferences = normalize_settings(panel.values())
            panel.load(preferences)
            self.assertEqual(panel.selected_audio_language(), 'en')
            with patch('blackout_tracker.ui.settings_pages.audio_page.play_warning') as play:
                panel.audio_previews[10].click()
                play.assert_called_with(10, 'en', intro_id=panel.audio_intro.currentData())
                panel.audio_previews[5].click()
                play.assert_called_with(5, 'en', intro_id=panel.audio_intro.currentData())
                self.assertEqual(panel.values()['audio_language'], 'en')
            with patch('blackout_tracker.ui.panels.settings_panel.play_message') as play:
                for ident, button in panel.message_previews.items():
                    button.click()
                    play.assert_called_with(ident, 'en', intro_id=panel.audio_intro.currentData())
            self.assertEqual(len(panel.audio_previews) + len(panel.message_previews), 16)
            self.assertEqual(sum(b.isChecked() for b in panel.audio_language_buttons.values()), 1)
            self.assertEqual(len(saved), 1)
        finally:
            panel.deleteLater()

    def test_new_sound_options_persist_and_use_registry_text(self):
        from blackout_tracker.core.settings import SOUND_MESSAGES
        from blackout_tracker.audio.player import load_registry
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(3)
        try:
            for checkbox in panel.sound_controls.values():
                checkbox.setChecked(True)
            preferences = normalize_settings(panel.values())
            panel.load(preferences)
            for key, ident in SOUND_MESSAGES.items():
                if key not in panel.sound_controls:
                    continue
                self.assertTrue(preferences[key])
                self.assertTrue(panel.sound_controls[key].isChecked())
                self.assertEqual(panel.sound_controls[key].accessibleName(),
                                 load_registry()['messages'][ident]['translations']['ua']['text'])
            panel.audio_language_buttons['none'].click()
            self.assertTrue(all(not c.isEnabled() for c in panel.sound_controls.values()))
        finally:
            panel.deleteLater()

    def test_previews_use_current_intro_without_waiting_for_saved_preferences(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(3)
        try:
            for intro in ('harp', 'none', 'message', 'attention'):
                panel.audio_intro.setCurrentIndex(panel.audio_intro.findData(intro))
                with patch('blackout_tracker.ui.panels.settings_panel.play_scenario') as play:
                    panel.preview_scenario('red_started')
                    play.assert_called_once_with('red_started', 'ua', (), intro_id=intro)
                with patch('blackout_tracker.ui.panels.settings_panel.play_message') as play:
                    panel.preview_message('app.updated')
                    play.assert_called_once_with('app.updated', 'ua', intro_id=intro)
                with patch('blackout_tracker.ui.settings_pages.audio_page.play_warning') as play:
                    panel.audio_previews[5].click()
                    play.assert_called_once_with(5, 'ua', intro_id=intro)
        finally:
            panel.deleteLater()

    def test_intro_selection_preview_and_no_intro_persist(self):
        panel = SettingsPanel(normalize_settings({'audio_intro': 'harp'}))
        panel.ensure_page(3)
        try:
            self.assertEqual(panel.audio_intro.count(), 14)
            self.assertEqual(panel.audio_intro.currentData(), 'harp')
            with patch('blackout_tracker.ui.panels.settings_panel.play_intro') as play:
                panel.intro_preview.click()
                play.assert_called_once_with('harp', 'ua')
            panel.audio_intro.setCurrentIndex(panel.audio_intro.findData('none'))
            self.assertFalse(panel.intro_preview.isEnabled())
            panel.load(normalize_settings(panel.values()))
            self.assertEqual(panel.audio_intro.currentData(), 'none')
            panel.audio_intro.setCurrentIndex(panel.audio_intro.findData('attention'))
            self.assertTrue(panel.intro_preview.isEnabled())
            panel.audio_language_buttons['none'].click()
            self.assertFalse(panel.audio_intro.isEnabled())
            self.assertFalse(panel.intro_preview.isEnabled())
        finally:
            panel.deleteLater()

    def test_audio_language_defaults_and_invalid_values(self):
        self.assertEqual(normalize_settings({'audio_language': 'none'})['audio_language'], 'none')
        for value in ({}, {'audio_language': 'xx'}, {'audio_language': None}):
            self.assertEqual(normalize_settings(value)['audio_language'], 'ua')
        for lang in ('ua', 'en', 'de'):
            self.assertEqual(normalize_settings({'audio_language': lang})['audio_language'], lang)

    def test_silent_mode_disables_audio_controls_and_restores_language_mode(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(0)
        panel.ensure_page(3)
        panel.ensure_page(4)
        saved = []
        panel.saved.connect(saved.append)
        try:
            panel.audio_language_buttons['none'].click()
            self.assertEqual(saved[-1]['audio_language'], 'none')
            self.assertFalse(panel.notify_5.isEnabled())
            self.assertFalse(panel.audio_content.isEnabled())
            self.assertTrue(panel.audio_content_effect.isEnabled())
            self.assertTrue(all(not label.isEnabled() for label in panel.audio_content.findChildren(QLabel)))
            self.assertTrue(all(button.isEnabled() for button in panel.audio_language_buttons.values()))
            self.assertTrue(all(not button.isEnabled() for button in panel.message_previews.values()))
            panel.load(normalize_settings(panel.values()))
            self.assertEqual(panel.selected_audio_language(), 'none')
            panel.audio_language_buttons['ua'].click()
            self.assertTrue(panel.notify_5.isEnabled())
            self.assertTrue(panel.audio_content.isEnabled())
            self.assertFalse(panel.audio_content_effect.isEnabled())
            self.assertTrue(all(button.isEnabled() for button in panel.audio_previews.values()))
            self.assertTrue(panel.section_scrolls[4].isAncestorOf(panel.auto_schedule_updates))
            self.assertTrue(panel.section_scrolls[4].isAncestorOf(panel.autostart))
            self.assertEqual(panel.updates_grid.rowCount(), 4)
            self.assertEqual(panel.updates_grid.columnCount(), 1)
            self.assertFalse(panel.section_scrolls[0].isAncestorOf(panel.auto_schedule_updates))
        finally:
            panel.deleteLater()

    def test_tabs_show_one_section_and_preserve_unswitched_values(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.resize(700, 400)
        panel.show()
        self.app.processEvents()
        saved = []
        panel.saved.connect(saved.append)
        try:
            panel.auto_schedule_updates.setChecked(False)
            expected = panel.values()
            saves = len(saved)
            for index in (1, 2, 3, 4, 5, 0):
                panel.tabs.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual([key for key, card in panel.section_cards.items() if card.isVisible()], [index])
                self.assertEqual(panel.values(), expected)
                self.assertEqual(len(saved), saves)
            panel.region_selector.showPopup()
            self.assertTrue(panel.region_selector.menu.isVisible())
            panel.tabs.setCurrentIndex(1)
            self.assertFalse(panel.region_selector.menu.isVisible())
            panel.topmost.setChecked(not panel.topmost.isChecked())
            self.assertEqual(len(saved), saves + 1)
            self.assertEqual(saved[-1], panel.values())
            # A background refresh must keep the selected page.
            panel.load(panel.values())
            self.assertEqual(panel.tabs.currentIndex(), 1)
        finally:
            panel.close()
            panel.deleteLater()
