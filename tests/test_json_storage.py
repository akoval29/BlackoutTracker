import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from blackout_tracker.core.json_storage import get_data_directory


class StorageTests(unittest.TestCase):
    def test_portable_uses_executable_directory_not_cwd(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / 'portable.flag').write_text('portable')
            with patch.dict(os.environ, {'BLACKOUT_DATA_DIR': ''}), patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(base / 'BlackoutTracker.exe')):
                self.assertEqual(get_data_directory(), base / 'data')

    def test_corrupt_settings_use_last_successful_save(self):
        from blackout_tracker.core.json_storage import save_json_atomic
        from blackout_tracker.core.settings import load_settings, read_settings
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            save_json_atomic(path, {'group': '6.1', 'audio_language': 'de'})
            for bad in ('{', 'null', '{"region": [], "group": "6.1"}'):
                path.write_text(bad)
                self.assertEqual(read_settings(path, require_group=True)['group'], '6.1')
                self.assertEqual(load_settings(path, '6.1')['audio_language'], 'de')

    def test_installed_uses_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'BLACKOUT_DATA_DIR': '', 'LOCALAPPDATA': directory}), patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(Path(directory) / 'BlackoutTracker.exe')):
                self.assertEqual(get_data_directory(), Path(directory) / 'BlackoutTracker')
