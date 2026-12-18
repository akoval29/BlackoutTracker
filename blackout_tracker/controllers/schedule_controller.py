"""Main window schedule actions and state transitions."""
import json
import time
from blackout_tracker.power.schedule_parser import valid_day, parse_timestamp
from blackout_tracker.audio.player import play_warning
from blackout_tracker.services.text_notifications import message_toast
from datetime import datetime
from blackout_tracker.power.regions import DEFAULT_REGION
from blackout_tracker.power.schedule import KYIV_TIMEZONE, is_schedule_fresh
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.power.schedule_worker import ScheduleFetchWorker
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES, SCHEDULE_REQUEST_COOLDOWN_SECONDS


class ScheduleController:
    def power_cache_name(self):
        import hashlib
        identity = repr((self.region, self.preferences.get('operator'), self.group)).encode('utf-8')
        return 'power-' + hashlib.sha256(identity).hexdigest()[:24] + '.json'

    def load_cache(self):
        if self.schedule_worker is None:
            self.refresh_button.finish()
        self.schedule = None
        self.settings_panel.set_last_update('schedule', None)
        try:
            path = self.folder / self.power_cache_name()
            cached = json.loads(path.read_text(encoding='utf-8'))
            if cached['group'] == self.group and cached.get('region', DEFAULT_REGION) == self.region and cached.get('provider') == 'firebase-power' and cached.get('operator') == self.preferences.get('operator'):
                if (not isinstance(cached['days'], list) or not all(map(valid_day, cached['days']))
                        or type(cached['stale']) is not bool):
                    return
                now = datetime.now(KYIV_TIMEZONE)
                if (parse_timestamp(cached['checked']) - now).total_seconds() > 300:
                    return
                if (parse_timestamp(cached['updated']) - now).total_seconds() > 300:
                    return
                for day in cached['days']:
                    if day['status'] == 'emergency' and not day['intervals']:
                        day.setdefault('plan_available', False)
                self.schedule = cached
                self.settings_panel.set_last_update('schedule', cached.get('checked'))
                self.offline = True
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            pass

    def evaluate_schedule_notifications(self, now):
        if self.schedule_checked:
            for message in self.schedule_sounds.evaluate(self.schedule, now):
                if message == 'power.schedule_unavailable':
                    self.connectivity.result('schedule', False, message)
                    continue
                self.play_notification(message)
                self.event_toast.enqueue(message_toast(message, f'Черга {self.group}'))
            _, threshold = self.text_outage_alerts.evaluate(
                self.schedule, now, (self.region, self.preferences.get('operator'), self.group), notify_minutes=(5,))
            if threshold:
                self.event_toast.enqueue([{'toast_kind': 'outage_5',
                    'title': 'До відключення за графіком залишилося до 5 хвилин',
                    'description': f'Черга {self.group}. Збережіть роботу та підготуйтеся до планового відключення.'}])
        notify_minutes = tuple(minutes for minutes in (5, 10) if self.preferences[f'notify_{minutes}_minutes'])
        visible, sound = self.alerts.evaluate(self.schedule, now, self.group, self.widget_manually_enabled, notify_minutes)
        if sound is not None:
            play_warning(sound, self.preferences['audio_language'], enabled_fragments=self.preferences.get('audio_fragments'))
        return visible

    def refresh_automatically(self):
        if self.live_updates and self.live_updates.power_current():
            return
        if self.preferences.get('auto_schedule_updates', True):
            self.refresh(automatic=True)

    def refresh(self, *, automatic=False):
        if self.schedule_worker is not None or (not automatic and time.monotonic() < self.schedule_next_request_at):
            return
        if not automatic:
            self.schedule_next_request_at = time.monotonic() + SCHEDULE_REQUEST_COOLDOWN_SECONDS
        self.refresh_button.begin(not automatic)
        self.schedule_result = None
        self.schedule_worker = ScheduleFetchWorker(self.group, self.region, self.preferences.get('operator'))
        self.schedule_worker.ready.connect(self.received)
        self.schedule_worker.failed.connect(self.failed)
        self.schedule_worker.finished.connect(self.finished)
        self.schedule_worker.start()
        self.update_refresh_controls()

    def received(self, schedule):
        if (schedule.get('region', DEFAULT_REGION), schedule['group'], schedule.get('operator')) != (self.region, self.group, self.preferences.get('operator')):
            return
        now = datetime.now(KYIV_TIMEZONE)
        if not is_schedule_fresh(schedule, now):
            self.failed('Джерело не повернуло актуального графіка на сьогодні.')
            return
        if self.schedule and any(parse_timestamp(schedule[field]) < parse_timestamp(self.schedule[field])
                                 for field in ('checked', 'updated')):
            self.failed('Отримано старішу версію графіка.')
            return
        events = self.event_journal.observe(schedule, now, self.schedule)
        self.journal_panel.refresh(self.event_journal)
        self.event_toast.enqueue(events)
        self.schedule, self.offline = schedule, False
        self.settings_panel.set_last_update('schedule', schedule.get('checked'))
        self.schedule_checked = True
        self.schedule_result = True
        self.connectivity.result('schedule', True)
        if any(event['title'] == 'Змінено графік' for event in events):
            self.connectivity.notify_schedule_change()
        warning = schedule.get('warning', '')
        # The timer and chart already carry the emergency notice.
        if warning in ('Екстрені відключення: план може не діяти.',
                       'У регіоні повідомлено про екстрені відключення. План може не діяти.'):
            warning = ''
        self.warning.setText(warning)
        self.warning.setToolTip('')
        try:
            save_json_atomic(self.folder / self.power_cache_name(), schedule)
        except OSError:
            self.warning.setText('Графік отримано, але не вдалося зберегти локальну копію.')
        self.tick()

    def failed(self, message):
        if self.schedule_worker is not None and (self.schedule_worker.region, self.schedule_worker.group, self.schedule_worker.operator) != (self.region, self.group, self.preferences.get('operator')):
            return
        self.offline = True
        self.schedule_checked = True
        self.schedule_result = False
        self.connectivity.result('schedule', False, 'power.schedule_fetch_failed')
        retry = (f'Повторимо через {SCHEDULE_REFRESH_MINUTES} хв.' if self.preferences.get('auto_schedule_updates', True)
                 else 'Автооновлення вимкнено. Спробуйте оновити вручну.')
        self.warning.setText('Не вдалося оновити графік. Показано збережену копію.' if self.schedule
                             else f'Не вдалося отримати графік відключень. {retry}')
        self.warning.setToolTip(message)
        self.tick()

    def finished(self):
        old_selection = (self.schedule_worker.region, self.schedule_worker.group, self.schedule_worker.operator)
        self.schedule_worker.deleteLater()
        self.schedule_worker = None
        self.refresh_button.finish(self.schedule_result)
        self.update_refresh_controls()
        if self.quitting:
            self.quit_app()
        elif old_selection != (self.region, self.group, self.preferences.get('operator')):
            self.refresh_automatically()
        elif self.live_updates:
            self.live_updates.consume()
