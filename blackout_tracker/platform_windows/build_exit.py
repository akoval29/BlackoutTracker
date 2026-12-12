"""Local, user-only shutdown channel for the Windows portable builder."""
import os

from PySide6.QtNetwork import QLocalServer


def listen_for_build_exit(app, quit_app):
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def connected():
        socket = server.nextPendingConnection()
        if socket is None:
            return

        def read_request():
            if socket.bytesAvailable() < 5:
                return
            command = bytes(socket.read(5))
            socket.close()
            if command == b'quit\n':
                server.close()
                quit_app()

        socket.disconnected.connect(socket.deleteLater)
        socket.readyRead.connect(read_request)
        read_request()

    server.newConnection.connect(connected)
    if not server.listen(f'BlackoutTracker.BuildExit.{os.getpid()}'):
        raise OSError(server.errorString())
    return server
