"""Validate provider payloads and normalize Kyiv timestamps."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from blackout_tracker.power.regions import DEFAULT_REGION, REGIONS, groups_for


KYIV_TIMEZONE = ZoneInfo('Europe/Kyiv')
MONITOR_REGIONS = {'kyiv-region': 'kiivska-oblast', 'kyiv': 'kyiv',
                   'odesa': 'odeska-oblast', 'dnipro': 'dnipropetrovska-oblast'}


def parse_monitor_response(data, group, region, published, now):
    """Validate actual day keys, never the aggregate's date_today label."""
    age = (now - parse_timestamp(published)).total_seconds()
    if not -300 <= age <= 21600:
        raise ValueError('Знімок джерела застарів')
    matches = [r for r in data['regions'] if r['cpu'] == MONITOR_REGIONS[region]]
    if len(matches) != 1 or type(matches[0].get('emergency')) is not bool:
        raise ValueError('Невідомий стан регіону')
    source = matches[0]
    expected = {format_time(m) for m in range(0, 1440, 30)}
    days = []
    for date, slots in source['schedule'][group].items():
        datetime.strptime(date, '%Y-%m-%d')
        if date not in {now.date().isoformat(), (now.date() + timedelta(days=1)).isoformat()}:
            continue
        if set(slots) != expected or any(type(v) is not int or v not in (1, 2) for v in slots.values()):
            raise ValueError('Неповний або невідомий графік')
        intervals = []
        for minute in range(0, 1440, 30):
            if slots[format_time(minute)] == 2:
                if intervals and intervals[-1][1] == minute:
                    intervals[-1][1] += 30
                else:
                    intervals.append([minute, minute + 30, 'off'])
        # This aggregator loses WaitingForSchedule when converting empty YASNO
        # slots to all-on. Do not infer a no-outage day from that representation.
        if not intervals:
            continue
        emergency = source['emergency'] and date == now.date().isoformat()
        days.append({'date': date, 'status': 'emergency' if emergency else 'scheduled', 'intervals': intervals})
    if not any(d['date'] == now.date().isoformat() for d in days):
        raise ValueError('Немає підтвердженого графіка на сьогодні')
    warning = ''
    if source['emergency']:
        warning = 'У регіоні повідомлено про екстрені відключення. План може не діяти.'
    return {'region': region, 'group': group, 'provider': 'ua-monitor',
            'checked': now.isoformat(), 'updated': published, 'stale': False,
            'warning': warning, 'days': days}


def valid_day(day):
    if not isinstance(day, dict) or day.get('status') not in ('scheduled', 'no-outages', 'unknown', 'emergency'):
        return False
    try:
        datetime.strptime(day['date'], '%Y-%m-%d')
        if not isinstance(day.get('intervals'), list):
            return False
        last = 0
        for start, end, kind in day['intervals']:
            if (type(start) is not int or type(end) is not int or not last <= start < end <= 1440
                    or kind not in ('off', 'maybe')):
                return False
            last = end
        return True
    except (KeyError, ValueError, TypeError):
        return False


def parse_timestamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Час джерела не має часового поясу')
    return result


def parse_schedule_response(data, group, region=DEFAULT_REGION):
    if region not in REGIONS or group not in groups_for(region) or data['regionId'] != region or data['lastUpdateStatus']['ok'] is not True:
        raise ValueError('Не вдалося підтвердити актуальність графіка')
    days = []
    for epoch, groups in data['fact']['data'].items():
        slots = groups.get('GPV' + group)
        if slots is None:
            continue
        intervals = []
        for hour in range(1, 25):
            kind = slots[str(hour)]
            ranges = {'yes': [], 'no': [(0, 60, 'off')], 'first': [(0, 30, 'off')],
                      'second': [(30, 60, 'off')], 'maybe': [(0, 60, 'maybe')],
                      'mfirst': [(0, 30, 'maybe')], 'msecond': [(30, 60, 'maybe')]}
            if kind not in ranges:
                raise ValueError('Невідомий стан у графіку')
            for start, end, state in ranges[kind]:
                start, end = start + (hour - 1) * 60, end + (hour - 1) * 60
                if intervals and intervals[-1][1] == start and intervals[-1][2] == state:
                    intervals[-1][1] = end
                else:
                    intervals.append([start, end, state])
        days.append({'date': datetime.fromtimestamp(int(epoch), KYIV_TIMEZONE).date().isoformat(),
                     'status': 'scheduled' if intervals else 'no-outages', 'intervals': intervals})
    checked = data['lastUpdateStatus']['at']
    parse_timestamp(checked)
    updated = datetime.strptime(data['fact']['update'], '%d.%m.%Y %H:%M').replace(tzinfo=KYIV_TIMEZONE)
    attention = (data.get('attention') or {}).get('text', '').lower()
    emergency = bool(re.search(r'(?<!не )\b(?:впровадж\w*|застос\w*|діють|введен\w*)\s+(?:екстрен\w*|аварійн\w*)\s+відключ', attention))
    if emergency:
        checked_date = parse_timestamp(checked).astimezone(KYIV_TIMEZONE).date().isoformat()
        for day in days:
            if day['date'] == checked_date:
                day['status'] = 'emergency'
    warning = 'У регіоні повідомлено про екстрені відключення. План може не діяти.' if emergency else ''
    return {'region': region, 'group': group, 'warning': warning, 'provider': 'github', 'checked': checked,
            'updated': updated.isoformat(), 'stale': False, 'days': days}


def format_time(minutes):
    return f'{minutes // 60:02d}:{minutes % 60:02d}'
