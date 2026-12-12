"""Scoped power requests. Provider credentials never leave the Firebase backend."""
from datetime import datetime, timedelta
from urllib.parse import urlencode
from blackout_tracker.power.regions import default_operator

ENDPOINT = 'https://europe-west1-niderlands-3bd21.cloudfunctions.net/BTGetPowerSchedules'


def parse_power(data, region, group, operator):
    from blackout_tracker.power.schedule import KYIV_TIMEZONE, parse_timestamp
    if (data['region'], data['operator'], data['queue']['id']) != (region, operator, group):
        raise ValueError('Невідповідна локація графіка')
    date = datetime.strptime(data['date'], '%Y-%m-%d').date()
    if date != datetime.now(KYIV_TIMEZONE).date():
        raise ValueError('Графік на сьогодні ще не опубліковано')
    checked = data['fetchedAt']
    parse_timestamp(checked)
    if (parse_timestamp(data['syncedAt']) - datetime.now(KYIV_TIMEZONE)).total_seconds() > 300:
        raise ValueError('Некоректний час публікації графіка')
    if type(data['emergency']) is not bool or type(data['stale']) is not bool:
        raise ValueError('Невідомий стан графіка')
    days = []
    for offset, key in enumerate(('todaySlots', 'tomorrowSlots')):
        slots = data['queue'][key]
        if slots is None:
            continue
        if not isinstance(slots, list) or len(slots) != 24:
            raise ValueError('Неповний графік')
        ranges = {'on': [], 'off': [(0, 60)], 'first-half-off': [(0, 30)], 'second-half-off': [(30, 60)]}
        intervals = []
        for hour, slot in enumerate(slots):
            if slot not in ranges:
                raise ValueError('Невідомий стан графіка')
            for start, end in ranges[slot]:
                start, end = hour * 60 + start, hour * 60 + end
                if intervals and intervals[-1][1] == start:
                    intervals[-1][1] = end
                else:
                    intervals.append([start, end, 'off'])
        days.append({'date': (date + timedelta(days=offset)).isoformat(),
                     'status': 'emergency' if offset == 0 and data['emergency'] else 'scheduled' if intervals else 'no-outages',
                     'intervals': intervals})
    if data['emergency'] and data['queue']['todaySlots'] is not None:
        days[0]['plan_available'] = True
    if data['emergency'] and not any(d['date'] == str(date) for d in days):
        days.insert(0, {'date': str(date), 'status': 'emergency', 'intervals': [], 'plan_available': False})
    return {'region': region, 'group': group, 'operator': operator, 'provider': 'firebase-power',
            'checked': checked, 'updated': data['syncedAt'], 'stale': data['stale'], 'days': days,
            'warning': 'Екстрені відключення: план може не діяти.' if data['emergency'] else ''}


def fetch_power(group, region, operator=None):
    from blackout_tracker.power.schedule import read_json
    if not region:
        raise ValueError('Для цієї території графіки поки недоступні')
    if not group:
        raise ValueError('Оберіть оператора та чергу електропостачання в налаштуваннях')
    operator = operator or default_operator(region)
    data = read_json(ENDPOINT + '?' + urlencode({'region': region, 'operator': operator, 'queue': group}))
    return parse_power(data, region, group, operator)
