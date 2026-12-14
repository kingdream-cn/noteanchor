"""Tests for v0.4.0 tomorrow task scheduling/rollover and long-term task progress bars."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    AppState,
    NoteTab,
    ProgressConfig,
    ReminderConfig,
    TodoItem,
    create_default_state,
)
from noteanchor.recurrence import (
    apply_daily_reset,
    build_tray_summary,
    next_trigger_for_item,
)
from noteanchor.storage import StateStorage
from noteanchor.summary import build_daily_summary, build_weekly_summary
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.progress_dialog import ProgressDialog
from noteanchor.window_manager import WindowLayerManager, detect_session


def _local_dt(y: int, m: int, d: int, h: int = 20, mi: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_backward_compatibility_with_v031_json_without_v040_fields(tmp_path: Path) -> None:
    payload = {
        "schema_version": 1,
        "last_reset_date": "2026-12-14",
        "settings": {"window_mode": "desktop"},
        "tabs": [
            {
                "id": "t1",
                "title": "今日任务",
                "tab_type": "todo",
                "color": "sky",
                "items": [{"id": "i1", "text": "老版本任务", "completed": False}],
            }
        ],
        "daily_logs": {
            "2026-12-14": {
                "date_ymd": "2026-12-14",
                "completed": [],
                "custom_draft": None,
            }
        },
    }
    storage = StateStorage(data_dir=tmp_path)
    storage.ensure_dirs()
    storage.data_file.write_text(json.dumps(payload), encoding="utf-8")

    res = storage.load()
    assert res.recovered_from is None
    item = res.state.active_tabs()[0].active_items()[0]
    assert item.scheduled_date is None
    assert item.progress.enabled is False
    assert res.state.daily_logs["2026-12-14"].progress_updates == []


def test_tomorrow_task_auto_promotes_at_midnight_and_respects_reminders_and_tray() -> None:
    now_mon = _local_dt(2026, 12, 14, 20, 30)
    now_tue = _local_dt(2026, 12, 15, 0, 1)

    tm_item = TodoItem(
        text="明天提交测试报告",
        scheduled_date="2026-12-15",
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="21:00"),
    )
    today_done = TodoItem(text="今天的任务", completed=True)
    tab = NoteTab(title="今日任务", tab_type="todo", items=[today_done, tm_item])
    state = AppState(last_reset_date="2026-12-14", tabs=[tab])

    # On Monday 20:30: tm_item is future -> should NOT trigger at Monday 21:00!
    assert tm_item.is_scheduled_future("2026-12-14") is True
    trig = next_trigger_for_item(tm_item, now_mon)
    assert trig is not None
    assert trig[0] == _local_dt(2026, 12, 15, 21, 0)

    # Tray summary counts 0 today pending, notes 1 tomorrow planned
    tray_mon = build_tray_summary(state, now_mon)
    assert tray_mon.pending_count == 0
    assert "明日计划 1 项" in tray_mon.menu_label

    # At Tuesday 00:01: apply_daily_reset promotes tm_item into today automatically!
    affected = apply_daily_reset(state, now_tue)
    assert tm_item.id in affected
    assert tm_item.scheduled_date is None
    assert tm_item.is_scheduled_future("2026-12-15") is False

    tray_tue = build_tray_summary(state, now_tue)
    assert tray_tue.pending_count == 1
    assert "剩余 1 项待办" in tray_tue.menu_label


def test_progress_config_math_and_summary_integration() -> None:
    now = _local_dt(2026, 12, 14, 20, 45)
    done_item = TodoItem(text="1.两道算法题", completed=True, completed_at=now.isoformat())
    long_pct = TodoItem(
        text="2.准备八界决赛作品",
        progress=ProgressConfig(enabled=True, mode="percent", current=60, target=100, last_updated_date="2026-12-14"),
    )
    long_steps = TodoItem(
        text="3.第七周测试题",
        progress=ProgressConfig(enabled=True, mode="steps", current=3, target=5, unit="题", last_updated_date="2026-12-14"),
    )
    tm_plan = TodoItem(text="联调激光雷达建图", scheduled_date="2026-12-15")

    assert long_pct.progress.percent() == 60
    assert long_pct.progress.compact_label() == "60%"
    assert long_steps.progress.percent() == 60
    assert long_steps.progress.compact_label() == "3/5题"
    assert long_steps.progress.summary_label() == "3/5题 · 60%"

    tab = NoteTab(title="今日任务", tab_type="todo", items=[done_item, long_pct, long_steps, tm_plan])
    state = AppState(last_reset_date="2026-12-14", tabs=[tab])
    state.record_completion(tab, done_item, now)
    state.record_progress_update(tab, long_pct, now)
    state.record_progress_update(tab, long_steps, now)

    daily = build_daily_summary(state, "2026-12-14", format_mode="markdown", now=now)
    assert daily.completed_count == 1
    assert daily.in_progress_count == 2
    assert daily.tomorrow_count == 1
    assert "#### 进行中（长期任务）" in daily.text
    assert "**准备八界决赛作品**（当前进度 60%）" in daily.text
    assert "**第七周测试题**（当前进度 3/5题 · 60%）" in daily.text
    assert "#### 明日计划" in daily.text
    assert "- 联调激光雷达建图" in daily.text
    assert "#### 今日未完成（顺延）" in daily.text

    weekly = build_weekly_summary(state, "2026-12-14", format_mode="markdown", now=now)
    assert weekly.in_progress_count == 2
    assert "#### 进行中（长期任务）" in weekly.text


def test_mainwindow_tomorrow_toggle_and_progress_auto_complete(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    storage.save(state, create_backup=False)
    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))

    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    tab = state.active_tabs()[0]

    # Add tomorrow task
    win._on_add_todo("明早提交代码", is_tomorrow=True)
    tm_item = tab.active_items()[-1]
    assert tm_item.is_scheduled_future() is True

    # Promote manually to today
    win._on_move_todo_day(tm_item.id, False)
    assert tm_item.scheduled_date is None

    # Enable steps progress (2/3) and step +1 -> reaches 3/3 (100%) -> auto-completes & logs!
    win._apply_progress_update(
        tab,
        tm_item,
        ProgressConfig(enabled=True, mode="steps", current=2, target=3, unit="步"),
    )
    assert tm_item.completed is False
    win._on_step_progress(tm_item.id, +1)
    assert tm_item.progress.current == 3
    assert tm_item.completed is True
    assert any(r.item_id == tm_item.id for r in state.daily_logs[state.last_reset_date].completed)

    # Stepping back -1 reopens task and unrecords today's completion
    win._on_step_progress(tm_item.id, -1)
    assert tm_item.progress.current == 2
    assert tm_item.completed is False
    assert not any(r.item_id == tm_item.id for r in state.daily_logs[state.last_reset_date].completed)

    # ProgressDialog roundtrip in steps mode
    dlg = ProgressDialog(tm_item.text, tm_item.progress)
    dlg._step_cur.setValue(3)
    dlg._on_save()
    res = dlg.result_config()
    assert res is not None and res.enabled is True and res.current == 3 and res.target == 3
    dlg.close()

    win.prepare_quit()
    win.close()
