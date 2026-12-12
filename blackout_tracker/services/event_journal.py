"""Persistent schedule-change detection and bounded event history."""
import json
from copy import deepcopy
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.power.regions import REGIONS
from datetime import date
from blackout_tracker.power.schedule_parser import KYIV_TIMEZONE, parse_timestamp, valid_day


def event_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError('Invalid journal date')
    return parsed


def event_time(value):
    return parse_timestamp(value).astimezone(KYIV_TIMEZONE)


def valid_event(event):
    if not isinstance(event, dict) or not isinstance(event.get('title'), str):
        return False
    try:
        event_time(event['time'])
        if event.get('kind') == 'air_alert':
            if event.get('started_at'):
                event_time(event['started_at'])
            return all(isinstance(event.get(key), str) for key in ('location_name', 'description'))
        event_date(event['date'])
        return (all(isinstance(event.get(key), str) for key in ('group', 'region'))
                and valid_day(event['after']) and (event['before'] is None or valid_day(event['before'])))
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
        return False


class EventJournal:
    def __init__(self, path):
        self.path = path
        self.events = []
        self.snapshots = {}
        self.air_snapshots = {}
        self.error = ''
        try:
            stored = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(stored, dict):
                return
            if isinstance(stored.get('events'), list):
                self.events = [event for event in stored['events'][-500:] if valid_event(event)]
            if isinstance(stored.get('snapshots'), dict):
                self.snapshots = {key: days for key, days in stored['snapshots'].items()
                                  if isinstance(days, list) and all(map(valid_day, days))}
            self.air_snapshots = stored.get('air_snapshots', {}) if isinstance(stored.get('air_snapshots'), dict) else {}
        except (OSError, ValueError, AttributeError, RecursionError):
            pass

    def clear(self):
        """Clear history while preserving the baseline for future changes."""
        try:
            save_json_atomic(self.path, {'events': [], 'snapshots': self.snapshots, 'air_snapshots': self.air_snapshots})
        except OSError:
            self.error = 'Не вдалося очистити журнал на диску. Події збережено.'
            return False
        self.events = []
        self.error = ''
        return True

    def observe(self, schedule, now, previous=None):
        key = schedule['region'] + '/' + schedule['group']
        if schedule.get('operator'):
            key = json.dumps([schedule['region'], schedule['operator'], schedule['group']])
        baseline = self.snapshots.get(key)
        if baseline is None and previous and (previous.get('region'), previous.get('operator'), previous.get('group')) == (schedule['region'], schedule.get('operator'), schedule['group']):
            baseline = previous.get('days', [])
        today = now.date().isoformat()
        old_days = {d['date']: d for d in (baseline or [])}
        events = []
        for day in sorted(schedule['days'], key=lambda d: d['date']):
            if day['date'] < today or day['status'] == 'unknown':
                continue
            old = old_days.get(day['date'])
            if day['status'] == 'emergency':
                title = 'Екстрені відключення' if not old or old['status'] != 'emergency' else None
            elif old and old['status'] == 'emergency':
                title = 'Повернення до планового графіка'
            elif baseline is not None and (not old or old['status'] == 'unknown'):
                title = 'Опубліковано графік'
            elif old and (old['status'], old.get('intervals', [])) != (day['status'], day.get('intervals', [])):
                title = 'Змінено графік'
            else:
                title = None
            if title:
                events.append({'time': now.isoformat(), 'title': title, 'region': schedule['region'],
                               'group': schedule['group'], 'operator': schedule.get('operator'), 'date': day['date'],
                               'before': deepcopy(old), 'after': deepcopy(day)})
        if not events and not self.error and self.snapshots.get(key) == schedule['days']:
            return []
        self.snapshots[key] = deepcopy(schedule['days'])
        self.events = (self.events + events)[-500:]
        try:
            save_json_atomic(self.path, {'events': self.events, 'snapshots': self.snapshots, 'air_snapshots': self.air_snapshots})
            self.error = ''
        except OSError:
            self.error = 'Не вдалося зберегти журнал на диск. Події доступні в цьому сеансі.'
        return events

    def observe_air(self, state, uid, now):
        """Persist confirmed transitions, independently of sound/toast preferences."""
        if state.get('status') not in ('active', 'clear'):
            return []
        from blackout_tracker.alerts.locations import LOCATIONS
        if uid not in LOCATIONS:
            return []
        active = state['status'] == 'active'
        baseline = self.air_snapshots.get(uid)
        current = {'active': active, 'started_at': state.get('started_at') if active else None}
        if baseline == current:
            return []
        events = []
        was_active = isinstance(baseline, dict) and baseline.get('active') is True
        if active and not was_active or not active and was_active:
            events.append({'kind': 'air_alert', 'toast_kind': 'air_raid' if active else 'all_clear',
                           'time': now.isoformat(), 'title': state['text'] if active else 'Відбій повітряної тривоги',
                           'location_uid': uid, 'location_name': LOCATIONS[uid]['name'],
                           'started_at': state.get('started_at'), 'fetched_at': state.get('updated'),
                           'description': 'Час запису — момент підтвердження у програмі. Джерело: Alerts.in.ua.'})
        self.air_snapshots[uid] = current
        self.events = (self.events + events)[-500:]
        try:
            save_json_atomic(self.path, {'events': self.events, 'snapshots': self.snapshots, 'air_snapshots': self.air_snapshots})
            self.error = ''
        except OSError:
            self.error = 'Не вдалося зберегти журнал на диск. Події доступні в цьому сеансі.'
        return events


def event_summary(event):
    if event.get('kind') == 'air_alert':
        return event['location_name'] + ' · Alerts.in.ua'
    region = REGIONS.get(event['region'], event['region'])
    date = '.'.join(reversed(event['date'].split('-')))
    return f"{region} · Черга {event['group']} · {date}"


def describe_day(day):
    if not day or day['status'] == 'unknown':
        return 'Графік не опублікований'
    if day['status'] == 'emergency':
        return 'Екстрені відключення — планові інтервали орієнтовні'
    from blackout_tracker.power.schedule import format_time
    intervals = day.get('intervals', [])
    return '; '.join(f"{format_time(start)}–{format_time(end)}" + (' (можливе)' if kind == 'maybe' else '')
                     for start, end, kind in intervals) or 'Без планових відключень'
