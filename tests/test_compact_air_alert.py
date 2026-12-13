import os
import unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.widgets.compact_air_alert import CompactAirAlert


class CompactAirAlertTests(unittest.TestCase):
    def test_widget_uses_plain_language_without_assuming_clear(self):
        bar = CompactAirAlert()
        self.addCleanup(bar.deleteLater)
        bar.present('updating', scope='255', previous='clear', updated='2026-12-12T17:53:49Z')
        self.assertEqual(bar.widget_hint('Тетіївська територіальна громада'),
                         'Тривоги не було\nТетіївська громада\nОстаннє успішне оновлення: 12.12 19:53:49 · Київ')
        bar.present('stale', scope='255', last_active=True)
        self.assertIn('Відбій тривоги ще не підтверджено', bar.widget_hint(''))
        bar.present('clear', scope='255', event='all_clear')
        self.assertIn('Відбій тривоги', bar.widget_hint(''))

    def test_update_time_uses_kyiv_and_resets_on_location_change(self):
        bar = CompactAirAlert()
        try:
            bar.present('clear', scope='255', updated='2026-12-07T00:35:11Z')
            self.assertEqual(bar.updated_label.text(), 'Оновлено: 07.12.2026 02:35:11 · Київ')
            self.assertFalse(bar.updated_label.isHidden())
            bar.present('unavailable', scope='255')
            self.assertIn('02:35:11', bar.updated_label.text())
            bar.present('stale', scope='255', updated='invalid')
            self.assertIn('02:35:11', bar.updated_label.text())
            bar.present('unavailable', scope='31')
            self.assertTrue(bar.updated_label.isHidden())
            self.assertEqual(bar.updated_label.text(), '')
        finally:
            bar.deleteLater()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_clear_is_not_called_all_clear_until_confirmed_transition(self):
        bar = CompactAirAlert()
        try:
            bar.present('clear', scope='255')
            self.assertEqual(bar.label.text(), 'Повітряної тривоги немає')
            bar.present('active', scope='255', event='air_raid')
            self.assertEqual(bar.label.text(), 'Повітряна тривога')
            bar.present('clear', scope='255', event='all_clear')
            self.assertEqual(bar.label.text(), 'Відбій повітряної тривоги')
            bar.present('clear', scope='255')
            self.assertEqual(bar.label.text(), 'Відбій повітряної тривоги')
            bar.present('clear', scope='31')
            self.assertEqual(bar.label.text(), 'Повітряної тривоги немає')
        finally:
            bar.deleteLater()

    def test_missing_or_stale_data_never_reports_clear(self):
        bar = CompactAirAlert()
        try:
            for status in ('unavailable', 'stale', 'paused', 'updating'):
                bar.present(status, scope='255', last_active=True, details='Відбій не підтверджено')
                self.assertIn('відбій не підтверджено', bar.label.text())
                self.assertEqual(bar.toolTip(), 'Відбій не підтверджено')
                self.assertFalse(bar.icon.pixmap().isNull())
                bar.present(status, scope='255', last_active=False)
                self.assertNotIn('немає', bar.label.text().replace('немає даних', ''))
            bar.present('partial', scope='255')
            self.assertIn('частині території', bar.label.text())
        finally:
            bar.deleteLater()
