"""Exercise the actual PowerShell deletion policy against isolated build trees."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'tools/clean_portable_build.ps1'
POWERSHELL = shutil.which('powershell') if os.name == 'nt' else None


@unittest.skipUnless(POWERSHELL, 'Windows PowerShell required')
class BuildCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.put('dist/BlackoutTracker/Blackout tracker.exe', b'application')
        self.put('dist/BlackoutTracker-1.6.0-win-x64.zip', b'latest')

    def put(self, relative, content=b'keep me'):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def clean(self):
        return subprocess.run(
            [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
             str(SCRIPT), '-ProjectRoot', str(self.root), '-Version', '1.6.0'],
            capture_output=True, timeout=30,
        )

    def test_removes_owned_outputs_and_preserves_data_and_development_files(self):
        kept = [
            self.root / 'dist/BlackoutTracker/Blackout tracker.exe',
            self.root / 'dist/BlackoutTracker-1.6.0-win-x64.zip',
            self.put('dist/BlackoutTracker/data/settings.json'),
            self.put('dist/BlackoutTracker/data/events.json'),
            self.put('dist/unrelated.zip'),
            self.put('build/preserved-data/settings.json'),
            self.put('build/custom-tool.py'),
            self.put('.venv/Lib/dependency.py'),
            self.put('blackout_tracker/core/application.py'),
        ]
        removed = [self.put(name) for name in (
            'dist/BlackoutTracker-1.5.0-win-x64.zip',
            'dist/BlackoutTracker-win-x64.zip',
            'build/portable-staging/BlackoutTracker/app.exe',
            'build/BlackoutTracker/cache.bin',
            'build/updater-dist/Updater.exe',
            'build/updater-work/cache.bin',
            'build/BlackoutTracker.spec',
            'build/Updater.spec',
            'dist/BlackoutTracker/.blackout-update-done/success',
            'dist/BlackoutTracker/.blackout-update-done/backup/old.exe',
        )]
        before = {p: p.read_bytes() for p in kept}
        result = self.clean()
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertTrue(all(not p.exists() for p in removed))
        self.assertEqual(self.clean().returncode, 0)  # Repeated cleanup is safe.

    def test_incomplete_backups_and_unexpected_data_are_preserved(self):
        kept = [self.put(name) for name in (
            'dist/BlackoutTracker/.blackout-update-failed/backup/old.exe',
            'dist/BlackoutTracker/.blackout-update-done/success',
            'dist/BlackoutTracker/.blackout-update-done/data/events.json',
            'build/portable-staging/BlackoutTracker/settings.json',
        )]
        result = self.clean()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(all(p.exists() for p in kept))

    def test_missing_current_archive_prevents_all_deletion(self):
        (self.root / 'dist/BlackoutTracker-1.6.0-win-x64.zip').unlink()
        old = self.put('dist/BlackoutTracker-1.5.0-win-x64.zip')
        staging = self.put('build/portable-staging/app.exe')
        self.assertNotEqual(self.clean().returncode, 0)
        self.assertTrue(old.exists())
        self.assertTrue(staging.exists())

    def test_junction_cannot_redirect_cleanup_outside_build(self):
        protected = self.put('protected/important.txt')
        junction = self.root / 'build/portable-staging'
        junction.parent.mkdir()
        # Pass paths as environment values, never interpolate them as shell code.
        env = dict(os.environ, CLEANUP_TEST_LINK=str(junction),
                   CLEANUP_TEST_TARGET=str(protected.parent))
        result = subprocess.run(
            [POWERSHELL, '-NoProfile', '-Command',
             'New-Item -ItemType Junction -Path $env:CLEANUP_TEST_LINK '
             '-Target $env:CLEANUP_TEST_TARGET -ErrorAction Stop | Out-Null'],
            env=env, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            self.assertNotEqual(self.clean().returncode, 0)
            self.assertEqual(protected.read_bytes(), b'keep me')
        finally:
            # Remove the junction itself, never recursively traverse its target.
            junction.rmdir()


if __name__ == '__main__':
    unittest.main()
