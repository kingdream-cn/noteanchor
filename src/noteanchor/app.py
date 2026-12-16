"""Main application entry point for NoteAnchor (锚记)."""

from __future__ import annotations

import argparse
from pathlib import Path
import signal
import socket
import sys
from typing import List, Optional

from PyQt5.QtCore import QSocketNotifier, Qt, QTimer
from PyQt5.QtWidgets import QApplication

from noteanchor import APP_DISPLAY_NAME, APP_ID, __version__
from noteanchor.autostart import is_autostart_enabled
from noteanchor.icons import app_icon
from noteanchor.models import now_iso, today_local_str
from noteanchor.recurrence import build_tray_summary, schedule_snooze
from noteanchor.scheduler import ReminderScheduler
from noteanchor.single_instance import SingleInstanceGuard
from noteanchor.storage import StateStorage
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.strong_alert import StrongAlertManager
from noteanchor.ui.tray import TrayController
from noteanchor.window_manager import WindowLayerManager


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=APP_ID,
        description=f"{APP_DISPLAY_NAME} - Lightweight Ubuntu desktop sticky notes & daily reminders.",
    )
    parser.add_argument("--version", action="version", version=f"{APP_ID} {__version__}")
    parser.add_argument(
        "--toggle",
        action="store_true",
        help="Toggle visibility of a running NoteAnchor instance (for global shortcuts).",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Show and focus NoteAnchor window.",
    )
    parser.add_argument(
        "--hide",
        action="store_true",
        help="Hide NoteAnchor window to system tray.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Open the Daily / Weekly Summary dialog (for global shortcuts).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Override local data directory (default: ~/.local/share/noteanchor).",
    )
    parser.add_argument(
        "--check-deps",
        action="store_true",
        help="Verify runtime modules and exit (used for packaging smoke tests).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    if args.check_deps:
        print(f"{APP_ID} {__version__} dependencies OK")
        return 0

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    qt_app = QApplication([APP_ID])
    qt_app.setApplicationName(APP_ID)
    qt_app.setApplicationDisplayName(APP_DISPLAY_NAME)
    qt_app.setDesktopFileName(APP_ID)
    qt_app.setWindowIcon(app_icon(64))
    qt_app.setQuitOnLastWindowClosed(False)

    # Single-instance guard with kernel flock + local socket IPC.
    if args.summary:
        command = "SUMMARY"
    elif args.toggle:
        command = "TOGGLE"
    elif args.hide:
        command = "HIDE"
    else:
        command = "SHOW"
    guard = SingleInstanceGuard()
    if not guard.acquire_or_notify(command):
        return 0

    storage = StateStorage(data_dir=args.data_dir)
    load_res = storage.load()
    if load_res.state.backfill_today_completions():
        storage.save(load_res.state, create_backup=False)
    startup_notice: Optional[str] = None
    if load_res.recovered_from is not None:
        startup_notice = (
            f"检测到主数据文件异常，已自动从备份 {load_res.recovered_from.name} 恢复"
            "（损坏原文件已另存留底）。"
        )

    window_mgr = WindowLayerManager()
    window = MainWindow(
        storage=storage,
        state=load_res.state,
        window_mgr=window_mgr,
        startup_notice=startup_notice,
    )

    tray = TrayController(supports_desktop_anchor=window_mgr.supports_desktop_anchor)

    def _sync_tray() -> None:
        tray.sync_state(
            window_mode=window.state.settings.window_mode,
            autostart_enabled=is_autostart_enabled(),
            sound_enabled=window.state.settings.sound_enabled,
        )
        summary = build_tray_summary(window.state, app_name=APP_DISPLAY_NAME)
        tray.update_summary(summary.tooltip_text, summary.menu_label)

    def _complete_from_alert(tab_id: str, item_id: str) -> None:
        tab = window.state.find_tab(tab_id)
        item = window.state.find_item(tab_id, item_id)
        if not tab or not item:
            return
        ts = now_iso()
        item.completed = True
        item.completed_at = ts
        item.reminder.snooze_until = None
        item.scheduled_date = None
        if item.progress.enabled:
            item.progress.current = item.progress.normalized_target()
            item.progress.last_updated_date = today_local_str()
        item.updated_at = ts
        window.state.record_completion(tab, item)
        storage.save(window.state)
        window.refresh_external_update()
        _sync_tray()
        scheduler.reschedule()

    def _snooze_from_alert(tab_id: str, item_id: str, minutes: int) -> None:
        item = window.state.find_item(tab_id, item_id)
        if not item:
            return
        schedule_snooze(item, minutes=minutes)
        storage.save(window.state)
        window.refresh_external_update()
        _sync_tray()
        scheduler.reschedule()

    alert_mgr = StrongAlertManager(
        on_complete=_complete_from_alert,
        on_snooze=_snooze_from_alert,
    )

    scheduler = ReminderScheduler(
        get_state=lambda: window.state,
        save_state=lambda: storage.save(window.state),
        notify_fallback=tray.show_message,
    )

    def _on_scheduler_refresh(*_args) -> None:
        window.refresh_external_update()
        _sync_tray()

    scheduler.daily_reset_performed.connect(_on_scheduler_refresh)
    scheduler.reminder_fired.connect(_on_scheduler_refresh)
    scheduler.strong_reminder_requested.connect(alert_mgr.show_alert)

    def _on_state_mutated() -> None:
        _sync_tray()
        scheduler.reschedule()

    window.state_mutated.connect(_on_state_mutated)
    window.update_available_changed.connect(
        lambda info: tray.set_update_available(info.latest_version if info else None)
    )

    def _shutdown() -> None:
        scheduler.stop()
        alert_mgr.close_all()
        window.prepare_quit()
        tray.hide()
        guard.release()
        qt_app.quit()

    window.quit_requested.connect(_shutdown)

    # Wire tray actions
    tray.toggle_requested.connect(window.toggle_visibility)
    tray.quick_todo_requested.connect(window.focus_quick_entry)
    tray.search_requested.connect(lambda: window.open_search("all", bring_to_front=True))
    tray.summary_requested.connect(window.open_summary)
    tray.update_requested.connect(window.open_update_dialog)
    tray.mode_selected.connect(lambda mode: window.apply_window_mode(mode))
    tray.autostart_toggled.connect(window.set_autostart)
    tray.sound_toggled.connect(window.set_sound_enabled)
    tray.export_requested.connect(window.export_backup_dialog)
    tray.import_requested.connect(window.import_backup_dialog)
    tray.quit_requested.connect(_shutdown)

    # Wire IPC commands from secondary invocations (e.g. `noteanchor --toggle`, `--summary`)
    def _on_ipc_command(cmd: str) -> None:
        upper = cmd.upper()
        if upper == "SUMMARY":
            window.open_summary()
        elif upper == "TOGGLE":
            window.toggle_visibility()
        elif upper == "HIDE":
            window.hide_to_tray()
        else:
            window.show_and_focus()

    guard.command_received.connect(_on_ipc_command)

    # Zero-polling POSIX signal shutdown (Ctrl+C / logout SIGTERM) via wakeup fd.
    sig_r, sig_w = socket.socketpair()
    sig_r.setblocking(False)
    sig_w.setblocking(False)
    prev_wakeup_fd = signal.set_wakeup_fd(sig_w.fileno(), warn_on_full_buffer=False)
    sig_notifier = QSocketNotifier(sig_r.fileno(), QSocketNotifier.Read)

    def _on_signal_wakeup() -> None:
        sig_notifier.setEnabled(False)
        try:
            sig_r.recv(64)
        except OSError:
            pass
        _shutdown()

    sig_notifier.activated.connect(_on_signal_wakeup)
    signal.signal(signal.SIGINT, lambda _s, _f: None)
    signal.signal(signal.SIGTERM, lambda _s, _f: None)

    _sync_tray()
    tray.show()

    if not args.hide:
        window.show()
        if args.show:
            window.show_and_focus()

    if args.summary:
        QTimer.singleShot(80, window.open_summary)

    scheduler.start()
    window.schedule_auto_update_check(delay_ms=15_000)
    try:
        return qt_app.exec_()
    finally:
        signal.set_wakeup_fd(prev_wakeup_fd)
        sig_r.close()
        sig_w.close()
