"""Text notification transitions, independent of audio preferences."""
from blackout_tracker.alerts.audio import THREAT_LABELS


MESSAGE_TOASTS = {
    'power.schedule_data_resumed': ('schedule_data_resumed', 'Оновлення графіка відновлено',
                                    'Знову отримуємо актуальний графік відключень.'),
    'power.schedule_fetch_failed': ('schedule_data_lost', 'Не вдалося оновити графік відключень',
                                    'Час відключення й відновлення світла може бути неточним.'),
    'power.scheduled_outage_start': ('outage_start', 'За графіком починається відключення',
                                    'Фактична наявність електрики може відрізнятися від плану.'),
    'power.scheduled_outage_end': ('outage_end', 'За графіком має відновитися світло',
                                  'Це плановий час, а не підтвердження відновлення електропостачання.'),
    'data.alerts_outdated': ('alert_data_lost', 'Дані про тривоги застаріли',
                            'Актуальний стан не підтверджено. Це не означає відбій тривоги.'),
    'data.alerts_unavailable': ('alert_data_lost', 'Не вдалося оновити дані про повітряні тривоги',
                               'Відсутність даних не означає відбій. Стежте за офіційними повідомленнями.'),
    'data.alerts_resumed': ('alert_data_resumed', 'Оновлення тривог відновлено',
                           'Знову отримуємо актуальні дані для вибраної локації.'),
}


def message_toast(message, location=''):
    if message not in MESSAGE_TOASTS:
        return []
    kind, title, description = MESSAGE_TOASTS[message]
    return [{'toast_kind': kind, 'title': title,
             'description': '\n'.join(filter(None, (location, description)))}]


class ThreatChanges:
    """Only confirmed changes within one location and active alert cycle."""
    def __init__(self):
        self.uid = None
        self.active = False
        self.level = None
        self.seen = set()

    def evaluate(self, state, uid, location=''):
        if uid != self.uid:
            self.__init__()
            self.uid = uid
        status = state.get('status')
        if status == 'clear':
            self.active, self.level, self.seen = False, None, set()
            return []
        if status != 'active':
            return []
        level = state.get('level')
        threats = set(state.get('threats') or ())
        events = []
        if self.active:
            if level in ('red', 'yellow') and level != self.level:
                name = 'червоний' if level == 'red' else 'жовтий'
                events.append({'toast_kind': 'alert_level', 'title': f'Рівень загрози змінено: {name}',
                               'description': location})
            new = threats - self.seen
            names = [title for key, title in THREAT_LABELS.items() if key in new]
            if names:
                events.append({'toast_kind': 'alert_threats', 'title': 'Нові загрози для вибраної території',
                               'description': '\n'.join(filter(None, (location, ', '.join(names))))})
        self.active, self.level = True, level
        self.seen.update(threats)
        return events
