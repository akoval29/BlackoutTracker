import unittest
from blackout_tracker.audio.catalog import load_registry, message_paths
from blackout_tracker.alerts.audio import scenario_fragments
from blackout_tracker.audio.events import NetworkSounds


class UkrainianVoiceTests(unittest.TestCase):
    def test_corrected_english_warnings_have_distinct_recordings(self):
        registry = load_registry()
        five = registry['messages']['power.outage_in_5_minutes']['translations']['en']
        ten = registry['messages']['power.outage_in_10_minutes']['translations']['en']
        self.assertIn('five minutes', five['text'])
        self.assertIn('ten minutes', ten['text'])
        self.assertNotEqual(five['sha256'], ten['sha256'])
        self.assertNotEqual(five['path'], ten['path'])

    def test_split_notices_preserve_full_meaning_without_duplicate_phrases(self):
        registry = load_registry()
        for message, fragment in [('alert.yellow_level', 'v2.alert.possible_danger'),
                                  ('alert.level_changed_to_yellow', 'v2.alert.warning_remains'),
                                  ('data.alerts_outdated', 'v2.data.status_unconfirmed')]:
            for lang in ('ua', 'en', 'de'):
                paths = message_paths(message, lang, False)
                extra = message_paths(fragment, lang, False)[0]
                self.assertEqual(paths.count(extra), 1)
                self.assertTrue(all(path.parent.name == lang for path in paths))
                self.assertIn(registry['fragments'][fragment]['translations'][lang]['text'],
                              registry['messages'][message]['translations'][lang]['text'])

    def test_partial_does_not_claim_confirmed_personal_alert(self):
        for lang in ('ua', 'en', 'de'):
            fragments = scenario_fragments('partial_region', language=lang)
            self.assertNotIn('v2.alert.partial_region', fragments)
            self.assertEqual(fragments, ['v2.common.attention', 'v2.alert.possible_danger',
                                         'v2.instruction.check_local_status'])

    def test_yellow_scenarios_use_split_recordings_in_all_languages(self):
        for scenario, fragment in [('yellow_started', 'v2.alert.possible_danger'),
                                   ('changed_to_yellow', 'v2.alert.warning_remains')]:
            for lang in ('ua', 'en', 'de'):
                self.assertEqual(scenario_fragments(scenario, language=lang).count(fragment), 1)

    def test_network_transitions_are_confirmed_and_deduplicated(self):
        monitor = NetworkSounds()
        states = ['checking', 'online', 'limited', 'offline', 'disconnected',
                  'checking', 'limited', 'online', 'online', 'offline', 'disabled', 'online']
        self.assertEqual([monitor.evaluate(s) for s in states],
                         [None, None, None, 'network.connection_lost', None, None, None,
                          'network.connection_restored', None, 'network.connection_lost', None, None])

    def test_network_audio_is_available_in_all_languages(self):
        for lang in ('ua', 'en', 'de'):
            for ident in ('network.connection_lost', 'network.connection_restored'):
                paths = message_paths(ident, lang)
                self.assertEqual(len(paths), 2)
                self.assertTrue(all(path.parent.name == lang for path in paths))

    def test_network_delivery_obeys_sound_mode_and_deduplicates(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from PySide6.QtWidgets import QApplication, QPushButton
        from blackout_tracker.controllers.network_status import NetworkStatusMixin
        app = QApplication.instance() or QApplication([])
        for language in ('ua', 'en', 'de', 'none'):
            host = SimpleNamespace(network_monitor=SimpleNamespace(state='online', checked=None, enabled=True),
                                   network_button=QPushButton(), event_toast=Mock(), audio_player=Mock(),
                                   preferences={'audio_language': language})
            NetworkStatusMixin.update_network_indicator(host)
            host.event_toast.enqueue.assert_not_called()
            host.network_monitor.state = 'disconnected'
            NetworkStatusMixin.update_network_indicator(host)
            NetworkStatusMixin.update_network_indicator(host)
            self.assertEqual(host.event_toast.enqueue.call_count, 1)
            self.assertEqual(host.audio_player.enqueue.call_count, int(language != 'none'))
            if language != 'none':
                guard = host.audio_player.enqueue.call_args.kwargs['guard']
                self.assertTrue(guard())
            host.network_monitor.state = 'online'
            NetworkStatusMixin.update_network_indicator(host)
            self.assertEqual(host.event_toast.enqueue.call_count, 2)
            if language != 'none':
                self.assertFalse(guard())
            host.network_button.deleteLater()
