"""Main window settings actions and state transitions."""
from blackout_tracker.audio.events import mode_message
from PySide6.QtCore import Qt
from blackout_tracker.power.notifications import AlertState, ScheduleSounds
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.audio.player import play_message


class SettingsController:
    def apply_settings(self, updated):
        previous_preferences = self.preferences
        updated = dict(updated)
        updated['network_monitor_enabled'] = self.preferences.get('network_monitor_enabled', True)
        updated['network_check_seconds'] = self.preferences.get('network_check_seconds', 60)
        updated['overlay_enabled'] = self.preferences['overlay_enabled']
        updated['overlay_coordinates'] = self.preferences.get('overlay_coordinates')
        if updated['overlay_position'] != self.preferences['overlay_position']:
            updated['overlay_enabled'] = True
            updated['overlay_coordinates'] = None
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError as exc:
            self.overlay.set_opacity_percent(self.preferences['overlay_opacity'])
            self.audio_player.set_volume_percent(self.preferences.get('audio_volume', 100))
            self.settings_panel.error.setText(f'Не вдалося зберегти: {exc}')
            self.settings_panel.error.show()
            return
        if updated['overlay_position'] != self.preferences['overlay_position']:
            self.widget_manually_enabled = True
            self.alerts.dismissed = None
        group_changed = (updated['region'], updated['group'], updated.get('operator')) != (self.region, self.group, self.preferences.get('operator'))
        self.settings_panel.error.clear()
        self.settings_panel.error.hide()
        if updated['overlay_topmost'] != self.preferences['overlay_topmost']:
            self.overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, updated['overlay_topmost'])
        self.preferences = updated
        if group_changed or not updated.get('auto_schedule_updates', True):
            self.connectivity.reset('schedule')
        if (updated.get('alert_location_uid') != previous_preferences.get('alert_location_uid')
                or not updated.get('auto_alert_updates', True)):
            self.connectivity.reset('alerts')
        self.overlay.set_opacity_percent(updated.get('overlay_opacity', 100))
        self.audio_player.set_volume_percent(updated.get('audio_volume', 100))
        self.audio_player.intro_id = updated.get('audio_intro', 'pop')
        self.group = updated['group']
        self.event_toast.configure(updated)
        if not updated.get('auto_alert_updates', True):
            self.air_client.timer.stop()
            self.air_client.watchdog.stop()
        self.air_client.select(updated.get('alert_location_uid'))
        self.update_air_alerts()
        if updated['audio_language'] == 'none':
            self.audio_player.stop()
        confirmation = mode_message(previous_preferences, updated)
        if confirmation:
            play_message(*confirmation, enabled_fragments=updated.get('audio_fragments'))
        self.region = updated['region']
        if updated.get('auto_schedule_updates', True):
            if not self.poll_timer.isActive():
                self.poll_timer.start()
        else:
            self.poll_timer.stop()
        if group_changed:
            self.alerts = AlertState()
            self.schedule_sounds = ScheduleSounds()
            self.schedule_checked = False
            self.overlay.dismissed.disconnect()
            self.overlay.dismissed.connect(self.dismiss_overlay)
            self.offline = False
            self.warning.clear()
            self.load_cache()
        self.tick()
        if self.live_updates:
            self.live_updates.configure()
        if updated.get('auto_alert_updates', True) and not self.air_client.timer.isActive():
            self.air_client.start()
        if group_changed or (updated.get('auto_schedule_updates', True) and not previous_preferences.get('auto_schedule_updates', True)):
            if not self.live_updates or 'p' not in self.live_updates.enabled:
                self.refresh_automatically()
