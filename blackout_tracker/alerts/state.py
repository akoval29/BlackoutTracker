"""getAirAlerts contract and conservative, location-scoped transitions."""
from datetime import datetime, timezone
from blackout_tracker.alerts.locations import LOCATIONS, location_path


def timestamp(value):
    date = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if date.tzinfo is None:
        raise ValueError('Timezone required')
    return date.timestamp()


FRESH_SECONDS = 30
DISPLAY_LIMIT_SECONDS = 60


def display_state(state, automatic=True, now=None, confirmed=None):
    """Allow normal refresh latency in presentation, never in alert decisions."""
    if state['status'] not in ('stale', 'unavailable'):
        return state
    state = dict(state, updated=confirmed['updated'] if confirmed else None, event=None,
                 previous=confirmed['status'] if confirmed else None)
    if not confirmed:
        return state
    now = datetime.now(timezone.utc).timestamp() if now is None else now
    age = now - timestamp(confirmed['updated'])
    if 0 <= age < FRESH_SECONDS and state['status'] == 'unavailable':
        return dict(confirmed, event=None)
    if not automatic:
        return dict(state, status='paused', text='Автооновлення вимкнено. Натисніть «Оновити зараз».')
    if 0 <= age < DISPLAY_LIMIT_SECONDS:
        previous = {'clear': 'Тривоги не було', 'active': 'Тривога, відбій не підтверджено',
                    'partial': 'Тривога в частині території'}[confirmed['status']]
        return dict(state, status='updating', previous=confirmed['status'],
                    text=previous + ' · очікуємо оновлення')
    return dict(state, status='stale', text='Поточний статус тривоги не підтверджено.')


class AirAlertsState:
    def __init__(self):
        self.uid = None
        self.active = None
        self.last_time = None
        self.last_nonclear_time = None
        self.confirmed = None

    def select(self, uid):
        if uid != self.uid:
            self.uid, self.active, self.last_time = uid, None, None
            self.last_nonclear_time = None
            self.confirmed = None

    def evaluate(self, payload, now=None):
        state = self._evaluate(payload, now)
        if state['status'] in ('active', 'clear', 'partial'):
            self.confirmed = dict(state, event=None)
        return state

    def _evaluate(self, payload, now=None):
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        result = dict(status='unavailable', text='Дані про тривоги недоступні', event=None)
        if self.uid not in LOCATIONS:
            return dict(result, status='unselected', text='Оберіть локацію для тривог')
        try:
            if not isinstance(payload, dict) or payload.get('schemaVersion') not in (2, 3):
                return result
            scoped = payload['schemaVersion'] == 3
            if scoped and payload.get('locationUid') != self.uid:
                return result
            fetched = timestamp(payload['fetchedAt'])
            result['updated'] = payload['fetchedAt']
            if (payload.get('available') is not True or payload.get('detailsAvailable') is not True
                    or not isinstance(payload.get('alerts'), list)):
                return result
            if (payload.get('stale') is not False or not 0 <= now - fetched < FRESH_SECONDS
                    or self.last_time is not None and fetched < self.last_time):
                return dict(result, status='stale', text='Дані про тривоги застарілі')
            direct, partial = [], []
            path = location_path(self.uid)
            regions = payload.get('regions')
            if (not isinstance(regions, list) or len(regions) != (1 if scoped else 27)
                    or any(not isinstance(r, dict) or not isinstance(r.get('name'), str)
                           or r.get('status') not in ('R', 'Y', 'P', 'N') for r in regions)):
                return result
            top = next((r['status'] for r in regions if r['name'] == LOCATIONS[path[0]]['name']), None)
            if top is None:
                return result
            for alert in payload['alerts']:
                if not isinstance(alert, dict) or not isinstance(alert.get('location_uid'), str) or not isinstance(alert.get('alert_type'), str):
                    return result
                timestamp(alert['started_at'])
                if alert.get('alert_level') not in (None, 'red', 'yellow'):
                    return result
                if alert.get('finished_at'):
                    timestamp(alert['finished_at'])
                    continue
                if alert['alert_type'] != 'air_raid':
                    continue
                uid = alert['location_uid']
                if uid not in LOCATIONS:
                    # Live API includes city-only UIDs outside its public directory.
                    # Their location_oblast_uid may actually reference the parent hromada.
                    parent_path = location_path(alert.get('location_oblast_uid'))
                    if not parent_path:
                        return result
                    if self.uid in parent_path:
                        partial.append(alert)
                    elif parent_path[-1] in path:
                        return result  # Unknown descendant cannot establish our local status.
                    continue
                if uid in path:
                    direct.append(alert)
                elif self.uid in location_path(uid) or alert.get('location_oblast_uid') == self.uid:
                    partial.append(alert)
            threats = set()
            for alert in direct:
                items = alert.get('threats') or []
                if not isinstance(items, list):
                    return result
                for threat in items:
                    if not isinstance(threat, dict) or not isinstance(threat.get('threat_type'), str):
                        return result
                    if threat.get('finished_at'):
                        timestamp(threat['finished_at'])
                        continue
                    if threat.get('started_at') and timestamp(threat['started_at']) > now:
                        continue
                    threats.add(threat['threat_type'])
            active = bool(direct)
            if not active and top in ('R', 'Y'):
                return result  # Compact and detailed snapshots disagree; never infer clear.
            # Conflicting snapshots at the same instant cannot confirm an all-clear.
            if active or partial:
                self.last_nonclear_time = fetched
            elif self.last_nonclear_time is not None and fetched <= self.last_nonclear_time:
                return result
            if partial and not active:
                self.last_time = fetched
                # A broad selection cannot establish a personal all-clear.
                return dict(result, status='partial', text='Тривога в частині обраної території. Уточніть локацію.')
            event = 'air_raid' if active and self.active is not True else 'all_clear' if not active and self.active is True else None
            self.active, self.last_time = active, fetched
            level = 'red' if any(a.get('alert_level') == 'red' for a in direct) else 'yellow' if any(a.get('alert_level') == 'yellow' for a in direct) else None
            text = 'Повітряна тривога' if active else 'Активної повітряної тривоги немає'
            if level:
                text += ' · ' + {'red': 'червоний рівень', 'yellow': 'жовтий рівень'}[level]
            return dict(result, status='active' if active else 'clear', text=text, event=event,
                        level=level, threats=sorted(threats), direct_local=any(a['location_uid'] == self.uid for a in direct),
                        started_at=min((a['started_at'] for a in direct), default=None))
        except (ValueError, TypeError, KeyError, AttributeError):
            return result
