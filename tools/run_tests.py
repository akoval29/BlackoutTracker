"""Run from the repository root with python -m tools.run_tests."""
import faulthandler
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import unittest


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        faulthandler.dump_traceback_later(45, exit=True)

    def stopTest(self, test):
        faulthandler.cancel_dump_traceback_later()
        super().stopTest(test)


def main():
    if Path('.git').exists() and shutil.which('git'):
        missing = subprocess.check_output(
            ['git', 'ls-files', '--others', '--deleted', '--exclude-standard', '--', 'blackout_tracker'],
            text=True).splitlines()
        modules = [path for path in missing if path.endswith('.py')]
        if modules:
            raise SystemExit('Untracked or missing application modules: ' + ', '.join(modules))

    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ['BT_AIR_ALERTS_URL'] = 'https://example.test/alerts'
    failed = threading.Event()
    original, thread_original = sys.excepthook, threading.excepthook

    def unexpected(*info):
        failed.set()
        original(*info)

    sys.excepthook = unexpected
    threading.excepthook = lambda args: unexpected(args.exc_type, args.exc_value, args.exc_traceback)
    try:
        suite = unittest.defaultTestLoader.discover('tests')
        result = unittest.TextTestRunner(resultclass=TimedResult, verbosity=2).run(suite)
    finally:
        sys.excepthook, threading.excepthook = original, thread_original
    if failed.is_set():
        raise SystemExit('Unhandled exception outside unittest (Qt callback or worker)')
    return int(not result.wasSuccessful() or not result.testsRun)


if __name__ == '__main__':
    sys.exit(main())
