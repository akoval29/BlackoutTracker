"""Validated schedule adapters. All dates and boundaries use Europe/Kyiv."""
import json
import re
from datetime import datetime, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from blackout_tracker.power_regions import DEFAULT_REGION, REGIONS, groups_for

KYIV_TIMEZONE = ZoneInfo('Europe/Kyiv')
SCHEDULE_URL = 'https://raw.githubusercontent.com/Baskerville42/outage-data-ua/main/data/kyiv-region.json'
MONITOR_ROOT = 'https://raw.githubusercontent.com/chaichuk/UA-power-outages-monitor/'
MONITOR_COMMITS = 'https://api.github.com/repos/chaichuk/UA-power-outages-monitor/commits?path=artifacts/last-message.json&per_page=1'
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


def fetch_monitor(group, region):
    commit = read_json(MONITOR_COMMITS)[0]
    sha = commit['sha']
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Некоректний знімок')
    published = commit['commit']['committer']['date']
    data = read_json(MONITOR_ROOT + sha + '/artifacts/last-message.json')
    return parse_monitor_response(data, group, region, published, datetime.now(KYIV_TIMEZONE))


def read_json(url):
    request = Request(url, headers={'User-Agent': 'BlackoutTracker/0.12', 'Accept': 'application/json'})
    with urlopen(request, timeout=15) as response:
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError('Завелика відповідь сервера')
        return json.loads(body)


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


def is_schedule_fresh(schedule, now):
    age = (now - parse_timestamp(schedule['checked'])).total_seconds()
    source_fresh = schedule.get('provider') != 'ua-monitor' or -300 <= (now - parse_timestamp(schedule['updated'])).total_seconds() <= 21600
    max_age = 900 if schedule.get('provider') == 'firebase-power' else 1800
    return not schedule['stale'] and -300 <= age <= max_age and source_fresh


def fetch_reserve_schedule(group, region=DEFAULT_REGION):
    if region not in REGIONS or group not in groups_for(region):
        raise ValueError('Невідома черга')
    try:
        return fetch_monitor(group, region)
    except Exception:
        pass
    try:
        url = SCHEDULE_URL.replace('/kyiv-region.json', f'/{region}.json')
        result = parse_schedule_response(read_json(url), group, region)
        now = datetime.now(KYIV_TIMEZONE)
        if not is_schedule_fresh(result, now) or not any(d['date'] == now.date().isoformat() for d in result['days']):
            raise ValueError('Немає актуального графіка на сьогодні')
        return result
    except Exception:
        # Keep transport URLs and provider names out of user-visible errors.
        raise ValueError('Не вдалося отримати актуальний графік. Перевірте підключення та спробуйте пізніше.') from None


def format_time(minutes):
    return f'{minutes // 60:02d}:{minutes % 60:02d}'



def widget_color(schedule, now):
    """Use red during a scheduled outage and green otherwise."""
    minute = now.hour * 60 + now.minute + now.second / 60
    for day in (schedule or {}).get('days', []):
        if day['date'] == now.date().isoformat():
            if day['status'] == 'emergency':
                return '#f6ad55'
            if any(start <= minute < end and kind == 'off'
                   for start, end, kind in day['intervals']):
                return '#f87171'
            break
    return '#5ee0af'


def emergency_widget_state(schedule, now, elapsed):
    """Alternate emergency notice and tentative plan without changing source data."""
    if int(elapsed // 15) % 2 == 0:
        return 'Екстрені відключення · графік орієнтовний', 'Екстрені', '#f6ad55'
    planned = dict(schedule, days=[dict(day, status='scheduled') if day['status'] == 'emergency'
                                   else day for day in schedule['days']])
    label, target, _ = get_schedule_state(planned, now)
    text = '∞'
    if target is not None:
        seconds = max(0, int(target.timestamp() - now.timestamp()))
        text = f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'
    return 'Орієнтовно · ' + label, '≈ ' + text, widget_color(planned, now)


def outage_color(seconds):
    # Continuous green-to-red countdown, clamped at 60 and 10 minutes.
    progress = max(0.0, min(1.0, (3600 - seconds) / 3000))
    green, red = (94, 224, 175), (248, 113, 113)
    channels = [round(a + (b - a) * progress) for a, b in zip(green, red)]
    return '#' + ''.join(f'{channel:02x}' for channel in channels)


def get_schedule_state(schedule, now):
    """Return label, next known boundary and countdown color. Never infer unknown days."""
    if not schedule:
        return 'Очікуємо графік', None, '#8190a8'
    daymap = {d['date']: d for d in schedule['days']}
    current = daymap.get(now.date().isoformat())
    if not current or current['status'] == 'unknown':
        return 'Актуальний графік недоступний', None, '#8190a8'
    if current['status'] == 'emergency':
        return 'Екстрені відключення · графік орієнтовний', None, '#f6ad55'
    midnight = datetime.combine(now.date(), datetime.min.time(), KYIV_TIMEZONE)
    minute = (now.hour * 60 + now.minute) + now.second / 60
    for start, end, kind in current['intervals']:
        if start <= minute < end:
            target = midnight + timedelta(minutes=end)
            if kind == 'maybe':
                return 'Можливе відключення', target, '#f6ad55'
            # Merge consecutive outages across midnight, only if the next day is known.
            while target.hour == 0 and target.minute == 0:
                following = daymap.get(target.date().isoformat())
                if not following or following['status'] not in ('scheduled', 'no-outages'):
                    return 'Відключення за графіком; час відновлення невідомий', None, '#f87171'
                first = next((i for i in following['intervals'] if i[0] == 0), None)
                if first and first[2] == 'off':
                    target += timedelta(minutes=first[1])
                elif first and first[2] == 'maybe':
                    return 'Відключення; далі можливі обмеження', None, '#f6ad55'
                else:
                    break
            return 'До відновлення за графіком', target, '#f87171'
        if start > minute:
            label = 'До можливого відключення' if kind == 'maybe' else 'До відключення за графіком'
            return label, midnight + timedelta(minutes=start), outage_color((start - minute) * 60)
    tomorrow = daymap.get((now.date() + timedelta(days=1)).isoformat())
    if tomorrow and tomorrow['status'] == 'scheduled' and tomorrow['intervals']:
        start, _, kind = tomorrow['intervals'][0]
        return ('До можливого відключення' if kind == 'maybe' else 'До відключення за графіком',
                midnight + timedelta(days=1, minutes=start),
                outage_color((midnight + timedelta(days=1, minutes=start) - now).total_seconds()))
    return 'У відомому графіку більше немає відключень', None, '#5ee0af'


def fetch_schedule(group, region=DEFAULT_REGION, operator=None):
    from blackout_tracker.power_client import fetch_power
    try:
        return fetch_power(group, region, operator)
    except ValueError:
        raise
    except Exception:
        raise ValueError('Не вдалося отримати графік. Спробуйте оновити пізніше.') from None
