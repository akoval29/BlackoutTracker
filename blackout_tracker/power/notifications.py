"""Deduplication and dismissal of upcoming outage notifications."""
from blackout_tracker.power.schedule import is_schedule_fresh, get_schedule_state


class AlertState:
    """One sound per selected threshold per outage per session; click dismissal survives polling."""
    def __init__(self):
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


class ScheduleSounds:
    """Track real clock crossings, not schedule edits or delayed wake-ups."""
    def __init__(self):
        self.previous = None
        self.notified = {}
        self.unavailable = False

    def evaluate(self, schedule, now):
        messages = []
        day = next((d for d in (schedule or {}).get('days', [])
                    if d['date'] == now.date().isoformat()), None)
        usable = bool(schedule and is_schedule_fresh(schedule, now)
                      and day and day['status'] != 'unknown')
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
        identity = (schedule['region'], schedule['group'])
        # The same interval data must be present on both sides of a boundary.
        fingerprint = tuple((d['date'], d['status'], tuple(tuple(i) for i in d.get('intervals', [])))
                            for d in schedule['days'])
        previous = self.previous
        self.previous = (now, identity, fingerprint, label, target)
        candidates = []
        if label == 'До відновлення за графіком' and target:
            if 0 < (target - now).total_seconds() <= 300:
                candidates.append(('power.scheduled_restore_in_5_minutes', target))
        if previous:
            before, old_identity, old_fingerprint, old_label, boundary = previous
            if (identity == old_identity and fingerprint == old_fingerprint and boundary
                    and 0 <= (now - before).total_seconds() <= 90
                    and before < boundary <= now):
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
