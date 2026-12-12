import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
from blackout_tracker.audio.events import AirDataSounds, startup_messages, mode_message
from blackout_tracker.core.settings import normalize_settings, SOUND_MESSAGES
from blackout_tracker.audio.player import load_registry, message_paths, AUDIO_DIRECTORY
from blackout_tracker.alerts.audio import AirAlertAudio


class SoundEventsTests(unittest.TestCase):
    def test_unavailable_schedule_is_opt_in_and_sound_check_is_retired(self):
        self.assertFalse(normalize_settings({})['notify_schedule_unavailable'])
        self.assertTrue(normalize_settings({'notify_schedule_unavailable': True})['notify_schedule_unavailable'])
        self.assertNotIn('notify_sound_check', normalize_settings({'notify_sound_check': True}))
        self.assertNotIn('audio.sound_check', load_registry()['messages'])

    def test_scenario_switches_override_legacy_master_without_orphan_audio(self):
        from datetime import datetime, timezone
        player = Mock()
        controller = AirAlertAudio(player)
        prefs = normalize_settings({'notify_air_raid': False, 'audio_scenarios': {'red_started': True, 'changed_to_yellow': False}})
        state = dict(status='active', level='red', threats=[], updated=datetime.now(timezone.utc).isoformat())
        self.assertEqual(controller.update(state, '255', prefs), 'red_started')
        self.assertEqual(len(player.enqueue.call_args.args[0]), 4)
        player.reset_mock()
        controller.update(dict(state, level='yellow'), '255', prefs)
        player.enqueue.assert_not_called()

    def test_data_outage_debounced_once_and_recovered_once(self):
        monitor = AirDataSounds()
        def send(status, time, automatic=True, uid='255'):
            return monitor.evaluate({'status': status}, uid, automatic, time)
        self.assertIsNone(send('clear', 0))
        self.assertIsNone(send('stale', 10))
        self.assertIsNone(send('stale', 99))
        self.assertEqual(send('stale', 100), 'data.alerts_outdated')
        self.assertIsNone(send('unavailable', 101))
        self.assertIsNone(send('stale', 1000))
        self.assertEqual(send('active', 1001), 'data.alerts_resumed')
        self.assertIsNone(send('active', 1002))
        self.assertIsNone(send('unavailable', 1010))
        self.assertEqual(send('unavailable', 1100), 'data.alerts_unavailable')
        self.assertIsNone(send('unavailable', 1200, False))
        self.assertIsNone(send('clear', 1201))
        self.assertIsNone(send('unavailable', 1300))
        self.assertIsNone(send('unavailable', 1400, uid='31'))

    def test_short_glitch_does_not_announce_recovery(self):
        monitor = AirDataSounds()
        monitor.evaluate({'status': 'unavailable'}, '31', now=0)
        self.assertIsNone(monitor.evaluate({'status': 'clear'}, '31', now=10))

    def test_version_change_announced_once_not_first_start(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            self.assertEqual(startup_messages(folder, '1.0'), [])
            self.assertEqual(startup_messages(folder, '1.0'), [])
            self.assertEqual(startup_messages(folder, '1.1'), ['app.updated'])
            self.assertEqual(startup_messages(folder, '1.1'), [])

    def test_sound_mode_confirmation_only_on_mode_transition(self):
        old = normalize_settings({'audio_language': 'de'})
        new = dict(old, audio_language='none', notify_audio_disabled=True, notify_audio_enabled=True)
        self.assertEqual(mode_message(old, new), ('audio.disabled', 'de'))
        self.assertEqual(mode_message(new, dict(new, audio_language='en')), ('audio.enabled', 'en'))
        self.assertIsNone(mode_message(old, dict(old, audio_language='ua')))
        self.assertIsNone(mode_message(old, dict(new, notify_audio_disabled=False)))

    def test_every_file_has_a_settings_preview_and_persisted_control(self):
        from PySide6.QtWidgets import QApplication
        from blackout_tracker.ui.panels.settings_panel import SettingsPanel
        app = QApplication.instance() or QApplication([])
        panel = SettingsPanel(normalize_settings({'audio_language': 'de'}))
        panel.ensure_page(3)
        try:
            registry = load_registry()
            from blackout_tracker.alerts.audio import SCENARIO_LABELS, THREAT_LABELS, scenario_fragments
            self.assertEqual(set(panel.scenario_controls), set(SCENARIO_LABELS))
            self.assertEqual(set(panel.threat_controls), set(THREAT_LABELS))
            self.assertFalse(hasattr(panel, 'fragment_controls'))
            for checkbox in panel.scenario_controls.values():
                checkbox.setChecked(False)
            saved = normalize_settings(panel.values())
            self.assertFalse(any(saved['audio_scenarios'].values()))
            panel.load(saved)
            with patch('blackout_tracker.ui.panels.settings_panel.play_scenario') as play:
                for ident, button in panel.scenario_previews.items():
                    button.click()
                    play.assert_called_with(ident, 'de', ('drones',) if ident == 'new_threats' else (), intro_id=panel.audio_intro.currentData())
                for ident, button in panel.threat_previews.items():
                    button.click()
                    play.assert_called_with('new_threats', 'de', (ident,), intro_id=panel.audio_intro.currentData())
            covered = {p for ident in [*panel.message_previews, 'power.outage_in_5_minutes', 'power.outage_in_10_minutes']
                       for lang in registry['messages'][ident]['translations'] for p in message_paths(ident, lang)}
            for lang in ('ua','en','de'):
                fragments = set()
                for scenario in SCENARIO_LABELS:
                    fragments.update(scenario_fragments(scenario, ['drones'], lang))
                for threat in THREAT_LABELS:
                    fragments.update(scenario_fragments('new_threats', [threat], lang))
                covered.update(p for f in fragments for p in message_paths(f,lang,False))
            # This recording is retained but deliberately not played for unknown local status.
            unused = {p for lang in ('ua', 'en', 'de')
                      for p in message_paths('v2.alert.partial_region', lang, False)}
            self.assertEqual(covered | unused, set(AUDIO_DIRECTORY.resolve().glob('*/*.mp3')))
            self.assertEqual(len(covered), 129)
            panel.audio_language_buttons['none'].click()
            self.assertTrue(all(not button.isEnabled() for button in panel.scenario_previews.values()))
        finally:
            panel.deleteLater()
            app.processEvents()

    def test_fragment_filter_applies_to_alerts_and_common_intro(self):
        from datetime import datetime, timezone
        player = Mock()
        controller = AirAlertAudio(player)
        prefs = normalize_settings({'notify_air_raid': True, 'audio_fragments': {
            'v2.common.attention': False, 'v2.threat.drones': False}})
        state = dict(status='active', level='red', threats=['drones', 'cruise_missiles'],
                     updated=datetime.now(timezone.utc).isoformat())
        controller.update(state, '255', prefs)
        paths = player.enqueue.call_args.args[0]
        self.assertIn(message_paths('v2.common.attention')[0], paths)
        self.assertNotIn(message_paths('v2.threat.drones')[0], paths)
        self.assertIn(message_paths('v2.threat.cruise_missiles')[0], paths)
        self.assertEqual(len(message_paths('power.outage_in_5_minutes', enabled_fragments=prefs['audio_fragments'])), 2)
        prefs['audio_scenarios'] = {key: False for key in prefs['audio_scenarios']}
        player.reset_mock()
        controller.update(dict(state, level='yellow'), '255', prefs)
        player.enqueue.assert_not_called()
