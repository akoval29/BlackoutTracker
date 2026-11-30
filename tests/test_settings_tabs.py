import os
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QScrollArea, QLabel
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from blackout_tracker.settings import normalize_settings
from blackout_tracker.ui.settings_panel import SettingsPanel


class SettingsTabsTests(unittest.TestCase):
    def test_toast_preferences_survive_reload(self):
        panel = SettingsPanel(normalize_settings({}))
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
                             ['Моя локація', 'Звук', 'Сповіщення', 'Віджет', 'Оновлення', 'Про нас'])
            self.assertFalse(enabled.isChecked())
            self.assertFalse(seconds.isEnabled())
            self.assertTrue(panel.toast_controls['emergency'][0].isChecked())
        finally:
            panel.deleteLater()

    def test_widget_options_animate_and_preserve_values(self):
        panel = SettingsPanel(normalize_settings({}))
        panel.tabs.setCurrentIndex(3)
        panel.resize(700, 450)
        panel.show()
        self.app.processEvents()
        try:
            options = panel.widget_options
            natural = options.content.height()
            original = panel.values()
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('taskbar'))
            options.animation.setCurrentTime(130)
            self.app.processEvents()
            self.assertTrue(options.isVisible())
            self.assertGreater(options.height(), 0)
            self.assertLess(options.height(), natural)
            self.assertEqual(options.content.height(), natural)
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('both'))
            options.animation.setCurrentTime(260)
            self.assertTrue(options.isVisible())
            self.assertEqual(options.reveal, 1)
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('taskbar'))
            options.animation.setCurrentTime(260)
            self.assertTrue(options.isHidden())
            self.assertEqual(options.height(), 0)
            panel.load(normalize_settings(panel.values()))
            self.assertTrue(options.isHidden())
            panel.widget_display.setCurrentIndex(panel.widget_display.findData('widget'))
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
        panel.resize(700, 220)
        panel.show()
        saved = []
        panel.saved.connect(saved.append)
        try:
            for index, controls in ((0, [panel.region_selector, panel.queue_selector]),
                                    (4, [panel.interval, panel.interval.lineEdit()]),
                                    (3, [panel.position, panel.widget_display, panel.widget_style,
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

    def test_about_scrolls_only_text_at_different_panel_heights(self):
        panel = SettingsPanel(normalize_settings({}))
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        outer.setWidget(panel)
        outer.show()
        try:
            for width, height in ((700, 260), (700, 450), (380, 300)):
                outer.resize(width, height)
                panel.tabs.setCurrentIndex(3)
                self.app.processEvents()
                outer.verticalScrollBar().setValue(outer.verticalScrollBar().maximum())
                panel.tabs.setCurrentIndex(5)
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
                outer.resize(700, 1000)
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
        saved = []
        panel.saved.connect(saved.append)
        try:
            self.assertEqual(panel.selected_audio_language(), 'de')
            panel.audio_language_buttons['en'].click()
            self.assertEqual(saved[-1]['audio_language'], 'en')
            preferences = normalize_settings(panel.values())
            panel.load(preferences)
            self.assertEqual(panel.selected_audio_language(), 'en')
            with patch('blackout_tracker.ui.settings_panel.play_warning') as play:
                panel.audio_previews[10].click()
                play.assert_called_with(10, 'en')
                panel.audio_previews[5].click()
                play.assert_called_with(5, 'en')
                self.assertEqual(panel.values()['audio_language'], 'en')
            with patch('blackout_tracker.ui.settings_panel.play_message') as play:
                for ident, button in panel.message_previews.items():
                    button.click()
                    play.assert_called_with(ident, 'en')
            self.assertEqual(len(panel.audio_previews) + len(panel.message_previews), 5)
            self.assertEqual(sum(b.isChecked() for b in panel.audio_language_buttons.values()), 1)
            self.assertEqual(len(saved), 1)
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
        saved = []
        panel.saved.connect(saved.append)
        try:
            panel.audio_language_buttons['none'].click()
            self.assertEqual(saved[-1]['audio_language'], 'none')
            self.assertFalse(panel.notify_5.isEnabled())
            self.assertTrue(all(not button.isEnabled() for button in panel.message_previews.values()))
            panel.load(normalize_settings(panel.values()))
            self.assertEqual(panel.selected_audio_language(), 'none')
            panel.audio_language_buttons['ua'].click()
            self.assertTrue(panel.notify_5.isEnabled())
            self.assertTrue(all(button.isEnabled() for button in panel.audio_previews.values()))
            self.assertTrue(panel.section_scrolls[4].isAncestorOf(panel.interval))
            self.assertTrue(panel.section_scrolls[4].isAncestorOf(panel.autostart))
            self.assertEqual(panel.updates_grid.rowCount(), 2)
            self.assertEqual(panel.updates_grid.columnCount(), 2)
            self.assertFalse(panel.section_scrolls[0].isAncestorOf(panel.interval))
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
            panel.interval.setValue(7)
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
            panel.tabs.setCurrentIndex(3)
            self.assertFalse(panel.region_selector.menu.isVisible())
            panel.topmost.setChecked(not panel.topmost.isChecked())
            self.assertEqual(len(saved), saves + 1)
            self.assertEqual(saved[-1], panel.values())
            # A background refresh must keep the selected page.
            panel.load(panel.values())
            self.assertEqual(panel.tabs.currentIndex(), 3)
        finally:
            panel.close()
            panel.deleteLater()
