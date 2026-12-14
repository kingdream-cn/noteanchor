"""Tests for Wayland/X11 detection and flock + local-socket single instance guard."""

from __future__ import annotations

import os
from pathlib import Path
import uuid

from PyQt5.QtCore import QCoreApplication, QEventLoop, QTimer

from noteanchor.single_instance import SingleInstanceGuard
from noteanchor.window_manager import WindowLayerManager, detect_session


def test_detect_session_handles_x11_wayland_and_xwayland() -> None:
    x11 = detect_session({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":1"})
    assert x11.is_x11 is True
    assert x11.is_wayland is False
    assert x11.supports_desktop_anchor is True

    # XWayland sets BOTH DISPLAY and WAYLAND_DISPLAY -> MUST detect Wayland!
    xwayland = detect_session(
        {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
    )
    assert xwayland.is_wayland is True
    assert xwayland.supports_desktop_anchor is False
    assert "Wayland" in xwayland.notice

    # Even if XDG_SESSION_TYPE is unset, WAYLAND_DISPLAY implies Wayland
    wl_only = detect_session({"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"})
    assert wl_only.is_wayland is True
    assert wl_only.supports_desktop_anchor is False


def test_window_manager_degrades_gracefully_on_wayland() -> None:
    wl_session = detect_session({"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"})
    mgr = WindowLayerManager(session=wl_session)
    assert mgr.supports_desktop_anchor is False
    assert mgr.effective_mode("desktop") == "normal"
    assert mgr.effective_mode("pinned") == "pinned"


def test_single_instance_flock_and_ipc(tmp_path: Path) -> None:
    app = QCoreApplication.instance() or QCoreApplication([])
    name = f"noteanchor-test-{uuid.uuid4().hex[:8]}"

    primary = SingleInstanceGuard(instance_name=name, runtime_dir=tmp_path)
    assert primary.acquire_or_notify("SHOW") is True
    assert primary.lock_path.read_text(encoding="ascii").strip() == str(os.getpid())

    received: list[str] = []
    loop = QEventLoop()

    def _on_cmd(cmd: str) -> None:
        received.append(cmd)
        loop.quit()

    primary.command_received.connect(_on_cmd)

    secondary = SingleInstanceGuard(instance_name=name, runtime_dir=tmp_path)
    assert secondary.acquire_or_notify("TOGGLE") is False

    QTimer.singleShot(1500, loop.quit)
    loop.exec_()
    assert received == ["TOGGLE"]

    # After release, a new guard can immediately acquire cleanly
    primary.release()
    third = SingleInstanceGuard(instance_name=name, runtime_dir=tmp_path)
    assert third.acquire_or_notify("SHOW") is True
    third.release()
