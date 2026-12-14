"""Tests for cross-tab quick search and all-reminders aggregation."""

from __future__ import annotations

from datetime import datetime

from noteanchor.models import AppState, NoteTab, ReminderConfig, TodoItem
from noteanchor.search import count_active_reminders, search_workspace


def _local_dt(y: int, m: int, d: int, h: int, mi: int) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_search_workspace_across_todos_and_notes() -> None:
    t_early = TodoItem(
        text="早会同步算法进度",
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="09:30"),
    )
    t_late = TodoItem(
        text="晚间提交周报",
        reminder=ReminderConfig(enabled=True, repeat="workdays", time_hm="18:00", strong=True),
    )
    t_done = TodoItem(text="算法环境检查", completed=True)

    todo_tab = NoteTab(title="今日任务", tab_type="todo", color="sky", items=[t_late, t_early, t_done])
    note_tab = NoteTab(
        title="技术备忘",
        tab_type="note",
        color="lavender",
        content="本周重点：\n优化算法推理延迟\n整理测试集",
    )
    state = AppState(tabs=[todo_tab, note_tab])
    now = _local_dt(2026, 12, 14, 8, 30)

    assert count_active_reminders(state) == 2

    # Keyword search matches pending todo, note snippet, and completed todo
    hits = search_workspace(state, "算法", filter_mode="all", now=now)
    assert len(hits) == 3
    assert hits[0].kind == "todo" and hits[0].completed is False
    assert hits[1].kind == "note" and "优化算法推理延迟" in hits[1].snippet
    assert hits[2].kind == "todo" and hits[2].completed is True

    # Reminders-only filter sorts chronologically (09:30 before 18:00)
    rem_hits = search_workspace(state, "", filter_mode="reminders", now=now)
    assert [h.item_id for h in rem_hits] == [t_early.id, t_late.id]

    # Pending-only excludes notes and completed items
    pending_hits = search_workspace(state, "算法", filter_mode="pending", now=now)
    assert [h.item_id for h in pending_hits] == [t_early.id]
