"""Unit and widget tests for the glass test-tube progress widget and stats."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    DailyCompletionRecord,
    DailyLog,
    NoteTab,
    TodoItem,
    create_default_state,
)
from noteanchor.storage import StateStorage
from noteanchor.summary import build_progress_tube_snapshot
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.progress_tube import (
    GlassProgressTubeWidget,
    GlassTubePopup,
    HeaderGlassTubePill,
    MiniGlassTubeButton,
)
from noteanchor.ui.theme import get_palette
from noteanchor.window_manager import WindowLayerManager, detect_session


_APP = None


def _ensure_qapp() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        _APP = QApplication([])
        app = _APP
    return app


def test_progress_tube_snapshot_today_excludes_future_and_keeps_cleared_logs() -> None:
    now = datetime(2026, 12, 27, 14, 0, 0).astimezone()
    today = "2026-12-27"
    tomorrow = "2026-12-28"

    state = create_default_state()
    tab = state.tabs[0]
    tab.items = [
        TodoItem(text="Pending today"),
        TodoItem(text="Future task", scheduled_date=tomorrow),
    ]
    # Simulate 2 completed items today (one cleared from list, still in daily_logs)
    state.daily_logs[today] = DailyLog(
        date_ymd=today,
        completed=[
            DailyCompletionRecord(
                item_id="c1",
                tab_id=tab.id,
                tab_title=tab.title,
                text="Done 1",
                completed_at=f"{today}T09:00:00+08:00",
            ),
            DailyCompletionRecord(
                item_id="c2",
                tab_id=tab.id,
                tab_title=tab.title,
                text="Done 2",
                completed_at=f"{today}T10:00:00+08:00",
            ),
        ],
    )

    snap = build_progress_tube_snapshot(state, mode="today", now=now)
    assert snap.mode == "today"
    assert snap.completed_count == 2
    assert snap.pending_count == 1
    assert snap.total_count == 3
    assert snap.percent == 67
    assert "2/3" in snap.footer_text
    assert "近 7 日" in snap.tooltip_text
    assert snap.week_percent == 67
    assert len(snap.tab_stats) == 1
    assert snap.tab_stats[0].percent == 67


def test_progress_tube_snapshot_7d_window_ignores_older_than_7_days() -> None:
    now = datetime(2026, 12, 27, 14, 0, 0).astimezone()
    state = create_default_state()
    tab = state.tabs[0]
    tab.items = [TodoItem(text="Open item")]

    day_recent = (now.date() - timedelta(days=3)).strftime("%Y-%m-%d")
    day_too_old = (now.date() - timedelta(days=7)).strftime("%Y-%m-%d")

    state.daily_logs[day_recent] = DailyLog(
        date_ymd=day_recent,
        completed=[
            DailyCompletionRecord(
                item_id="r1",
                tab_id=tab.id,
                tab_title=tab.title,
                text="Recent 1",
                completed_at=f"{day_recent}T11:00:00+08:00",
            ),
            DailyCompletionRecord(
                item_id="r2",
                tab_id=tab.id,
                tab_title=tab.title,
                text="Recent 2",
                completed_at=f"{day_recent}T12:00:00+08:00",
            ),
        ],
    )
    state.daily_logs[day_too_old] = DailyLog(
        date_ymd=day_too_old,
        completed=[
            DailyCompletionRecord(
                item_id="old1",
                tab_id=tab.id,
                tab_title=tab.title,
                text="Too old",
                completed_at=f"{day_too_old}T12:00:00+08:00",
            )
        ],
    )

    snap = build_progress_tube_snapshot(state, mode="7d", now=now)
    assert snap.mode == "7d"
    assert snap.completed_count == 2
    assert snap.pending_count == 1
    assert snap.total_count == 3
    assert snap.active_days == 1
    assert snap.percent == 67


def test_glass_tube_widgets_render_and_popup_switches_mode(tmp_path: Path) -> None:
    _ensure_qapp()
    state = create_default_state()
    tab = state.tabs[0]
    tab.items = [
        TodoItem(text="Task A", completed=True, completed_at=datetime.now().astimezone().isoformat()),
        TodoItem(text="Task B", completed=False),
    ]

    mini = MiniGlassTubeButton()
    pill = HeaderGlassTubePill()
    tube = GlassProgressTubeWidget()
    for ratio_tab in (True, False):
        snap = build_progress_tube_snapshot(state, mode="today" if ratio_tab else "7d")
        mini.set_snapshot(snap, is_dark=not ratio_tab)
        pill.set_snapshot(snap, is_dark=not ratio_tab)
        tube.set_snapshot(snap, is_dark=not ratio_tab)
        assert not mini.grab().isNull()
        assert not pill.grab().isNull()
        assert not tube.grab().isNull()

    popup = GlassTubePopup(
        lambda mode: build_progress_tube_snapshot(state, mode=mode),
        initial_mode="today",
        palette=get_palette("pure"),
    )
    assert popup.testAttribute(Qt.WA_DeleteOnClose)
    seen_modes = []
    popup.mode_changed.connect(seen_modes.append)
    popup.set_mode("7d")
    assert seen_modes == ["7d"]
    assert not popup.grab().isNull()
    popup.close()


def test_main_window_header_tube_updates_and_toggle_persists(tmp_path: Path) -> None:
    _ensure_qapp()
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = NoteTab(
        title="工作",
        tab_type="todo",
        items=[TodoItem(text="Write tests"), TodoItem(text="Review PR")],
    )
    state.tabs = [tab]
    state.active_tab_id = tab.id
    storage.save(state)

    win = MainWindow(storage, state, WindowLayerManager(detect_session()))
    try:
        pill = win.progress_tube_widget()
        assert pill.display_ratio() == 0.0
        assert pill.isHidden() is False
        assert "近 7 日" in pill.toolTip()

        win._on_toggle_todo(tab.items[0].id, True)
        assert abs(pill.display_ratio() - 0.5) < 0.02

        win._on_toggle_todo(tab.items[1].id, True)
        assert abs(pill.display_ratio() - 1.0) < 0.02

        # User can hide the glass tube and preference persists cleanly
        win.set_show_progress_tube(False)
        assert pill.isHidden() is True
        assert storage.load().state.settings.show_progress_tube is False

        win.set_show_progress_tube(True)
        assert pill.isHidden() is False
        assert storage.load().state.settings.show_progress_tube is True
    finally:
        win.close()
