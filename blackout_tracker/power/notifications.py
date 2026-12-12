"""Deduplication and dismissal of upcoming outage notifications."""
from datetime import timedelta
from blackout_tracker.power.schedule import is_schedule_fresh, get_schedule_state, parse_timestamp
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES, SCHEDULE_RESPONSE_GRACE_SECONDS


class AlertState:
    """One sound per selected threshold per outage per session; click dismissal survives polling."""
    def __init__(self):
        self.confirm_by = None
        self.notified = {}
        self.dismissed = None
        self.key = None

    def dismiss(self):
        self.dismissed = self.key

    def evaluate(self, schedule, now, group, always=False, notify_minutes=(5,)):
        label, target, color = get_schedule_state(schedule, now)
        self.key = (group, target.isoformat() if target else None)
        self.notified = {k: v for k, v in self.notified.items() if v > now.timestamp() - 86400}
        imminent = (bool(schedule) and is_schedule_fresh(schedule, now)
                    and label == 'До відключення за графіком' and target is not None
                    and 0 < target.timestamp() - now.timestamp() <= 300)
        sound = None
        if (schedule and is_schedule_fresh(schedule, now) and target is not None
                and label == 'До відключення за графіком'):
            remaining = target.timestamp() - now.timestamp()
            # Never announce "10 minutes" when only five (or fewer) remain.
            for minutes, lower in ((10, 300), (5, 0)):
                notification_key = (self.key, minutes)
                if (minutes in notify_minutes and lower < remaining <= minutes * 60
                        and notification_key not in self.notified):
                    self.notified[notification_key] = target.timestamp()
                    sound = minutes
                    break
        visible = (always or imminent) and self.dismissed != self.key
        return visible, sound


def boundary_interval(schedule, label, target):
    # Only the outage touching this transition matters. A midnight end belongs
    # to the preceding day's 24:00 slot, a midnight start to the next day's 00:00.
    if not target or label not in ('До відключення за графіком', 'До відновлення за графіком'):
        return None
    ending = label == 'До відновлення за графіком'
    date = target.date()
    minute = target.hour * 60 + target.minute
    if ending and minute == 0:
        date -= timedelta(days=1)
        minute = 1440
    for day in schedule['days']:
        if day['date'] == date.isoformat() and day['status'] == 'scheduled':
            for start, end, kind in day['intervals']:
                if kind == 'off' and (end if ending else start) == minute:
                    return (start, end)
    return None


def confirms_boundary(schedule, label, target, interval):
    if boundary_interval(schedule, label, target) == interval:
        return True
    # At midnight the new response can omit yesterday. The previous snapshot
    # already confirmed the 24:00 end. Check that today's first slot is still on.
    if label != 'До відновлення за графіком' or target.hour or target.minute:
        return False
    days = {day['date']: day for day in schedule['days']}
    if (target.date() - timedelta(days=1)).isoformat() in days:
        return False
    today = days.get(target.date().isoformat())
    return bool(today and today['status'] in ('scheduled', 'no-outages')
                and not any(start == 0 for start, _, _ in today['intervals']))


class ScheduleSounds:
    """Track real clock crossings, not schedule edits or delayed wake-ups."""
    def __init__(self):
        self.previous = None
        self.confirm_by = None
        self.notified = {}
        self.unavailable = False

    def evaluate(self, schedule, now):
        messages = []
        day = next((d for d in (schedule or {}).get('days', [])
                    if d['date'] == now.date().isoformat()), None)
        usable = is_schedule_fresh(schedule, now)
        if self.confirm_by is not None and now.timestamp() > self.confirm_by:
            self.previous = None
        # Keep the last confirmed boundary briefly, but never announce from expired data.
        if (not usable and self.previous and day and day['status'] in ('scheduled', 'no-outages')
                and schedule.get('provider') == 'firebase-power' and not schedule['stale']):
            overdue = (now - parse_timestamp(schedule['checked'])).total_seconds() - SCHEDULE_REFRESH_MINUTES * 60
            if 0 < overdue <= SCHEDULE_RESPONSE_GRACE_SECONDS:
                self.confirm_by = now.timestamp() + SCHEDULE_RESPONSE_GRACE_SECONDS - overdue
                return []
        self.confirm_by = None
        unavailable = not usable
        if unavailable and not self.unavailable:
            messages.append('power.schedule_unavailable')
        self.unavailable = unavailable
        self.notified = {key: stamp for key, stamp in self.notified.items()
                         if stamp > now.timestamp() - 86400}
        label, target, _ = get_schedule_state(schedule, now)
        if not usable or day['status'] == 'emergency':
            self.previous = None
            return messages
        identity = (schedule['region'], schedule.get('operator'), schedule['group'])
        previous = self.previous
        self.previous = (now, identity, boundary_interval(schedule, label, target), label, target)
        candidates = []
        if label == 'До відновлення за графіком' and target:
            if 0 < (target - now).total_seconds() <= 300:
                candidates.append(('power.scheduled_restore_in_5_minutes', target))
        if previous:
            before, old_identity, interval, old_label, boundary = previous
            if (identity == old_identity and interval and boundary
                    and 0 <= (now - before).total_seconds() <= 90
                    and before < boundary <= now
                    and confirms_boundary(schedule, old_label, boundary, interval)):
                if old_label == 'До відключення за графіком' and label in (
                        'До відновлення за графіком',
                        'Відключення за графіком; час відновлення невідомий',
                        'Відключення; далі можливі обмеження'):
                    candidates.append(('power.scheduled_outage_start', boundary))
                elif old_label == 'До відновлення за графіком' and label in (
                        'До відключення за графіком', 'До можливого відключення',
                        'У відомому графіку більше немає відключень'):
                    candidates.append(('power.scheduled_outage_end', boundary))
        for message, boundary in candidates:
            key = (identity, message, boundary.isoformat())
            if key not in self.notified:
                self.notified[key] = boundary.timestamp()
                messages.append(message)
        return messages
