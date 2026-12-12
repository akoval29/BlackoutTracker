import os
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from blackout_tracker.services.event_journal import EventJournal, event_summary
from blackout_tracker.ui.panels.event_journal_panel import EventJournalPanel
from blackout_tracker.ui.widgets.air_alert_card import AirAlertCard
from PySide6.QtWidgets import QApplication


class AirJournalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_transitions_persist_without_duplicates_and_render(self):
        now = datetime.now(timezone.utc)
        active = dict(status='active', text='Повітряна тривога', started_at=now.isoformat(), updated=now.isoformat())
        clear = dict(status='clear', text='Активної повітряної тривоги немає', updated=now.isoformat())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events.json'
            journal = EventJournal(path)
            self.assertEqual(journal.observe_air(clear, '31', now), [])
            self.assertEqual(len(journal.observe_air(active, '31', now)), 1)
            self.assertEqual(journal.observe_air(active, '31', now), [])
            for status in ('stale', 'unavailable', 'partial', 'unselected'):
                self.assertEqual(journal.observe_air(dict(status=status), '31', now), [])
            journal = EventJournal(path)
            self.assertEqual(journal.observe_air(active, '31', now), [])
            self.assertEqual(len(journal.observe_air(clear, '31', now)), 1)
            self.assertEqual(journal.observe_air(clear, '31', now), [])
            self.assertEqual([e['toast_kind'] for e in journal.events], ['air_raid', 'all_clear'])
            self.assertIn('Київ', event_summary(journal.events[0]))
            panel = EventJournalPanel()
            panel.refresh(journal)
            self.assertEqual(panel.cards.count(), 2)
            panel.deleteLater()
            self.assertTrue(journal.clear())
            self.assertEqual(EventJournal(path).observe_air(clear, '31', now), [])

    def test_location_independence_and_continuing_alert_not_repeated(self):
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            journal = EventJournal(Path(folder) / 'events.json')
            active = dict(status='active', text='Повітряна тривога', started_at='2026-11-30T12:00:00Z')
            journal.observe_air(active, '31', now)
            journal.observe_air(dict(active, started_at='2026-11-30T12:05:00Z'), '31', now)
            self.assertEqual(len(journal.events), 1)
            journal.observe_air(active, '14', now)
            self.assertEqual(len(journal.events), 2)

    def test_card_states_fit_and_keep_plain_text(self):
        card = AirAlertCard()
        card.resize(330, 190)
        for state in ('active', 'clear', 'partial', 'stale', 'unavailable', 'unselected'):
            card.present(state, 'Київська область', 'Оновлено: 30.11 12:00:00\nТестовий стан')
            self.assertTrue(card.badge.text())
            self.assertIn('Тестовий стан', card.details.text())
        card.deleteLater()
