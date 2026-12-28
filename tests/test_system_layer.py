"""Tests for Wayland/X11 detection and flock + local-socket single instance guard."""

from __future__ import annotations

import os
from pathlib import Path
import uuid

from PyQt5.QtCore import QCoreApplication, QEvent, QEventLoop, QPoint, Qt, QTimer
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication

from noteanchor.models import create_default_state
from noteanchor.single_instance import SingleInstanceGuard
from noteanchor.storage import StateStorage
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.strong_alert import StrongAlertDialog
from noteanchor.window_manager import (
    WindowLayerManager,
    detect_session,
    edge_mask_to_qt_edges,
)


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


def test_wayland_system_move_and_resize_handoff(tmp_path: Path, monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])

    assert edge_mask_to_qt_edges(1) == Qt.Edges(Qt.LeftEdge)
    assert edge_mask_to_qt_edges(2 | 8) == Qt.Edges(Qt.RightEdge | Qt.BottomEdge)
    assert edge_mask_to_qt_edges(0) == Qt.Edges()

    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    storage.save(state, create_backup=False)
    wl_mgr = WindowLayerManager(
        session=detect_session({"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"})
    )
    assert wl_mgr.prefers_system_move_resize is True

    win = MainWindow(storage=storage, state=state, window_mgr=wl_mgr)
    win.show()
    app.processEvents()

    move_calls: list[object] = []
    resize_calls: list[int] = []

    monkeypatch.setattr(
        "noteanchor.ui.main_window.try_start_system_move",
        lambda w: (move_calls.append(w) or True),
    )
    monkeypatch.setattr(
        "noteanchor.ui.main_window.try_start_system_resize",
        lambda w, edges: (resize_calls.append(edges) or True),
    )

    # 1. Press on blank header bar immediately delegates move to compositor
    hdr_press = QMouseEvent(
        QEvent.MouseButtonPress,
        QPoint(4, 4),
        win._header.mapToGlobal(QPoint(4, 4)),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(win._header, hdr_press)
    assert len(move_calls) == 1

    # 2. Press on title label waits for drag threshold (so double-click rename still works!)
    lbl_start = QPoint(12, 10)
    lbl_press = QMouseEvent(
        QEvent.MouseButtonPress,
        lbl_start,
        win._title_label.mapToGlobal(lbl_start),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(win._title_label, lbl_press)
    assert len(move_calls) == 1  # Not triggered on press alone
    assert win._dragging is True

    lbl_moved = QPoint(22, 12)
    lbl_move = QMouseEvent(
        QEvent.MouseMove,
        lbl_moved,
        win._title_label.mapToGlobal(lbl_moved),
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(win._title_label, lbl_move)
    assert len(move_calls) == 2
    assert win._dragging is False  # Cleared once compositor takes over

    # Double-click on title label still opens inline editor cleanly
    lbl_dbl = QMouseEvent(
        QEvent.MouseButtonDblClick,
        lbl_start,
        win._title_label.mapToGlobal(lbl_start),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(win._title_label, lbl_dbl)
    assert win._title_edit.isVisible() is True
    win._title_edit.hide()
    win._title_label.show()

    # 3. Press on bottom-right corner delegates system resize with Right|Bottom mask
    br_pos = QPoint(win.width() - 2, win.height() - 2)
    edge_press = QMouseEvent(
        QEvent.MouseButtonPress,
        br_pos,
        win.mapToGlobal(br_pos),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    win.mousePressEvent(edge_press)
    assert resize_calls == [2 | 8]

    # 4. Locked window suppresses both system move and system resize
    state.settings.locked = True
    app.sendEvent(win._header, hdr_press)
    win.mousePressEvent(edge_press)
    assert len(move_calls) == 2
    assert resize_calls == [2 | 8]

    win.prepare_quit()
    win.close()


def test_strong_alert_uses_system_move_on_wayland(monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    calls: list[object] = []
    monkeypatch.setattr("noteanchor.ui.strong_alert.is_native_wayland_qt", lambda: True)
    monkeypatch.setattr(
        "noteanchor.ui.strong_alert.try_start_system_move",
        lambda w: (calls.append(w) or True),
    )

    dlg = StrongAlertDialog("t1", "今日任务", "i1", "喝水提醒", "每天 15:00")
    press = QMouseEvent(
        QEvent.MouseButtonPress,
        QPoint(20, 12),
        dlg.mapToGlobal(QPoint(20, 12)),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    dlg.mousePressEvent(press)
    assert calls == [dlg]
    assert dlg._drag_pos is None
    dlg.close()


def test_desktop_mode_click_to_raise_and_blur_to_sink(tmp_path: Path, monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])

    # Wayland never invokes X11 calls on set_desktop_raised
    wl_mgr = WindowLayerManager(
        session=detect_session({"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"})
    )
    dummy_storage = StateStorage(data_dir=tmp_path / "wl")
    dummy_state = create_default_state()
    dummy_storage.save(dummy_state, create_backup=False)
    wl_win = MainWindow(storage=dummy_storage, state=dummy_state, window_mgr=wl_mgr)
    assert wl_mgr.set_desktop_raised(wl_win, True) is False
    wl_win.prepare_quit()
    wl_win.close()

    # Fake X11 WindowLayerManager recording atomic raise/sink calls
    class _FakeX11:
        def __init__(self) -> None:
            self.available = True
            self.ops: list[tuple[str, int]] = []

        def send_wm_state(self, win_id, action, atom1, atom2=None) -> bool:
            return True

        def raise_above_normal(self, win_id: int) -> bool:
            self.ops.append(("raise", win_id))
            return True

        def sink_below_normal(self, win_id: int) -> bool:
            self.ops.append(("sink", win_id))
            return True

    x11_mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}))
    fake_x11 = _FakeX11()
    x11_mgr._x11 = fake_x11

    storage = StateStorage(data_dir=tmp_path / "x11")
    state = create_default_state()
    state.settings.window_mode = "desktop"
    storage.save(state, create_backup=False)

    win = MainWindow(storage=storage, state=state, window_mgr=x11_mgr)
    win.show()
    app.processEvents()
    fake_x11.ops.clear()

    # 1. Activating window temporarily raises it atomically via raise_above_normal
    win.changeEvent(QEvent(QEvent.WindowActivate))
    assert win._desktop_temp_raised is True
    assert state.settings.window_mode == "desktop"
    assert [op for op, _ in fake_x11.ops] == ["raise"]

    # 2. Clicking any child widget re-triggers raise even when already temp-raised
    fake_x11.ops.clear()
    click = QMouseEvent(
        QEvent.MouseButtonPress,
        QPoint(10, 10),
        win._header.mapToGlobal(QPoint(10, 10)),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(win._header, click)
    assert [op for op, _ in fake_x11.ops] == ["raise"]

    # 3. If a popup/window inside the app is active, do NOT sink back
    fake_x11.ops.clear()
    monkeypatch.setattr(app, "activePopupWidget", lambda: win)
    win._maybe_sink_desktop_window()
    assert win._desktop_temp_raised is True
    assert fake_x11.ops == []

    # 4. Once focus leaves all app windows/popups, sink back via sink_below_normal
    monkeypatch.setattr(app, "activePopupWidget", lambda: None)
    monkeypatch.setattr(app, "activeWindow", lambda: None)
    monkeypatch.setattr(app, "activeModalWidget", lambda: None)
    win._maybe_sink_desktop_window()
    assert win._desktop_temp_raised is False
    assert [op for op, _ in fake_x11.ops] == ["sink"]

    # 5. Pinned mode never triggers temporary raise/sink
    win.apply_window_mode("pinned")
    fake_x11.ops.clear()
    win.changeEvent(QEvent(QEvent.WindowActivate))
    assert win._desktop_temp_raised is False
    assert fake_x11.ops == []

    win.prepare_quit()
    win.close()
