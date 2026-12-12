"""Calculate countdowns and colors from validated schedules."""
from datetime import datetime, timedelta
from blackout_tracker.power.schedule_parser import KYIV_TIMEZONE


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


def tentative_plan(schedule):
    """Display only: keep emergency status intact for notification decisions."""
    return dict(schedule, days=[dict(day, status='scheduled') if day['status'] == 'emergency'
                                else day for day in schedule['days']])


def emergency_widget_state(schedule, now, elapsed):
    """Alternate emergency notice and tentative plan without changing source data."""
    if any(day['date'] == now.date().isoformat() and not day.get('plan_available', True)
           for day in schedule['days']):
        return 'Плановий графік недоступний', 'Екстрені', '#8190a8'
    planned = tentative_plan(schedule)
    color = widget_color(planned, now)
    if elapsed % 30 < 6:
        return 'Екстрені відключення · графік орієнтовний', 'Екстрені', color
    label, target, _ = get_schedule_state(planned, now)
    if target is None:
        return 'Екстрені відключення · наступна планова подія невідома', '—', '#8190a8'
    seconds = max(0, int(target.timestamp() - now.timestamp()))
    text = f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'
    return 'Орієнтовно · ' + label, '≈ ' + text, color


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
