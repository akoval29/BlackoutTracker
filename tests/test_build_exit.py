import os
import sys
import unittest
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtNetwork import QLocalSocket
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from blackout_tracker.platform_windows.build_exit import listen_for_build_exit


@unittest.skipUnless(sys.platform == 'win32', 'Windows named pipes')
class BuildExitTests(unittest.TestCase):
    def test_only_complete_shutdown_command_exits_once(self):
        app = QApplication.instance() or QApplication([])
        quit_app = Mock()
        server = listen_for_build_exit(app, quit_app)
        self.addCleanup(server.deleteLater)
        self.addCleanup(server.close)
        for message in (b'other', b'quit\n'):
            client = QLocalSocket()
            client.connectToServer(f'BlackoutTracker.BuildExit.{os.getpid()}')
            self.assertTrue(client.waitForConnected(1000))
            client.write(message[:2])
            client.flush()
            QTest.qWait(30)
            quit_app.assert_not_called()
            client.write(message[2:])
            client.flush()
            QTest.qWait(100)
            client.close()
        quit_app.assert_called_once_with()
        self.assertFalse(server.isListening())
