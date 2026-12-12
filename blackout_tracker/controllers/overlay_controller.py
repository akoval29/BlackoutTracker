"""Main window overlay actions and state transitions."""
from blackout_tracker.core.json_storage import save_json_atomic


class OverlayController:
    def audio_activity_changed(self, active):
        if self.quitting:
            return
        self.audio_active = active
        self.overlay.set_audio_active(active)
        # Audio previews may temporarily reveal the widget without changing preferences.
        self.tick()

    def sync_widget_button(self):
        visible = self.overlay.isVisible() or self.taskbar_timer.enabled
        self.widget_button.setText('Віджет: вкл' if visible else 'Віджет: викл')
        self.widget_button.setToolTip('Приховати віджет' if visible else 'Показати віджет')
        self.settings_panel.widget_toggle.setChecked(visible)
        self.settings_panel.widget_toggle.setToolTip('Приховати віджет' if visible else 'Показати віджет')

    def save_overlay_coordinates(self, x, y):
        if self.set_overlay_enabled(True, overlay_coordinates=[x, y]):
            self.overlay.last_position = (self.preferences['overlay_position'], (x, y))
            self.settings_panel.load_overlay_position(self.preferences)

    def select_overlay_preset(self):
        if self.set_overlay_enabled(True, overlay_coordinates=None):
            self.alerts.dismissed = None
            self.tick()

    def set_overlay_enabled(self, enabled, **changes):
        updated = dict(self.preferences, overlay_enabled=enabled, **changes)
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError as exc:
            self.settings_panel.error.setText(f'Не вдалося зберегти: {exc}')
            self.settings_panel.error.show()
            return False
        self.preferences = updated
        self.widget_manually_enabled = enabled
        return True

    def dismiss_overlay(self):
        if not self.set_overlay_enabled(False):
            self.tick()
            return
        self.alerts.dismiss()
        self.taskbar_timer.present(self.countdown.text(), self.taskbar_timer.last_color or '#5ee0af', False)
        self.overlay.hide()
        self.sync_widget_button()

    def show_overlay(self):
        if not self.set_overlay_enabled(True):
            return
        self.alerts.dismissed = None
        self.tick()

    def toggle_overlay(self):
        if self.overlay.isVisible() or self.taskbar_timer.enabled:
            self.overlay.hide()
            self.dismiss_overlay()
        else:
            self.show_overlay()
