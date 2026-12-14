"""Kernel flock-based single-instance guard with QLocalServer/QLocalSocket IPC."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtNetwork import QLocalServer, QLocalSocket

from noteanchor import APP_ID


def _default_runtime_dir() -> Path:
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime and Path(xdg_runtime).is_dir():
        return Path(xdg_runtime)
    return Path("/tmp")


class SingleInstanceGuard(QObject):
    """Ensures only one instance runs per user via kernel flock + local socket IPC.

    Unlike plain PID lock files, `fcntl.flock` is automatically released by the Linux
    kernel if the process crashes, receives SIGKILL, or loses power — avoiding stale
    deadlocks. Any stale Unix socket left behind by an abnormal exit is cleaned up
    automatically once the flock is acquired.
    """

    command_received = pyqtSignal(str)

    def __init__(
        self,
        instance_name: Optional[str] = None,
        runtime_dir: Optional[Path] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        uid = os.getuid()
        self.instance_name = instance_name or f"{APP_ID}-{uid}"
        self.runtime_dir = Path(runtime_dir) if runtime_dir is not None else _default_runtime_dir()
        self.lock_path = self.runtime_dir / f"{self.instance_name}.lock"
        self._lock_fd: Optional[int] = None
        self._server: Optional[QLocalServer] = None

    def acquire_or_notify(self, command: str = "SHOW") -> bool:
        """Attempt to become the primary instance.

        Returns True if this process acquired the lock and started listening.
        Returns False if another live instance holds the lock (after sending `command`).
        """
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            self._send_command(command)
            return False
        except OSError:
            os.close(fd)
            raise

        # Lock acquired: record current PID for diagnostics.
        self._lock_fd = fd
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        except OSError:
            pass

        # Clean any stale socket left by a previous crash before listening.
        QLocalServer.removeServer(self.instance_name)
        server = QLocalServer(self)
        if not server.listen(self.instance_name):
            QLocalServer.removeServer(self.instance_name)
            server.listen(self.instance_name)
        server.newConnection.connect(self._handle_connection)
        self._server = server
        return True

    def _send_command(self, command: str) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.instance_name)
        if not socket.waitForConnected(800):
            return False
        payload = (command.strip() or "SHOW").encode("utf-8") + b"\n"
        socket.write(payload)
        socket.flush()
        socket.waitForBytesWritten(800)
        socket.disconnectFromServer()
        return True

    def _handle_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.waitForReadyRead(300)
            raw = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
            client.disconnectFromServer()
            client.deleteLater()
            self.command_received.emit(raw or "SHOW")

    def release(self) -> None:
        if self._server is not None:
            try:
                self._server.close()
            except Exception:
                pass
            QLocalServer.removeServer(self.instance_name)
            self._server = None

        if self._lock_fd is not None:
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None
