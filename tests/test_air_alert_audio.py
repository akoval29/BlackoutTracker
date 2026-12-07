import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import Mock
from datetime import datetime, timezone
from blackout_tracker.air_alert_audio import AirAlertAudio, scenario_fragments, configuration
from blackout_tracker.notification_audio import message_paths
from blackout_tracker.air_alerts import AirAlertsState
from tests.test_air_alerts import snapshot, NOW

class ModularAudioTests(unittest.TestCase):
    def setUp(self):
        self.player=Mock()
        self.audio=AirAlertAudio(self.player)
        self.prefs=dict(audio_language='ua',notify_air_raid=True,notify_all_clear=True)
    def state(self,status='active',level=None,threats=(),**kw):
        return dict(status=status,level=level,threats=list(threats),updated=datetime.now(timezone.utc).isoformat(),**kw)
    def send(self,state,uid='255'):
        return self.audio.update(state,uid,self.prefs)
    def finish(self):
        self.player.enqueue.call_args.kwargs['on_complete']()
    def test_start_levels_priority_and_end(self):
        self.assertEqual(self.send(self.state(level='yellow',threats=['drones'])),'yellow_started')
        self.finish()
        self.assertIsNone(self.send(self.state(level='yellow',threats=['drones'])))
        self.assertEqual(self.send(self.state(level='red',threats=['drones','cruise_missiles'])),'raised_to_red')
        self.assertEqual(len(self.player.enqueue.call_args.args[0]),5)
        self.finish()
        self.assertEqual(self.send(self.state(level='yellow')),'changed_to_yellow')
        self.assertEqual(self.send(self.state('clear')),'warning_lifted')
        self.assertIsNone(self.send(self.state('clear')))
    def test_startup_and_direct_vs_inherited(self):
        self.assertEqual(self.send(self.state()),'ongoing_on_startup')
        self.send(self.state('clear'))
        self.assertEqual(self.send(self.state(direct_local=True)),'community_started')
        self.send(self.state('clear'))
        self.assertEqual(self.send(self.state(direct_local=False)),'air_raid_started')
        self.send(self.state('clear'),'38')
        self.assertEqual(self.send(self.state(direct_local=True),'38'),'district_started')
    def test_threats_limit_and_dedup_until_confirmed_clear(self):
        threats=list(configuration()['threatTypeToFragmentId'])[:5]
        self.assertEqual(self.send(self.state(threats=threats)),'ongoing_on_startup')
        self.assertEqual(len(self.player.enqueue.call_args.args[0]),6)
        self.finish()
        self.assertEqual(self.send(self.state(threats=threats)),'new_threats')
        self.assertEqual(len(self.player.enqueue.call_args.args[0]),3)
        self.finish()
        self.assertIsNone(self.send(self.state(threats=threats)))
        self.send(self.state('unavailable'))
        self.assertIsNone(self.send(self.state(threats=threats)))
        self.send(self.state(threats=[]))
        self.assertIsNone(self.send(self.state(threats=threats)))
        self.send(self.state('clear'))
        self.assertEqual(self.send(self.state(threats=threats)),'air_raid_started')
    def test_guard_and_cancellation(self):
        self.send(self.state(threats=['drones']))
        guard=self.player.enqueue.call_args.kwargs['guard']
        self.assertTrue(guard())
        self.send(self.state('stale'))
        self.assertFalse(guard())
        self.player.cancel_tag.assert_called_with('air-alert')
        self.send(self.state(threats=['drones']))
        guard=self.player.enqueue.call_args.kwargs['guard']
        self.send(self.state('clear'),'38')
        self.assertFalse(guard())
    def test_silent_disabled_unknown_partial(self):
        self.prefs['audio_language']='none'
        self.assertEqual(self.send(self.state(level='red')),'red_started')
        self.player.enqueue.assert_not_called()
        self.assertIsNone(self.send(self.state(level='red',threats=['not_a_supported_threat'])))
        self.send(self.state('clear'))
        self.assertEqual(self.send(self.state('partial'),'8'),'partial_region')
        self.assertIsNone(self.send(self.state('partial'),'8'))
        self.assertIsNone(self.send(self.state('clear'),'8'))
    def test_every_scenario_resolves_three_languages(self):
        for scenario in configuration()['scenarios']:
            for language in ('ua','en','de'):
                fragments=scenario_fragments(scenario['id'],['drones','drones','invented'], language)
                self.assertEqual(fragments.count('v2.common.attention'),1)
                for fragment in fragments:
                    self.assertEqual(len(message_paths(fragment,language,False)),1)
    def test_cancelled_unspoken_threat_is_not_marked_heard(self):
        self.send(self.state(threats=['drones']))
        self.player.enqueue.call_args.kwargs['on_cancel']()
        self.assertNotIn('drones', self.audio.heard)
        self.assertEqual(self.send(self.state(threats=['drones'])), 'new_threats')
    def test_scope_finished_and_invalid_threats(self):
        model=AirAlertsState();model.select('255')
        data=snapshot('8','255')
        data['alerts'][0]['threats']=[dict(threat_type='drones'),dict(threat_type='cruise_missiles',finished_at='2026-11-30T11:59:00Z')]
        data['alerts'][1]['threats']=[dict(threat_type='drones')]
        result=model.evaluate(data,NOW)
        self.assertEqual(result['threats'],['drones'])
        self.assertTrue(result['direct_local'])
        data['alerts'][1]['threats']=[{}]
        self.assertEqual(model.evaluate(data,NOW)['status'],'unavailable')
