"""Event-driven reminder and midnight-rollover scheduler with suspend recovery."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Callable, Optional

from PyQt5.QtCore import QObject, QProcess, QTimer, pyqtSignal, pyqtSlot

from noteanchor import APP_DISPLAY_NAME, APP_ID
from noteanchor.models import AppState, local_now
from noteanchor.recurrence import (
    DueReminder,
    apply_daily_reset,
    collect_due_reminders,
    compute_next_wakeup,
    mark_reminder_triggered,
)

try:
    from PyQt5.QtDBus import QDBusConnection

    _HAS_QTDBUS = True
except Exception:
    _HAS_QTDBUS = False


_SOUND_CANDIDATES = (
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
    "/usr/share/sounds/freedesktop/stereo/complete.oga",
)


def send_desktop_notification(
    title: str,
    body: str,
    *,
    urgent: bool = False,
    fallback_cb: Optional[Callable[[str, str], None]] = None,
) -> None:
    """Send a non-blocking desktop notification via notify-send, with tray fallback."""
    notify_bin = shutil.which("notify-send")
    if notify_bin:
        args = [
            "-a",
            APP_DISPLAY_NAME,
            "-i",
            APP_ID,
            "-u",
            "critical" if urgent else "normal",
            title,
            body,
        ]
        if QProcess.startDetached(notify_bin, args):
            return
    if fallback_cb is not None:
        fallback_cb(title, body)


def play_gentle_sound() -> None:
    """Play a subtle system sound asynchronously; silently no-op if unavailable."""
    paplay = shutil.which("paplay")
    if paplay:
        for sound_file in _SOUND_CANDIDATES:
            if Path(sound_file).is_file():
                if QProcess.startDetached(paplay, [sound_file]):
                    return
    canberra = shutil.which("canberra-gtk-play")
    if canberra:
        QProcess.startDetached(canberra, ["-i", "message-new-instant"])


class ReminderScheduler(QObject):
    """Low-overhead event-driven scheduler.

    - Uses a single-shot QTimer aimed at the earliest upcoming event (next reminder
      or next local midnight reset).
    - Caps single sleep interval at 60 seconds and listens to systemd-logind
      `PrepareForSleep(false)` via D-Bus so laptop suspend/resume and manual clock
      adjustments never cause missed or drifted alarms.
    """

    MAX_SLEEP_MS = 60_000
    MIN_SLEEP_MS = 250

    daily_reset_performed = pyqtSignal(list)
    reminder_fired = pyqtSignal(str, str)  # tab_id, item_id
    strong_reminder_requested = pyqtSignal(str, str, str, str, str)  # tab_id, tab_title, item_id, text, summary

    def __init__(
        self,
        get_state: Callable[[], AppState],
        save_state: Callable[[], None],
        notify_fallback: Optional[Callable[[str, str], None]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._get_state = get_state
        self._save_state = save_state
        self._notify_fallback = notify_fallback

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.check_now)

        self._dbus_connected = False
        self._connect_suspend_resume_signal()

    def _connect_suspend_resume_signal(self) -> None:
        if not _HAS_QTDBUS:
            return
        try:
            bus = QDBusConnection.systemBus()
            if bus.isConnected():
                self._dbus_connected = bus.connect(
                    "org.freedesktop.login1",
                    "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager",
                    "PrepareForSleep",
                    self._on_prepare_for_sleep,
                )
        except Exception:
            self._dbus_connected = False

    @pyqtSlot(bool)
    def _on_prepare_for_sleep(self, going_to_sleep: bool) -> None:
        if not going_to_sleep:
            # System just resumed from suspend/hibernate: re-evaluate immediately.
            QTimer.singleShot(1500, self.check_now)

    def start(self) -> None:
        self.check_now()

    def stop(self) -> None:
        self._timer.stop()

    def reschedule(self) -> None:
        self._schedule_next()

    def check_now(self) -> None:
        state = self._get_state()
        now = local_now()
        dirty = False

        # 1. Cross-day local-time reset for recurring items.
        reset_ids = apply_daily_reset(state, now)
        if reset_ids or state.last_reset_date == now.strftime("%Y-%m-%d"):
            if reset_ids:
                dirty = True
                self.daily_reset_performed.emit(reset_ids)

        # 2. Fire any due reminders (once, recurring, or snoozed).
        due_list = collect_due_reminders(state, now)
        for due in due_list:
            mark_reminder_triggered(due, now)
            dirty = True
            self._dispatch_due_reminder(state, due)

        if dirty:
            self._save_state()

        self._schedule_next()

    def _dispatch_due_reminder(self, state: AppState, due: DueReminder) -> None:
        item = due.item
        title = f"{APP_DISPLAY_NAME} · {due.tab_title}"
        body = item.text.strip() or "你有一条到点任务"
        summary = "稍后提醒" if due.is_snooze else (item.reminder.summary_text() or "定时提醒")

        # Always emit desktop notification unless strong modal already grabs focus;
        # actually sending desktop notification alongside strong alert ensures history visibility too.
        send_desktop_notification(
            title,
            body,
            urgent=item.reminder.strong,
            fallback_cb=self._notify_fallback,
        )

        if state.settings.sound_enabled and item.reminder.sound:
            play_gentle_sound()

        self.reminder_fired.emit(due.tab_id, item.id)

        if item.reminder.strong:
            self.strong_reminder_requested.emit(
                due.tab_id,
                due.tab_title,
                item.id,
                body,
                summary,
            )

    def _schedule_next(self) -> None:
        state = self._get_state()
        now = local_now()
        next_dt = compute_next_wakeup(state, now)
        delta_ms = int((next_dt - now).total_seconds() * 1000)
        if delta_ms <= 0:
            delay_ms = self.MIN_SLEEP_MS
        else:
            delay_ms = min(self.MAX_SLEEP_MS, max(self.MIN_SLEEP_MS, delta_ms + 100))
        self._timer.start(delay_ms)
