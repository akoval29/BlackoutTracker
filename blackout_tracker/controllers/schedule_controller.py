"""Main window schedule actions and state transitions."""
import json
import time
from datetime import datetime
from blackout_tracker.power.regions import DEFAULT_REGION
from blackout_tracker.power.schedule import KYIV_TIMEZONE, get_schedule_state, is_schedule_fresh
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.power.schedule_worker import ScheduleFetchWorker
from blackout_tracker.core.refresh_policy import SCHEDULE_REFRESH_MINUTES, SCHEDULE_REQUEST_COOLDOWN_SECONDS


class ScheduleController:
    def power_cache_name(self):
        import hashlib
        identity = repr((self.region, self.preferences.get('operator'), self.group)).encode('utf-8')
        return 'power-' + hashlib.sha256(identity).hexdigest()[:24] + '.json'

    def load_cache(self):
        self.schedule = None
        self.settings_panel.set_last_update('schedule', None)
        try:
            path = self.folder / self.power_cache_name()
            cached = json.loads(path.read_text(encoding='utf-8'))
            if cached['group'] == self.group and cached.get('region', DEFAULT_REGION) == self.region and cached.get('provider') == 'firebase-power' and cached.get('operator') == self.preferences.get('operator'):
                get_schedule_state(cached, datetime.now(KYIV_TIMEZONE))
                is_schedule_fresh(cached, datetime.now(KYIV_TIMEZONE))
                self.schedule = cached
                self.settings_panel.set_last_update('schedule', cached.get('checked'))
                self.offline = True
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def refresh_automatically(self):
        if self.preferences.get('auto_schedule_updates', True):
            self.refresh(automatic=True)

    def refresh(self, *, automatic=False):
        if self.schedule_worker is not None or (not automatic and time.monotonic() < self.schedule_next_request_at):
            return
        if not automatic:
            self.schedule_next_request_at = time.monotonic() + SCHEDULE_REQUEST_COOLDOWN_SECONDS
        self.refresh_button.setEnabled(False)
        self.settings_panel.set_refresh_status('loading')
        self.schedule_worker = ScheduleFetchWorker(self.group, self.region, self.preferences.get('operator'))
        self.schedule_worker.ready.connect(self.received)
        self.schedule_worker.failed.connect(self.failed)
        self.schedule_worker.finished.connect(self.finished)
        self.schedule_worker.start()
        self.update_refresh_controls()

    def received(self, schedule):
        if (schedule.get('region', DEFAULT_REGION), schedule['group'], schedule.get('operator')) != (self.region, self.group, self.preferences.get('operator')):
            return
        events = self.event_journal.observe(schedule, datetime.now(KYIV_TIMEZONE), self.schedule)
        self.journal_panel.refresh(self.event_journal)
        self.event_toast.enqueue(events)
        self.schedule, self.offline = schedule, False
        self.settings_panel.set_last_update('schedule', schedule.get('checked'))
        self.schedule_checked = True
        if is_schedule_fresh(schedule, datetime.now(KYIV_TIMEZONE)) and any(
                event['title'] == 'Змінено графік' for event in events):
            self.play_notification('power.schedule_changed')
        self.settings_panel.set_refresh_status('success')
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
        self.settings_panel.set_refresh_status('error')
        retry = (f'Повторимо через {SCHEDULE_REFRESH_MINUTES} хв.' if self.preferences.get('auto_schedule_updates', True)
                 else 'Автооновлення вимкнено. Спробуйте оновити вручну.')
        self.warning.setText('Немає оновлення. Показано збережений графік.' if self.schedule else f'Джерела недоступні. {retry}')
        self.warning.setToolTip(message)
        self.tick()

    def finished(self):
        old_selection = (self.schedule_worker.region, self.schedule_worker.group, self.schedule_worker.operator)
        self.schedule_worker.deleteLater()
        self.schedule_worker = None
        self.update_refresh_controls()
        if self.quitting:
            self.quit_app()
        elif old_selection != (self.region, self.group, self.preferences.get('operator')):
            self.refresh_automatically()
