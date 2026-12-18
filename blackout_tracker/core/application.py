from blackout_tracker.platform_windows.autostart import migrate_renamed_executable
"""Application startup, single-instance lock and event loop."""
from blackout_tracker.core.resources import ASSETS_DIRECTORY
from blackout_tracker.core.settings import read_settings
import sys
from pathlib import Path
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QDialog, QSystemTrayIcon, QMessageBox
from blackout_tracker.power.regions import DEFAULT_REGION, REGIONS, groups_for
from blackout_tracker.power.schedule import KYIV_TIMEZONE
from blackout_tracker.core.resources import load_app_icon
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.core.json_storage import get_data_directory
from blackout_tracker.platform_windows.single_instance import ActivationServer, request_activation
from blackout_tracker.ui.theme import APP_STYLESHEET


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('BlackoutTracker')
    from blackout_tracker.core.version import VERSION
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(load_app_icon())
    app.setStyle('Fusion')
    app.setStyleSheet(APP_STYLESHEET)
    app.setQuitOnLastWindowClosed(False)
    if len(sys.argv) == 3 and sys.argv[1] == '--preview-audio-self-test':
        from blackout_tracker.audio.diagnostics import run_audio_check
        return run_audio_check(app, sys.argv[2], preview=True)
    if len(sys.argv) == 3 and sys.argv[1] == '--modular-audio-self-test':
        from blackout_tracker.audio.diagnostics import run_audio_check
        from blackout_tracker.alerts.audio import scenario_fragments, configuration
        from blackout_tracker.audio.player import message_paths
        paths = [p for lang in ('ua', 'en', 'de') for scenario in ('air_raid_started', 'air_raid_ended')
                 for fragment in scenario_fragments(scenario, ['drones'])
                 for p in message_paths(fragment, lang, False)]
        return run_audio_check(app, sys.argv[2], paths=paths, pause_ms=configuration()['pauseBetweenFragmentsMs'])
    if len(sys.argv) == 3 and sys.argv[1] == '--air-alerts-audio-self-test':
        from blackout_tracker.audio.diagnostics import run_audio_check
        return run_audio_check(app, sys.argv[2], ('alert.air_raid', 'alert.air_raid_ended'))
    if len(sys.argv) == 3 and sys.argv[1] == '--air-alerts-self-test':
        from blackout_tracker.alerts.diagnostics import run_check
        return run_check(app, sys.argv[2])
    if len(sys.argv) == 3 and sys.argv[1] == '--audio-self-test':
        from blackout_tracker.audio.diagnostics import run_audio_check
        return run_audio_check(app, sys.argv[2])
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        # Packaging smoke check: exercise bundled Qt, zoneinfo and widgets, then exit.
        from PySide6.QtGui import QFontDatabase
        from blackout_tracker.audio.player import message_paths
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
        report = Path(sys.argv[2]).resolve()
        report.parent.mkdir(parents=True, exist_ok=True)
        from blackout_tracker.ui.main_window import MainWindow
        MainWindow.refresh = lambda self, **kwargs: None
        from blackout_tracker.services.network_monitor import NetworkMonitor
        NetworkMonitor.start = lambda self: None
        from blackout_tracker.alerts.client import AirAlertsClient
        AirAlertsClient.start = lambda self: None
        window = MainWindow(report.parent, '6.1')
        setup = window.settings_panel
        for index in range(setup.tabs.count()):
            setup.ensure_page(index)
        app.processEvents()
        window.grab().save(str(report.with_suffix('.png')))
        save_json_atomic(report, {'ok': True, 'frozen': bool(getattr(sys, 'frozen', False)),
                           'timezone': str(KYIV_TIMEZONE), 'queue': setup.queue_selector.currentText(),
                           'qt_widgets': True, 'sound_assets': all(path.exists() for language in ('ua', 'en', 'de') for ident in ('common.attention', 'power.outage_in_5_minutes', 'power.outage_in_10_minutes', 'alert.air_raid') for path in message_paths(ident, language)), 'tray_available': QSystemTrayIcon.isSystemTrayAvailable()})
        return 0
    folder = get_data_directory()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        QMessageBox.critical(None, 'BlackoutTracker', f'Не вдається створити папку даних. Для portable оберіть папку з правом запису.\n{exc}')
        return 1
    lock = QLockFile(str(folder / 'app.lock'))
    if not lock.tryLock(100):
        if '--autostart' not in sys.argv:
            request_activation(folder)
        return 0
    activation_server = ActivationServer(folder, app)
    first_run = False
    try:
        stored = read_settings(folder / 'settings.json', require_group=True)
        group = stored['group']
        backup = folder / 'settings.backup.json'
        if not backup.exists():
            try:
                save_json_atomic(backup, stored)
            except OSError:
                pass
        # normalize_settings handles shared-location migration and optional queues.
        # A location without power coverage must not reopen first-run setup.
    except (OSError, ValueError, KeyError, TypeError):
        from blackout_tracker.ui.setup_dialog import SetupDialog
        dialog = SetupDialog()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0
        preferences = dialog.values()
        group = preferences['group']
        try:
            save_json_atomic(folder / 'settings.json', preferences)
        except OSError:
            QMessageBox.warning(None, 'BlackoutTracker', 'Не вдалося зберегти налаштування. Перевірте доступ до папки data.')
            return 1
        try:
            dialog.apply_autostart()
        except OSError as exc:
            QMessageBox.warning(None, 'BlackoutTracker', f'Не вдалося змінити автозапуск.\n{exc}')
        dialog.deleteLater()
        first_run = True
    autostart_error = ''
    try:
        migrate_renamed_executable()
    except OSError as exc:
        autostart_error = f'Не вдалося оновити шлях автозапуску: {exc}'
    from blackout_tracker.ui.main_window import MainWindow
    window = MainWindow(folder, group, realtime=True)
    app.aboutToQuit.connect(window.live_updates.stop)
    activation_server.set_handler(window.reveal_compact)
    from blackout_tracker.controllers.update_controller import UpdateController
    window.updates = UpdateController(window)
    if sys.platform == 'win32':
        from blackout_tracker.platform_windows.build_exit import listen_for_build_exit
        window.build_exit = listen_for_build_exit(app, window.quit_app)
    # Only the interactive instance owns an icon, never tests or build checks.
    app.aboutToQuit.connect(window.tray.hide)
    window.tray.show()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, window.startup_audio)
    if autostart_error:
        window.settings_panel.autostart_error.setText(autostart_error)
        window.settings_panel.autostart_error.show()
    if first_run or '--autostart' not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():
        window.show()
    return app.exec()

