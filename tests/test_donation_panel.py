import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QPushButton
from blackout_tracker.ui.components import donation_panel as donations
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.ui.panels.settings_panel import SettingsPanel


class DonationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = donations.QApplication.instance() or donations.QApplication([])

    def test_extra_height_does_not_separate_text_from_actions(self):
        panel = SettingsPanel(normalize_settings({}))
        self.addCleanup(panel.deleteLater)
        panel.tabs.setCurrentIndex(5)
        panel.show()
        for index, action in ((1, panel.donations), (2, panel.share_download.parentWidget())):
            panel.about_tabs.setCurrentIndex(3)
            self.app.processEvents()
            panel.about_tabs.setCurrentIndex(index)
            positions = []
            for height in (640, 920):
                panel.resize(700, height)
                self.app.processEvents()
                positions.append(action.y())
            self.assertEqual(*positions)
        panel.close()

    def test_only_uah_jar_without_currency_buttons(self):
        with (patch.object(donations, 'QDesktopServices') as browser,
              patch.object(donations, 'QApplication') as app,
              patch.object(donations.segno, 'make_qr', wraps=donations.segno.make_qr) as qr):
            block = donations.DonationPanel()
            self.addCleanup(block.deleteLater)
            url = 'https://send.monobank.ua/jar/9qZgLEX1zo'
            self.assertCountEqual(block.findChildren(QPushButton), [block.open_button, block.copy_button])
            self.assertEqual(block.link.text(), url)
            self.assertEqual(qr.call_args.args[0], url)
            block.open_button.click()
            browser.openUrl.assert_called_once_with(QUrl(url))
            block.copy_button.click()
            app.clipboard.return_value.setText.assert_called_once_with(url)

    def test_donation_and_share_tabs(self):
        panel = SettingsPanel(normalize_settings({}))
        self.addCleanup(panel.deleteLater)
        panel.tabs.setCurrentIndex(5)
        block = panel.donations
        self.assertEqual(panel.about_tabs.currentIndex(), 1)
        self.assertFalse(panel.share_download.isVisibleTo(panel.about_scroll))
        self.assertFalse(block.isHidden())
        self.assertFalse(block.isWindow())
        self.assertFalse(block.qr.pixmap().isNull())
        panel.about_tabs.setCurrentIndex(2)
        self.assertTrue(block.isHidden())
        self.assertTrue(panel.share_download.isVisibleTo(panel.about_scroll))
        with patch.object(donations, 'QApplication') as app:
            panel.share_download.click()
            app.clipboard.return_value.setText.assert_called_once_with(
                'https://github.com/akoval29/BlackoutTracker/releases/latest/download/BlackoutTracker-win-x64.zip')
            self.assertIn('скопійовано', panel.share_download.text())
        panel.about_tabs.setCurrentIndex(0)
        self.assertFalse(panel.share_download.isVisibleTo(panel.about_scroll))
        self.assertTrue(block.isHidden())
        panel.tabs.setCurrentIndex(0)
        panel.tabs.setCurrentIndex(5)
        self.assertEqual(panel.about_tabs.currentIndex(), 1)
        self.assertFalse(block.isHidden())
