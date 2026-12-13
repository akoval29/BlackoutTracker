import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from blackout_tracker.alerts.state import AirAlertsState, display_state
from blackout_tracker.alerts.locations import children

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc).timestamp()


def snapshot(*uids, **changes):
    data = dict(schemaVersion=2, available=True, detailsAvailable=True, stale=False,
                regions=[dict(name=r['name'], status='N') for r in children()],
                fetchedAt='2026-11-30T12:00:00Z', alerts=[dict(location_uid=uid,
                alert_type='air_raid', alert_level='red', started_at='2026-11-30T11:50:00Z') for uid in uids])
    return dict(data, **changes)


class AirAlertsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.state = AirAlertsState()
        self.state.select('255')

    def evaluate(self, data):
        return self.state.evaluate(data, NOW)

    def test_partial_snapshot_prevents_older_all_clear(self):
        self.state.select('8')
        self.assertEqual(self.evaluate(snapshot('8'))['event'], 'air_raid')
        partial = snapshot('255', fetchedAt='2026-11-30T12:00:15Z')
        self.assertEqual(self.state.evaluate(partial, NOW + 16)['status'], 'partial')
        older = snapshot(fetchedAt='2026-11-30T12:00:05Z')
        self.assertEqual(self.state.evaluate(older, NOW + 16)['status'], 'stale')
        self.assertTrue(self.state.active)
        newer = snapshot(fetchedAt='2026-11-30T12:00:19Z')
        self.assertEqual(self.state.evaluate(newer, NOW + 19)['event'], 'all_clear')

    def test_equal_time_cannot_clear_active_or_partial(self):
        for sequence in [('8',), ('255',), ('8', '255')]:
            state = AirAlertsState()
            state.select('8')
            for uid in sequence:
                state.evaluate(snapshot(uid), NOW)
            conflict = state.evaluate(snapshot(), NOW)
            self.assertNotEqual(conflict['status'], 'clear')
            self.assertIsNone(conflict['event'])
            newer = snapshot(fetchedAt='2026-11-30T12:00:01Z')
            self.assertEqual(state.evaluate(newer, NOW + 1)['event'], 'all_clear' if '8' in sequence else None)
            self.assertEqual(state.evaluate(newer, NOW + 1)['status'], 'clear')

    def test_ancestors_deduplicate_and_clear_only_when_all_end(self):
        self.assertEqual(self.evaluate(snapshot('8', '38', '255'))['event'], 'air_raid')
        self.assertIsNone(self.evaluate(snapshot('8', '38'))['event'])
        self.assertIsNone(self.evaluate(snapshot('38'))['event'])
        self.assertEqual(self.state.evaluate(snapshot(fetchedAt='2026-11-30T12:00:01Z'), NOW + 1)['event'], 'all_clear')
        self.assertIsNone(self.evaluate(snapshot())['event'])

    def test_failure_stale_incomplete_and_unknown_never_clear(self):
        self.evaluate(snapshot('255'))
        for data in (None, {}, snapshot(stale=True), snapshot(detailsAvailable=False),
                     snapshot(available=False), snapshot(fetchedAt='2026-11-30T11:59:00Z'),
                     snapshot(fetchedAt='2026-11-30T12:01:00Z'), snapshot(alerts=[{}]), snapshot('999999')):
            self.assertIsNone(self.evaluate(data)['event'])
            self.assertTrue(self.state.active)
        self.assertIsNone(self.evaluate(snapshot('255'))['event'])
        self.assertEqual(self.state.evaluate(snapshot(fetchedAt='2026-11-30T12:00:01Z'), NOW + 1)['event'], 'all_clear')

    def test_initial_clear_selection_change_kyiv_and_partial(self):
        self.assertIsNone(self.evaluate(snapshot())['event'])
        self.state.select('8')
        self.assertEqual(self.evaluate(snapshot('255'))['status'], 'partial')
        self.assertIsNone(self.evaluate(snapshot())['event'])
        self.state.select('31')
        self.assertEqual(self.evaluate(snapshot('14'))['status'], 'clear')
        self.assertEqual(self.evaluate(snapshot('31'))['event'], 'air_raid')
        self.state.select('14')
        self.assertIsNone(self.evaluate(snapshot())['event'])

    def test_level_change_does_not_repeat_generic_audio(self):
        data = snapshot('255')
        data['alerts'][0]['alert_level'] = 'yellow'
        self.assertEqual(self.evaluate(data)['event'], 'air_raid')
        self.assertIsNone(self.evaluate(snapshot('255'))['event'])

    def test_refresh_grace_is_visual_only_and_expires(self):
        self.evaluate(snapshot('255'))
        for age, expected in ((30, 'updating'), (59.99, 'updating'), (60, 'stale'), (300, 'stale')):
            state = self.state.evaluate(snapshot(), NOW + age)
            self.assertEqual(state['status'], 'stale')
            self.assertIsNone(state['event'])
            self.assertTrue(self.state.active)
            self.assertEqual(display_state(state, now=NOW + age, confirmed=self.state.confirmed)['status'], expected)
            self.assertEqual(state['status'], 'stale')
        self.assertEqual(display_state(state, automatic=False, now=NOW + 300, confirmed=self.state.confirmed)['status'], 'paused')
        failure = self.evaluate(None)
        self.assertEqual(display_state(failure)['status'], 'unavailable')

    def test_failed_requests_do_not_renew_or_replay_last_confirmation(self):
        for uids, status in (((), 'clear'), (('255',), 'active')):
            self.state.select(None)
            self.state.select('255')
            self.evaluate(snapshot(*uids))
            for age, expected in ((15, status), (29.99, status), (30, 'updating'), (59, 'updating'), (60, 'stale')):
                raw = self.state.evaluate(None, NOW + age)
                view = display_state(raw, now=NOW + age, confirmed=self.state.confirmed)
                self.assertEqual(view['status'], expected)
                self.assertEqual(view['updated'], snapshot()['fetchedAt'])
                self.assertIsNone(view['event'])
                self.assertEqual(raw['status'], 'unavailable')
            self.state.select('8')
            self.assertIsNone(self.state.confirmed)

    def test_conflicting_compact_snapshot_does_not_clear(self):
        self.evaluate(snapshot('255'))
        data = snapshot()
        for region in data['regions']:
            if region['name'] == 'Волинська область':
                region['status'] = 'R'
        self.assertEqual(self.evaluate(data)['status'], 'unavailable')
        self.assertTrue(self.state.active)

    def test_city_missing_from_directory_is_scoped_to_parent(self):
        data = snapshot('5279')
        data['alerts'][0]['location_oblast_uid'] = '279'
        self.assertEqual(self.evaluate(data)['status'], 'clear')  # Volyn unaffected.
        self.state.select('279')
        self.assertEqual(self.evaluate(data)['status'], 'partial')
        self.state.select('9')
        self.assertEqual(self.evaluate(data)['status'], 'partial')

    def test_client_blocks_provider_and_handles_rate_limits(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtNetwork import QNetworkReply
        from blackout_tracker.alerts.client import AirAlertsClient
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        client = AirAlertsClient('https://api.alerts.in.ua/v1/alerts/active.json')
        received = []
        client.received.connect(received.append)
        client.refresh()
        self.assertEqual(received, [None])
        self.assertIsNone(client.reply)
        reply = Mock()
        reply.attribute.return_value = 429
        reply.rawHeader.return_value = b'120'
        reply.error.return_value = QNetworkReply.NetworkError.UnknownContentError
        client.reply = reply
        with patch('blackout_tracker.alerts.client.time.monotonic', return_value=100):
            client.finished()
            self.assertEqual(client.retry_at, 220)
        self.assertIsNone(received[-1])
        reply.deleteLater.assert_called_once()
        client.deleteLater()

    def test_automatic_updates_preference_roundtrip(self):
        from blackout_tracker.core.settings import normalize_settings
        from blackout_tracker.ui.panels.settings_panel import SettingsPanel
        panel = SettingsPanel(normalize_settings({}))
        panel.ensure_page(0)
        try:
            self.assertTrue(panel.auto_alert_updates.isChecked())
            self.assertTrue(panel.alert_update_button.isEnabled())
            panel.auto_alert_updates.setChecked(False)
            panel.load(normalize_settings(panel.values()))
            self.assertFalse(panel.auto_alert_updates.isChecked())
        finally:
            panel.deleteLater()

    def test_scoped_response_rejects_wrong_location_and_accepts_ancestors(self):
        data = snapshot('8', schemaVersion=3, locationUid='255')
        data['regions'] = [r for r in data['regions'] if r['name'] == 'Волинська область']
        self.assertEqual(self.evaluate(data)['event'], 'air_raid')
        data['locationUid'] = '31'
        self.assertEqual(self.evaluate(data)['status'], 'unavailable')
        self.assertTrue(self.state.active)

    @patch('blackout_tracker.alerts.client.time.time', return_value=NOW + 30)
    def test_future_timestamp_does_not_block_next_alert(self, clock):
        import json
        from unittest.mock import Mock
        from PySide6.QtNetwork import QNetworkReply
        from blackout_tracker.alerts.client import AirAlertsClient
        client = AirAlertsClient()
        self.addCleanup(client.deleteLater)
        client.select('255')
        client.request_uid = '255'
        received = []
        client.received.connect(received.append)

        def send(status, stamp, *uids):
            body = snapshot(*uids, schemaVersion=3, locationUid='255', fetchedAt=stamp)
            body['regions'] = [r for r in body['regions'] if r['name'] == 'Волинська область']
            client.reply = Mock()
            client.reply.attribute.return_value = status
            client.reply.error.return_value = QNetworkReply.NetworkError.NoError
            client.reply.rawHeader.side_effect = lambda key: b'tag' if key == 'ETag' else stamp.encode()
            client.reply.readAll.return_value = json.dumps(body).encode()
            client.finished()

        send(200, '2026-11-30T13:00:00Z')
        self.assertIsNone(client.cached)
        send(200, '2026-11-30T12:00:05Z')
        good = client.cached
        self.assertIsNotNone(good)
        for status in (200, 304):
            send(status, '2026-11-30T13:00:00Z')
            self.assertIsNone(received[-1])
            self.assertIs(client.cached, good)
        send(200, '2026-11-30T12:00:16Z', '255')
        self.assertEqual(self.state.evaluate(received[-1], NOW + 30)['event'], 'air_raid')

    @patch('blackout_tracker.alerts.client.time.time', return_value=NOW + 30)
    def test_client_gzip_304_and_location_switch(self, clock):
        import json
        import gzip
        from unittest.mock import Mock
        from PySide6.QtNetwork import QNetworkReply
        from blackout_tracker.alerts.client import AirAlertsClient
        client = AirAlertsClient('https://example.test/alerts')
        client.select('255')
        client.request_uid = '255'
        received = []
        client.received.connect(received.append)
        data = snapshot('255', schemaVersion=3, locationUid='255')
        data['regions'] = [r for r in data['regions'] if r['name'] == 'Волинська область']

        def reply(status, content=b'', headers=None):
            value = Mock()
            value.attribute.return_value = status
            value.error.return_value = QNetworkReply.NetworkError.NoError
            value.readAll.return_value = content
            def header(name):
                self.assertIsInstance(name, str)  # PySide6 6.12 requires str here.
                return (headers or {}).get(name.encode('ascii'), b'')
            value.rawHeader.side_effect = header
            return value

        client.reply = reply(200, gzip.compress(json.dumps(data).encode()), {b'ETag': b'W/"test"'})
        client.finished()
        self.assertEqual(received[-1], data)
        client.reply = reply(304, headers={b'ETag': b'W/"test"', b'X-Alerts-Fetched-At': b'2026-11-30T12:00:30Z'})
        client.finished()
        self.assertEqual(received[-1]['fetchedAt'], '2026-11-30T12:00:30Z')
        self.assertEqual(received[-1]['alerts'], data['alerts'])
        self.assertEqual(self.state.evaluate(received[-1], NOW + 60)['status'], 'stale')
        client.reply = reply(200, json.dumps(dict(data, alerts=[], fetchedAt='2026-11-30T12:00:00Z')).encode(),
                             {b'ETag': b'older'})
        client.finished()
        self.assertIsNone(received[-1])
        self.assertEqual(client.cached['fetchedAt'], '2026-11-30T12:00:30Z')
        self.assertEqual(client.etag, 'W/"test"')
        client.select('31')
        self.assertIsNone(client.cached)
        self.assertIsNone(client.etag)
        count = len(received)
        client.reply = reply(200, json.dumps(data).encode())
        client.finished()  # delayed response for the previous selection
        self.assertEqual(len(received), count)
        client.deleteLater()

    def test_304_without_cached_body_cannot_create_clear(self):
        from unittest.mock import Mock
        from blackout_tracker.alerts.client import AirAlertsClient
        client = AirAlertsClient()
        client.uid = client.request_uid = '255'
        received = []
        client.received.connect(received.append)
        client.reply = Mock()
        client.reply.attribute.return_value = 304
        client.finished()
        self.assertEqual(received, [None])
        client.deleteLater()

    def test_ui_transitions_and_audio_use_existing_preferences(self):
        from PySide6.QtWidgets import QApplication
        from blackout_tracker.ui.main_window import MainWindow
        from blackout_tracker.ui.panels.settings_panel import SettingsPanel
        from blackout_tracker.core.settings import normalize_settings
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        owner = Mock()
        owner.preferences = normalize_settings({'alert_location_uid': '255'})
        owner.air_state = AirAlertsState()
        from blackout_tracker.alerts.audio import AirAlertAudio
        player = Mock()
        from blackout_tracker.services.text_notifications import ThreatChanges
        from blackout_tracker.audio.events import AirDataSounds
        owner.threat_changes = ThreatChanges()
        owner.air_data_sounds = AirDataSounds()
        owner.air_audio = AirAlertAudio(player)
        owner.preferences.update(notify_air_raid=True, notify_all_clear=True)
        owner.air_client.endpoint = 'https://example.test/getAirAlerts'
        owner.settings_panel = SettingsPanel(owner.preferences)
        owner.settings_panel.ensure_page(0)
        try:
            with patch('blackout_tracker.alerts.state.datetime', wraps=datetime) as date:
                date.now.return_value = datetime.fromtimestamp(NOW + 1, timezone.utc)
                for data in (snapshot('255'), snapshot('255'), None, snapshot(stale=True),
                             snapshot(fetchedAt='2026-11-30T12:00:01Z')):
                    owner.air_payload = data
                    MainWindow.update_air_alerts(owner)
                self.assertEqual(owner.event_toast.enqueue.call_count, 2)
                self.assertEqual(player.enqueue.call_count, 2)
                owner.play_notification.assert_not_called()
                self.assertIn('немає', owner.settings_panel.location_note.text())
            with patch('blackout_tracker.ui.main_window.play_message') as play:
                owner.preferences['notify_air_raid'] = False
                MainWindow.play_notification(owner, 'alert.air_raid')
                play.assert_not_called()
                owner.preferences['notify_air_raid'] = True
                MainWindow.play_notification(owner, 'alert.air_raid')
                play.assert_called_once_with('alert.air_raid', 'ua', enabled_fragments=owner.preferences['audio_fragments'])
                owner.preferences.update(notify_all_clear=True, audio_language='de')
                MainWindow.play_notification(owner, 'alert.air_raid_ended')
                play.assert_called_with('alert.air_raid_ended', 'de', enabled_fragments=owner.preferences['audio_fragments'])
                play.reset_mock()
                owner.preferences['audio_language'] = 'none'
                MainWindow.play_notification(owner, 'alert.air_raid')
                MainWindow.play_notification(owner, 'alert.air_raid_ended')
                play.assert_not_called()
        finally:
            owner.settings_panel.deleteLater()
