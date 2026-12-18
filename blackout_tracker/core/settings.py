"""Defaults and validation for persisted user settings."""
import json
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES
from blackout_tracker.alerts.locations import LOCATIONS
WIDGET_STYLES = {'gradient': 'Градієнт', 'capsule': 'Капсула', 'stripe': 'Смужка стану',
                 'glow': 'Світний контур', 'indicator': 'Індикатор і таймер', 'card': 'Мінікартка'}
# Keep the original rendering keys for existing 1.9.0 preferences.
AIR_VARIANTS = {
    'gradient': 'air_gradient', 'capsule': 'air_capsule', 'stripe': 'air_satellite',
    'glow': 'air_glow', 'indicator': 'air_split', 'card': 'air_card',
}
AIR_WIDGET_STYLES = {variant: base for base, variant in AIR_VARIANTS.items()}
from blackout_tracker.power.regions import DEFAULT_REGION, REGIONS, valid_group, region_for_location, location_for_region, default_operator, operators_for

DEFAULTS = {'region': DEFAULT_REGION, 'group': '6.1', 'overlay_topmost': True, 'overlay_position': 'bottom', 'overlay_enabled': True, 'refresh_minutes': SCHEDULE_REFRESH_MINUTES, 'notify_5_minutes': True, 'notify_10_minutes': True, 'audio_language': 'ua', 'check_updates': True}

SOUND_MESSAGES = {
    'notify_air_raid': 'alert.air_raid',
    'notify_all_clear': 'alert.air_raid_ended',
    'notify_outage_start': 'power.scheduled_outage_start',
    'notify_restore_5_minutes': 'power.scheduled_restore_in_5_minutes',
    'notify_outage_end': 'power.scheduled_outage_end',
    'notify_schedule_changed': 'power.schedule_changed',
    'notify_schedule_unavailable': 'power.schedule_unavailable',
    'notify_schedule_data_resumed': 'power.schedule_data_resumed',
    'notify_update_available': 'app.update_available',
    'notify_alert_data_unavailable': 'data.alerts_unavailable',
    'notify_alert_data_outdated': 'data.alerts_outdated',
    'notify_alert_data_resumed': 'data.alerts_resumed',
    'notify_app_updated': 'app.updated',
    'notify_audio_enabled': 'audio.enabled',
    'notify_audio_disabled': 'audio.disabled',
    'notify_network_lost': 'network.connection_lost',
    'notify_network_restored': 'network.connection_restored',
}
DEFAULTS.update({key: True for key in SOUND_MESSAGES})
DEFAULTS['notify_schedule_unavailable'] = False

TOAST_TYPES = {'schedule': 'Зміни графіка', 'emergency': 'Екстрені відключення',
               'air_raid': 'Повітряна тривога', 'all_clear': 'Відбій тривоги',
               'schedule_data_lost': 'Графік не оновлюється',
               'schedule_data_resumed': 'Оновлення графіка відновлено',
               'network': 'Інтернет-з’єднання',
               'outage_5': 'За 5 хвилин до відключення',
               'outage_start': 'Початок відключення за графіком',
               'outage_end': 'Відновлення світла за графіком',
               'schedule_resumed': 'Повернення до планового графіка',
               'alert_level': 'Зміна рівня загрози',
               'alert_threats': 'Нові типи загроз',
               'alert_data_lost': 'Дані про тривоги не оновлюються',
               'alert_data_resumed': 'Оновлення тривог відновлено',
               'app_update': 'Доступна нова версія BT'}


TOAST_POSITIONS = {'top-left': 'Зверху ліворуч', 'top-center': 'Зверху по центру',
                   'top-right': 'Зверху праворуч', 'bottom-left': 'Знизу ліворуч',
                   'bottom-center': 'Знизу по центру', 'bottom-right': 'Знизу праворуч'}


def normalize_toasts(value):
    value = value if isinstance(value, dict) else {}
    result = {}
    for kind in TOAST_TYPES:
        item = value.get(kind, {})
        item = item if isinstance(item, dict) else {}
        seconds = item.get('seconds', 6)
        result[kind] = {'enabled': item.get('enabled') if type(item.get('enabled')) is bool else True,
                        'seconds': seconds if type(seconds) is int and 3 <= seconds <= 30 else 6}
    return result


def normalize_settings(value, group='6.1'):
    if not isinstance(value, dict):
        value = {}
    result = dict(DEFAULTS, group=group)
    from blackout_tracker.audio.catalog import load_registry, intro_options
    volume = value.get('audio_volume', 100)
    result['audio_volume'] = volume if type(volume) is int and 0 <= volume <= 100 else 100
    intro = value.get('audio_intro')
    result['audio_intro'] = intro if isinstance(intro, str) and intro in intro_options() else 'pop'
    fragments = value.get('audio_fragments', {})
    fragments = fragments if isinstance(fragments, dict) else {}
    result['audio_fragments'] = {ident: fragments.get(ident) if type(fragments.get(ident)) is bool else True
                                 for ident in load_registry()['fragments']}
    from blackout_tracker.alerts.audio import SCENARIO_LABELS, THREAT_LABELS, configuration
    scenarios = value.get('audio_scenarios', {})
    scenarios = scenarios if isinstance(scenarios, dict) else {}
    result['audio_scenarios'] = {}
    for ident in SCENARIO_LABELS:
        legacy = value.get('notify_all_clear' if ident in ('air_raid_ended', 'warning_lifted') else 'notify_air_raid', True)
        result['audio_scenarios'][ident] = scenarios[ident] if type(scenarios.get(ident)) is bool else legacy if type(legacy) is bool else True
    threats = value.get('audio_threats', {})
    threats = threats if isinstance(threats, dict) else {}
    result['audio_threats'] = {t: threats[t] if type(threats.get(t)) is bool else result['audio_fragments'].get(configuration()['threatTypeToFragmentId'][t], True) for t in THREAT_LABELS}
    # Whole-scenario controls replace hidden per-file exclusions. Retain the
    # legacy field for callers, with all pieces available to every recipe.
    result['audio_fragments'] = {ident: True for ident in load_registry()['fragments']}
    result['auto_alert_updates'] = value.get('auto_alert_updates') if type(value.get('auto_alert_updates')) is bool else True
    result['auto_schedule_updates'] = value.get('auto_schedule_updates') if type(value.get('auto_schedule_updates')) is bool else True
    result['network_monitor_enabled'] = value.get('network_monitor_enabled') if type(value.get('network_monitor_enabled')) is bool else True
    seconds = value.get('network_check_seconds', 60)
    result['network_check_seconds'] = seconds if type(seconds) is int and 5 <= seconds <= 3600 else 60
    result['toasts'] = normalize_toasts(value.get('toasts'))
    result['toast_topmost'] = value.get('toast_topmost') if type(value.get('toast_topmost')) is bool else True
    result['toasts_enabled'] = value.get('toasts_enabled') if type(value.get('toasts_enabled')) is bool else True
    position = value.get('toast_position')
    result['toast_position'] = position if isinstance(position, str) and position in TOAST_POSITIONS else 'bottom-right'
    uid = value.get('alert_location_uid')
    result['alert_location_uid'] = uid if isinstance(uid, str) and uid in LOCATIONS else None
    mode = value.get('overlay_display', 'widget')
    result['overlay_display'] = mode if mode in ('widget', 'taskbar', 'both') else 'widget'
    style = value.get('overlay_style')
    style = style if isinstance(style, str) else 'gradient'
    show_air = value.get('overlay_air_indicator')
    result['overlay_air_indicator'] = (show_air if type(show_air) is bool
                                       else style in AIR_WIDGET_STYLES or not value)
    result['overlay_style'] = AIR_WIDGET_STYLES.get(style, style if style in WIDGET_STYLES else 'gradient')
    scale = value.get('overlay_scale', 100)
    result['overlay_scale'] = scale if type(scale) is int and 75 <= scale <= 200 else 100
    opacity = value.get('overlay_opacity', 100)
    result['overlay_opacity'] = opacity if type(opacity) is int and 10 <= opacity <= 100 else 100
    coordinates = value.get('overlay_coordinates')
    result['overlay_coordinates'] = (list(coordinates) if isinstance(coordinates, (list, tuple))
                                     and len(coordinates) == 2
                                     and all(type(n) is int for n in coordinates) else None)
    if isinstance(value.get('region'), str) and value['region'] in REGIONS:
        result['region'] = value['region']
    if not result['alert_location_uid']:
        result['alert_location_uid'] = location_for_region(result['region'])
    shared_region = region_for_location(result['alert_location_uid'])
    if shared_region != result['region']:
        group = ''  # Never reuse a queue from another oblast.
    result['region'] = shared_region
    operator = value.get('operator', default_operator(shared_region))
    result['operator'] = operator if any(o['key'] == operator for o in operators_for(shared_region)) else default_operator(shared_region)
    result['group'] = valid_group(shared_region, group, result['operator'])
    for key in ('overlay_enabled', 'overlay_topmost', 'notify_5_minutes', 'notify_10_minutes', 'check_updates', *SOUND_MESSAGES):
        if type(value.get(key)) is bool:
            result[key] = value[key]
    if 'notify_5_minutes' not in value and type(value.get('sound_enabled')) is bool:
        result['notify_5_minutes'] = value['sound_enabled']
    if value.get('audio_language') in ('ua', 'en', 'de', 'none'):
        result['audio_language'] = value['audio_language']
    if value.get('overlay_position') in ('top', 'top-right', 'top-left', 'bottom-right', 'bottom-left', 'bottom'):
        result['overlay_position'] = value['overlay_position']
    result['refresh_minutes'] = SCHEDULE_REFRESH_MINUTES
    return result


def read_settings(path, *, require_group=False):
    legacy = {}
    for candidate in (path, path.with_name('settings.backup.json')):
        try:
            value = json.loads(candidate.read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(value, dict):
            continue
        if (require_group or 'group' in value) and not isinstance(value.get('group'), str):
            continue
        if value.get('region') is not None and not isinstance(value['region'], str):
            continue
        if 'group' not in value:
            if candidate == path:
                legacy = value
            continue
        return value
    return legacy


def load_settings(path, group):
    return normalize_settings(read_settings(path), group)
