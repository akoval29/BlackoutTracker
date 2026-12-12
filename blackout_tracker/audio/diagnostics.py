"""Muted end-to-end MP3 check, also callable from a frozen application."""
import json
from time import perf_counter
from pathlib import Path
from PySide6.QtCore import QTimer
from blackout_tracker.audio.player import AudioPlayer, message_paths, fragment_pause_ms


def run_audio_check(app, report_path, messages=None, paths=None, pause_ms=0, preview=False):
    player = AudioPlayer(app)
    player.output.setMuted(True)
    messages = messages or ('power.outage_in_5_minutes', 'power.outage_in_10_minutes')
    paths = paths if paths is not None else [path for language in ('ua', 'en', 'de')
             for message in messages for path in message_paths(message, language)]
    if preview:
        from blackout_tracker.ui.panels.settings_panel import SettingsPanel
        from blackout_tracker.core.settings import normalize_settings
        app._notification_audio = player
        panel = SettingsPanel(normalize_settings({'audio_language': 'ua'}))
        panel.ensure_page(3)
        paths = message_paths('alert.air_raid', 'ua')
        pause_ms = fragment_pause_ms()
    result = {'expected': [str(p) for p in paths], 'started': [], 'finished': [], 'errors': [], 'activity': []}
    finished_times = []
    result['gapsMs'] = []
    def started(_path):
        if finished_times:
            result['gapsMs'].append(round((perf_counter() - finished_times[-1])*1000, 1))
    player.clip_started.connect(started)
    player.clip_finished.connect(lambda _path: finished_times.append(perf_counter()))
    player.activity_changed.connect(result['activity'].append)
    player.clip_started.connect(result['started'].append)
    player.clip_finished.connect(result['finished'].append)
    player.clip_failed.connect(lambda path, error: result['errors'].append({'path': path, 'error': error}))
    completed = False

    def finish(timed_out=False):
        nonlocal completed
        if completed:
            return
        completed = True
        result['ok'] = (not timed_out and not result['errors'] and result['finished'] == result['expected']
                        and result['activity'] == [True, False]
                        and all(gap >= pause_ms - 10 for gap in result['gapsMs']))
        result['pauseMs'] = pause_ms
        result['timedOut'] = timed_out
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        app.exit(0 if result['ok'] else 1)

    player.drained.connect(finish)
    QTimer.singleShot(90000, lambda: finish(True))
    QTimer.singleShot(0, lambda: panel.scenario_previews['air_raid_started'].click() if preview else player.enqueue(paths, pause_ms=pause_ms))
    return app.exec()
