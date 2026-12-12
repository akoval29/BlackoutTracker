"""Validated schedule adapters. All dates and boundaries use Europe/Kyiv."""
import json
import re
from typing import NamedTuple
from datetime import datetime
from urllib.request import Request, urlopen
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES
from blackout_tracker.core.version import VERSION
from blackout_tracker.power.regions import DEFAULT_REGION, REGIONS, groups_for

from blackout_tracker.power.schedule_parser import (KYIV_TIMEZONE, parse_timestamp, parse_monitor_response,
    parse_schedule_response, format_time, MONITOR_REGIONS)
from blackout_tracker.power.schedule_state import (widget_color, tentative_plan, emergency_widget_state,
    outage_color, get_schedule_state)
SCHEDULE_URL = 'https://raw.githubusercontent.com/Baskerville42/outage-data-ua/main/data/kyiv-region.json'
MONITOR_ROOT = 'https://raw.githubusercontent.com/chaichuk/UA-power-outages-monitor/'
MONITOR_COMMITS = 'https://api.github.com/repos/chaichuk/UA-power-outages-monitor/commits?path=artifacts/last-message.json&per_page=1'


def fetch_monitor(group, region):
    commit = read_json(MONITOR_COMMITS)[0]
    sha = commit['sha']
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Некоректний знімок')
    published = commit['commit']['committer']['date']
    data = read_json(MONITOR_ROOT + sha + '/artifacts/last-message.json')
    return parse_monitor_response(data, group, region, published, datetime.now(KYIV_TIMEZONE))


def read_json(url):
    request = Request(url, headers={'User-Agent': f'BlackoutTracker/{VERSION}', 'Accept': 'application/json'})
    with urlopen(request, timeout=15) as response:
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise ValueError('Завелика відповідь сервера')
        return json.loads(body)


def is_schedule_fresh(schedule, now):
    if not schedule or schedule.get('stale') or not any(
            d['date'] == now.date().isoformat() and d['status'] != 'unknown' for d in schedule.get('days', ())):
        return False
    age = (now - parse_timestamp(schedule['checked'])).total_seconds()
    source_fresh = schedule.get('provider') != 'ua-monitor' or -300 <= (now - parse_timestamp(schedule['updated'])).total_seconds() <= 21600
    max_age = SCHEDULE_REFRESH_MINUTES * 60 if schedule.get('provider') == 'firebase-power' else 1800
    return -300 <= age <= max_age and source_fresh


class CountdownState(NamedTuple):
    label: str
    target: datetime | None
    color: str
    countdown: str
    emergency: bool
    stale: bool


def countdown_state(schedule, now, offline=False):
    """Use tentative intervals for display only. Notifications always use the original schedule."""
    today = next((d for d in (schedule or {}).get('days', ()) if d['date'] == now.date().isoformat()), None)
    emergency = bool(today and today['status'] == 'emergency')
    plan = tentative_plan(schedule) if emergency else schedule
    label, target, color = get_schedule_state(plan, now)
    if emergency and (not target or not today.get('plan_available', True)):
        label, target, color = 'Наступна планова подія невідома', None, '#8190a8'
    if target is not None:
        color = widget_color(plan, now)
    stale = bool(schedule) and not is_schedule_fresh(schedule, now)
    if stale or offline:
        color = '#8190a8'
        label = 'Збережений графік · ' + label
    if target:
        seconds = max(0, int(target.timestamp() - now.timestamp()))
        prefix = '≈ ' if emergency else ''
        countdown = f'{prefix}{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'
    else:
        countdown = '—' if emergency else '∞'
    return CountdownState(label, target, color, countdown, emergency, stale)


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


def fetch_schedule(group, region=DEFAULT_REGION, operator=None):
    from blackout_tracker.power.client import fetch_power
    try:
        return fetch_power(group, region, operator)
    except ValueError:
        raise
    except Exception:
        raise ValueError('Не вдалося отримати графік. Спробуйте оновити пізніше.') from None
