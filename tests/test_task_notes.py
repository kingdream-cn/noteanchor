"""Unit and widget tests for v0.5.3 Plan A task notes and search/summary/recurrence integrations."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    AppState,
    DailyCompletionRecord,
    NoteTab,
    ProgressConfig,
    ReminderConfig,
    TodoItem,
    create_default_state,
)
from noteanchor.recurrence import apply_daily_reset
from noteanchor.search import search_workspace
from noteanchor.storage import StateStorage
from noteanchor.summary import (
    append_new_completions_to_draft,
    build_daily_summary,
    build_weekly_summary,
    summarize_task_note,
)
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.summary_dialog import SummaryDialog
from noteanchor.ui.theme import get_palette
from noteanchor.ui.todo_view import TodoView, _collapse_note_preview
from noteanchor.window_manager import WindowLayerManager, detect_session


def _local_dt(y: int, m: int, d: int, h: int = 18, mi: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_task_note_backward_compatibility_and_roundtrip(tmp_path: Path) -> None:
    payload = {
        "schema_version": 1,
        "last_reset_date": "2026-12-16",
        "settings": {"window_mode": "desktop"},
        "tabs": [
            {
                "id": "t1",
                "title": "今日任务",
                "tab_type": "todo",
                "color": "lavender",
                "items": [{"id": "i1", "text": "旧版任务", "completed": False}],
            }
        ],
        "daily_logs": {
            "2026-12-16": {
                "date_ymd": "2026-12-16",
                "completed": [
                    {
                        "item_id": "i0",
                        "tab_id": "t1",
                        "tab_title": "今日任务",
                        "text": "旧版已完成",
                    }
                ],
                "progress_updates": [
                    {
                        "item_id": "i1",
                        "tab_id": "t1",
                        "tab_title": "今日任务",
                        "text": "旧版任务",
                        "mode": "percent",
                        "current": 30,
                        "target": 100,
                        "percent": 30,
                    }
                ],
            }
        },
    }
    storage = StateStorage(data_dir=tmp_path)
    storage.ensure_dirs()
    storage.data_file.write_text(json.dumps(payload), encoding="utf-8")

    loaded = storage.load()
    assert loaded.recovered_from is None
    item = loaded.state.active_tabs()[0].active_items()[0]
    assert item.note == ""
    assert loaded.state.daily_logs["2026-12-16"].completed[0].note == ""
    assert loaded.state.daily_logs["2026-12-16"].progress_updates[0].note == ""

    # Multi-line note roundtrips cleanly
    item.note = "第一行要点\n第二行补充：https://example.com"
    storage.save(loaded.state, create_backup=False)
    reloaded = storage.load()
    assert reloaded.state.active_tabs()[0].active_items()[0].note == item.note


def test_recurring_midnight_reset_preserves_task_note() -> None:
    now_tue = _local_dt(2026, 12, 16, 0, 1)
    recurring = TodoItem(
        text="每日算法练习",
        note="坚持刷 Hot100：先写暴力解，再优化时间复杂度",
        completed=True,
        completed_at=_local_dt(2026, 12, 15, 20, 0).isoformat(),
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="21:00"),
    )
    tab = NoteTab(title="今日任务", tab_type="todo", items=[recurring])
    state = AppState(last_reset_date="2026-12-15", tabs=[tab])

    affected = apply_daily_reset(state, now_tue)
    assert recurring.id in affected
    assert recurring.completed is False
    assert recurring.note == "坚持刷 Hot100：先写暴力解，再优化时间复杂度"


def test_search_matches_task_note_and_shows_snippet() -> None:
    now = _local_dt(2026, 12, 16, 11, 30)
    it1 = TodoItem(text="两道算法题", note="LC 146 LRU 缓存\nLC 206 反转链表")
    it2 = TodoItem(text="优化八界非技术博客", note="补充架构图与实测内存对比表")
    tab = NoteTab(title="今日任务", tab_type="todo", items=[it1, it2])
    state = AppState(last_reset_date="2026-12-16", tabs=[tab])

    hits = search_workspace(state, "LRU", now=now)
    assert len(hits) == 1
    assert hits[0].title_text == "两道算法题"
    assert "备注：LC 146 LRU 缓存" in hits[0].snippet

    hits2 = search_workspace(state, "反转链表", now=now)
    assert len(hits2) == 1
    assert "备注：LC 206 反转链表" in hits2[0].snippet


def test_daily_weekly_summary_and_append_include_task_notes() -> None:
    now = _local_dt(2026, 12, 16, 20, 0)
    assert summarize_task_note("第一行\n\n第二行  细节") == "第一行；第二行 细节"

    done_item = TodoItem(
        text="1.两道算法题",
        note="LC 146 LRU 缓存\nLC 206 反转链表",
        completed=True,
        completed_at=now.isoformat(),
    )
    prog_item = TodoItem(
        text="背诵第七周测试题",
        note="重点复盘第 3、5 节简答题",
        progress=ProgressConfig(
            enabled=True, mode="percent", current=40, target=100, last_updated_date="2026-12-16"
        ),
    )
    tm_item = TodoItem(
        text="团队周会演示",
        note="提前准备 v0.5.3 演示数据",
        scheduled_date="2026-12-17",
    )
    tab = NoteTab(title="今日任务", tab_type="todo", items=[done_item, prog_item, tm_item])
    state = AppState(last_reset_date="2026-12-16", tabs=[tab])
    state.record_completion(tab, done_item, now)
    state.record_progress_update(tab, prog_item, now)

    # Markdown mode with notes enabled (default)
    daily_md = build_daily_summary(state, "2026-12-16", format_mode="markdown", now=now)
    assert "1. **两道算法题**：LC 146 LRU 缓存；LC 206 反转链表" in daily_md.text
    assert "- **背诵第七周测试题**（当前进度 40%）：重点复盘第 3、5 节简答题" in daily_md.text
    assert "- 团队周会演示 — 提前准备 v0.5.3 演示数据" in daily_md.text

    # Markdown mode with include_notes=False keeps clean skeleton
    daily_no_note = build_daily_summary(
        state, "2026-12-16", format_mode="markdown", include_notes=False, now=now
    )
    assert "1. **两道算法题**：\n" in daily_no_note.text
    assert "LC 146" not in daily_no_note.text

    # Plain mode includes concise note details
    daily_plain = build_daily_summary(state, "2026-12-16", format_mode="plain", now=now)
    assert "完成备注：两道算法题（LC 146 LRU 缓存；LC 206 反转链表）" in daily_plain.text

    # Editing note after completion updates today's logged completion & weekly summary
    state.update_logged_item_note(done_item.id, "更新后的复盘备注", now)
    weekly = build_weekly_summary(state, "2026-12-16", format_mode="markdown", now=now)
    assert "1. **两道算法题**：更新后的复盘备注" in weekly.text

    # Appending newly completed items also includes notes
    appended = append_new_completions_to_draft(
        daily_md.text,
        [
            DailyCompletionRecord(
                item_id="new1",
                tab_id=tab.id,
                tab_title=tab.title,
                text="优化八界非技术博客",
                note="补完封面与性能对比",
                completed_at=now.isoformat(),
            )
        ],
    )
    assert "2. **优化八界非技术博客**：补完封面与性能对比" in appended


def test_todo_view_note_collapse_expand_and_mainwindow_inline_edit(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])

    short_pv, short_trunc = _collapse_note_preview("简短一行备注")
    assert short_pv == "简短一行备注"
    assert short_trunc is False

    long_note = "第一行核心要点\n第二行详细说明\n第三行补充内容"
    long_pv, long_trunc = _collapse_note_preview(long_note, max_lines=2)
    assert long_trunc is True
    assert long_pv.endswith("…")
    assert len(long_pv.splitlines()) == 2

    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = state.active_tabs()[0]
    it_no_note = TodoItem(text="无备注任务")
    it_long = TodoItem(text="长备注任务", note=long_note)
    tab.items = [it_no_note, it_long]
    storage.save(state, create_backup=False)

    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))
    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    win.show()
    app.processEvents()

    rows = win._todo_view._list_widget._rows_for_group("today")
    assert len(rows) == 2
    row_plain, row_long = rows[0], rows[1]
    assert row_plain._note_display_box.isHidden() is True
    assert row_long._note_display_box.isHidden() is False
    assert row_long._note_expand_btn is not None
    assert row_long._note_expand_btn.text() == "展开"

    # Toggle expand -> shows full note and button flips to "收起"
    win._todo_view._toggle_note_expanded(it_long.id)
    app.processEvents()
    rows2 = win._todo_view._list_widget._rows_for_group("today")
    assert rows2[1]._note_expand_btn is not None
    assert rows2[1]._note_expand_btn.text() == "收起"
    assert "第三行补充内容" in rows2[1]._note_label.text()

    # Inline edit note on previously plain task -> persists to state and storage
    rows2[0].start_note_editing()
    assert rows2[0]._note_edit_box.isVisible() is True
    rows2[0]._note_editor.setPlainText("新增的任务备注内容")
    rows2[0]._commit_note_edit()
    app.processEvents()

    assert it_no_note.note == "新增的任务备注内容"
    reloaded = storage.load()
    assert reloaded.state.find_item(tab.id, it_no_note.id).note == "新增的任务备注内容"

    # SummaryDialog "含备注" toggle
    win._on_toggle_todo(it_no_note.id, True)
    dlg = SummaryDialog(
        get_state=lambda: state,
        save_state=lambda: storage.save(state, create_backup=False),
        current_tab_id=tab.id,
        current_tab_title=tab.title,
    )
    assert dlg._notes_chk.isChecked() is True
    assert "新增的任务备注内容" in dlg._editor.toPlainText()
    dlg._notes_chk.setChecked(False)
    assert "新增的任务备注内容" not in dlg._editor.toPlainText()
    dlg.close()

    win.prepare_quit()
    win.close()
