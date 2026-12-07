"""Confirmed alert transitions to localized, indivisible audio recipes."""
from functools import lru_cache
import json
from blackout_tracker.notification_audio import AUDIO_DIRECTORY, message_paths, get_player
from blackout_tracker.air_alerts import timestamp
from blackout_tracker.alert_locations import LOCATIONS
from datetime import datetime, timezone

SCENARIO_LABELS = {
    'air_raid_started': 'Початок повітряної тривоги',
    'red_started': 'Повітряна тривога — червоний рівень',
    'yellow_started': 'Попередження — жовтий рівень',
    'raised_to_red': 'Підвищення рівня загрози до червоного',
    'changed_to_yellow': 'Зміна рівня загрози на жовтий',
    'partial_region': 'Тривога в частині області',
    'district_started': 'Початок тривоги у вибраному районі',
    'community_started': 'Початок тривоги у вибраній громаді',
    'new_threats': 'Нові загрози під час тривоги',
    'ongoing_on_startup': 'Тривога вже триває при запуску',
    'air_raid_ended': 'Відбій повітряної тривоги',
    'warning_lifted': 'Зняття попередження про загрозу',
}
THREAT_LABELS = {
    'drones': 'Загроза безпілотників',
    'ballistic_missiles': 'Загроза балістичних ракет',
    'cruise_missiles': 'Загроза крилатих ракет',
    'unspecified_missiles': 'Ракетна загроза без уточнення типу',
    'guided_aerial_bombs': 'Загроза керованих авіаційних бомб',
    'tactic_aircraft_activity': 'Активність тактичної авіації',
    'strategic_aircraft_activity': 'Активність стратегічної авіації',
    'mig31k_departure': 'Зліт МіГ-31К',
    'air_defense': 'Робота протиповітряної оборони',
}


def play_scenario(scenario_id, language='ua', threats=(), *, intro_id=None):
    if language == 'none':
        return
    paths = [p for f in scenario_fragments(scenario_id, threats, language)
             for p in message_paths(f, language, False)]
    if paths:
        get_player().enqueue(paths, pause_ms=configuration()['pauseBetweenFragmentsMs'], with_intro=True, language=language,
                             **({'intro_id': intro_id} if intro_id is not None else {}))


@lru_cache(maxsize=1)
def configuration():
    return json.loads((AUDIO_DIRECTORY / 'scenarios.json').read_text(encoding='utf-8'))


def scenario_fragments(scenario_id, threats=(), language='ua'):
    config = configuration()
    mapped = config['threatTypeToFragmentId']
    new = [mapped[t] for t in mapped if t in threats][:3]
    if scenario_id == 'new_threats' and not new:
        return []
    scenario = next(s for s in config['scenarios'] if s['id'] == scenario_id)
    language = {'uk': 'ua', 'uk-UA': 'ua', 'en-US': 'en', 'de-DE': 'de'}.get(language, language)
    sequence = scenario.get('sequenceByLanguage', {}).get(language, scenario['sequence'])
    return [fragment for item in sequence
            for fragment in ([item['fragmentId']] if 'fragmentId' in item else new)]


class AirAlertAudio:
    """Keeps audio deduplication independent of journal and toast transitions."""
    TAG = 'air-alert'

    def __init__(self, player):
        self.player = player
        self.uid = None
        self.previous = None
        self.level = None
        self.heard = set()
        self.pending = set()
        self.signature = None
        self.cycle = 0
        self.latest = {}

    def update(self, state, uid, preferences, now=None):
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        status = state['status']
        self.latest = state
        language = preferences.get('audio_language', 'ua')
        enabled = preferences.get('notify_all_clear' if status == 'clear' else 'notify_air_raid', False)
        level = state.get('level')
        fragment_flags = preferences.get('audio_fragments', {})
        scenario_flags = preferences.get('audio_scenarios', {})
        threat_flags = preferences.get('audio_threats', {})
        signature = (uid, status, level, language, preferences.get('audio_intro', 'message'), enabled, tuple(sorted(fragment_flags.items())),
                     tuple(sorted(scenario_flags.items())), tuple(sorted(threat_flags.items())))
        changed_location = uid != self.uid
        if changed_location:
            self.uid, self.previous, self.level = uid, None, None
            self.heard.clear()
            self.cycle += 1
        if signature != self.signature:
            self.signature = signature
            self.pending.clear()
            self.player.cancel_tag(self.TAG)
        if status not in ('active', 'clear', 'partial'):
            return None  # Do not erase confirmed history on connection loss.
        previous, old_level = self.previous, self.level
        scenario = None
        if status == 'clear':
            if previous == 'active':
                scenario = 'warning_lifted' if old_level == 'yellow' else 'air_raid_ended'
            self.heard.clear()
            self.pending.clear()
            if previous != 'clear':
                self.cycle += 1
        elif status == 'partial':
            if previous != 'partial' and LOCATIONS.get(uid, {}).get('type') == 'oblast':
                scenario = 'partial_region'
            # Partial coverage cannot confirm the end of an earlier local alert.
            if previous == 'active':
                return None
        elif previous != 'active':
            if level in ('red', 'yellow'):
                scenario = level + '_started'
            elif previous is None:
                scenario = 'ongoing_on_startup'
            elif state.get('direct_local') and LOCATIONS.get(uid, {}).get('type') in ('raion', 'hromada'):
                scenario = 'district_started' if LOCATIONS[uid]['type'] == 'raion' else 'community_started'
            else:
                scenario = 'air_raid_started'
        elif level != old_level and level in ('red', 'yellow'):
            scenario = ('raised_to_red' if old_level == 'yellow' else 'red_started') if level == 'red' else (
                'changed_to_yellow' if old_level == 'red' else 'yellow_started')
        self.previous, self.level = status, level
        available = set(state.get('threats', ())) - self.heard - self.pending
        suppressed = {t for t, f in configuration()['threatTypeToFragmentId'].items()
                      if not threat_flags.get(t, True) or (not scenario_flags and not fragment_flags.get(f, True))}
        self.heard.update(available & suppressed)
        available -= suppressed
        threats = [t for t in configuration()['threatTypeToFragmentId'] if t in available][:3] if status == 'active' else []
        if scenario is None and threats:
            scenario = 'new_threats'
        if scenario is None:
            return None
        enabled = scenario_flags.get(scenario, enabled)
        if not enabled or language == 'none':
            self.heard.update(threats)
            return scenario
        fragments = scenario_fragments(scenario, threats, language)
        if not scenario_flags:
            fragments = [f for f in fragments if fragment_flags.get(f, True)]
        if not any(f != 'v2.common.attention' and not f.startswith('v2.instruction.') for f in fragments):
            return scenario
        paths = [p for f in fragments for p in message_paths(f, language, False)]
        cycle = self.cycle
        self.pending.update(threats)

        def complete():
            if self.cycle == cycle:
                self.heard.update(threats)
                self.pending.difference_update(threats)

        def cancelled():
            if self.cycle == cycle:
                self.pending.difference_update(threats)

        def guard():
            try:
                return (self.signature == signature
                        and set(threats).issubset(self.latest.get('threats', ()))
                        and 0 <= datetime.now(timezone.utc).timestamp() - timestamp(self.latest['updated']) < 30)
            except (ValueError, KeyError, TypeError):
                return False

        self.player.enqueue(paths, tag=self.TAG, guard=guard, with_intro=True, language=language,
                            pause_ms=configuration()['pauseBetweenFragmentsMs'], on_complete=complete, on_cancel=cancelled)
        return scenario
