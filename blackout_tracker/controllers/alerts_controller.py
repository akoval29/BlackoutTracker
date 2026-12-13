"""Main window alerts actions and state transitions."""
from blackout_tracker.services.text_notifications import message_toast
from blackout_tracker.alerts.state import display_state
from blackout_tracker.alerts.locations import LOCATIONS
from datetime import datetime
from blackout_tracker.core.settings import SOUND_MESSAGES
from blackout_tracker.power.schedule import KYIV_TIMEZONE


class AlertsController:
    def mark_alert_connection_lost(self):
        self._lost_alert_snapshot = (self.air_state.uid, self.air_state.last_time)
        self.overlay.air_indicator.set_offline(True)

    def receive_air_alerts(self, payload):
        self.air_payload = payload
        self.update_air_alerts(from_server=True)
        success = self.air_service_status in ('active', 'clear', 'partial')
        self.settings_panel.alert_update_button.finish(success if self.air_client.attempt_completed else None)
        self.update_refresh_controls()

    def update_air_alerts(self, *, from_server=False):
        if self.air_state.uid != self.preferences.get('alert_location_uid'):
            self.settings_panel.set_last_update('alerts', None)
        self.air_state.select(self.preferences.get('alert_location_uid'))
        state = self.air_state.evaluate(self.air_payload)
        if state['status'] in ('active', 'clear', 'partial') and state.get('updated'):
            # A timer tick or a repeated snapshot cannot establish recovery.
            if from_server and self.overlay.air_indicator.offline:
                uid, fetched = self._lost_alert_snapshot
                if uid != self.air_state.uid or fetched is None or self.air_state.last_time > fetched:
                    self.overlay.air_indicator.set_offline(False)
            self.settings_panel.set_last_update('alerts', state['updated'])
        displayed = display_state(state, self.preferences.get('auto_alert_updates', True),
                                  confirmed=self.air_state.confirmed)
        self.air_service_status = state['status'] if state['status'] == 'unavailable' else displayed['status']
        if state['status'] != 'unselected' and not self.air_client.endpoint and self.air_payload is None:
            displayed['text'] = 'Сервер тривог ще не підключено'
        text = displayed['text']
        if displayed.get('updated'):
            checked = datetime.fromisoformat(displayed['updated'].replace('Z', '+00:00')).astimezone(KYIV_TIMEZONE)
            text += '\nОстаннє успішне оновлення: ' + checked.strftime('%d.%m %H:%M:%S · Київ')
        if state.get('started_at'):
            started = datetime.fromisoformat(state['started_at'].replace('Z', '+00:00')).astimezone(KYIV_TIMEZONE)
            text += '\nПочаток: ' + started.strftime('%d.%m %H:%M')
        if displayed['status'] in ('stale', 'unavailable', 'paused') and self.air_state.active:
            text += '\nОстанній підтверджений стан: тривога. Відбій не підтверджено.'
        color = '#ffbd78' if state['status'] in ('active', 'partial', 'stale', 'unavailable') else '#c0ccdc'
        location = LOCATIONS.get(self.preferences.get('alert_location_uid'), {}).get('name', '')
        threats = self.threat_changes.evaluate(state, self.preferences.get('alert_location_uid'), location)
        if threats:
            self.event_toast.enqueue(threats)
        view = (displayed['status'], self.preferences.get('alert_location_uid'), state.get('event'),
                self.air_state.active, displayed.get('updated'), location, text)
        if view != getattr(self, '_compact_view', None):
            self._compact_view = view
            self.compact_air_alert.present(
                displayed['status'], scope=self.preferences.get('alert_location_uid'),
                event=state.get('event'), last_active=self.air_state.active, updated=displayed.get('updated'),
                previous=displayed.get('previous'),
                details=f'{location}\n{text}' if location else text)
            self.overlay.air_indicator.present(
                displayed.get('previous') or displayed['status'], self.compact_air_alert.widget_hint(location),
                last_active=self.air_state.active, event=state.get('event'))
        self.settings_panel.present_alert(displayed['status'], location, text, color)
        events = self.event_journal.observe_air(state, self.preferences.get('alert_location_uid'), datetime.now(KYIV_TIMEZONE))
        if events or self.event_journal.error:
            self.journal_panel.refresh(self.event_journal)
        if state['event']:
            title = 'Відбій повітряної тривоги' if state['event'] == 'all_clear' else state['text']
            self.event_toast.enqueue([{'toast_kind': state['event'], 'title': title, 'description': location + '\n' + text}])
        self.air_audio.update(state, self.preferences.get('alert_location_uid'), self.preferences)
        from blackout_tracker.audio.player import message_paths, fragment_pause_ms
        monitor = self.air_data_sounds
        before = (monitor.uid, monitor.mode)
        message = monitor.evaluate(state, self.preferences.get('alert_location_uid'), self.preferences.get('auto_alert_updates', True))
        if message:
            self.event_toast.enqueue(message_toast(message, location))
        scope = (monitor.uid, monitor.mode)
        if scope != before:
            self.audio_player.cancel_tag('air-data')
        key = next((k for k, v in SOUND_MESSAGES.items() if v == message), None)
        if message and self.preferences.get(key, False) and self.preferences['audio_language'] != 'none':
            language = self.preferences['audio_language']
            self.audio_player.enqueue(message_paths(message, language, enabled_fragments=self.preferences.get('audio_fragments')),
                                      tag='air-data', pause_ms=fragment_pause_ms(), with_intro=True, language=language,
                                      guard=lambda: (monitor.uid, monitor.mode) == scope and self.preferences.get(key, False)
                                      and self.preferences['audio_language'] == language)
