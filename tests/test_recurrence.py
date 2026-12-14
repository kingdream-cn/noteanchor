"""Tests for local-time recurrence rules, midnight rollover, snooze, and wakeups."""

from __future__ import annotations

from datetime import datetime, timedelta

from noteanchor.models import AppState, NoteTab, ReminderConfig, TodoItem
from noteanchor.recurrence import (
    apply_daily_reset,
    collect_due_reminders,
    compute_next_wakeup,
    mark_reminder_triggered,
    next_trigger_for_item,
    schedule_snooze,
)


def _local_dt(y: int, m: int, d: int, h: int, mi: int, s: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, s, tzinfo=tz)


def test_daily_reset_resets_recurring_only_and_handles_multiday_offline() -> None:
    daily_item = TodoItem(
        text="晨会打卡",
        completed=True,
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="09:30"),
    )
    once_done = TodoItem(
        text="一次性已完成",
        completed=True,
        reminder=ReminderConfig(enabled=True, repeat="once", date_ymd="2026-12-10", time_hm="10:00"),
    )
    plain_pending = TodoItem(text="普通未完成", completed=False)

    state = AppState(
        last_reset_date="2026-12-11",
        tabs=[NoteTab(title="今日任务", tab_type="todo", items=[daily_item, once_done, plain_pending])],
    )

    # PC turned back on 3 days later -> should reset recurring item cleanly
    now = _local_dt(2026, 12, 14, 8, 30)
    reset_ids = apply_daily_reset(state, now)

    assert reset_ids == [daily_item.id]
    assert daily_item.completed is False
    assert once_done.completed is True
    assert plain_pending.completed is False
    assert state.last_reset_date == "2026-12-14"

    # Calling again same day is idempotent
    assert apply_daily_reset(state, _local_dt(2026, 12, 14, 18, 0)) == []


def test_workdays_skips_weekend() -> None:
    # 2026-12-12 is Saturday, 2026-12-14 is Monday
    sat = _local_dt(2026, 12, 12, 8, 0)
    assert sat.weekday() == 5

    item = TodoItem(
        text="工作日站会",
        reminder=ReminderConfig(enabled=True, repeat="workdays", time_hm="09:30"),
    )
    trig = next_trigger_for_item(item, sat)
    assert trig is not None
    trig_dt, slot, is_snooze = trig
    assert trig_dt == _local_dt(2026, 12, 14, 9, 30)
    assert slot == "2026-12-14 09:30"
    assert is_snooze is False


def test_weekly_specific_days() -> None:
    # Monday 2026-12-14 10:00 -> next Wed (2) at 15:00 is 2026-12-16 15:00
    mon = _local_dt(2026, 12, 14, 10, 0)
    assert mon.weekday() == 0

    item = TodoItem(
        text="周三周报",
        reminder=ReminderConfig(enabled=True, repeat="weekly", weekdays=[2, 4], time_hm="15:00"),
    )
    trig = next_trigger_for_item(item, mon)
    assert trig is not None
    assert trig[0] == _local_dt(2026, 12, 16, 15, 0)


def test_due_collection_deduplicates_and_suppresses_stale_recurring() -> None:
    morning_daily = TodoItem(
        text="早间提醒",
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="09:00"),
    )
    current_daily = TodoItem(
        text="当前到点提醒",
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="14:00"),
    )
    state = AppState(
        last_reset_date="2026-12-14",
        tabs=[NoteTab(title="任务", tab_type="todo", items=[morning_daily, current_daily])],
    )

    # User starts app at 14:05 -> 09:00 is > 30min stale (skipped), 14:00 is due!
    now = _local_dt(2026, 12, 14, 14, 5)
    due = collect_due_reminders(state, now, max_catchup_minutes=30)
    assert [d.item.id for d in due] == [current_daily.id]

    # Mark triggered -> re-checking must NOT fire again for same slot
    mark_reminder_triggered(due[0], now)
    assert collect_due_reminders(state, now + timedelta(minutes=1)) == []


def test_snooze_schedules_without_altering_daily_rule() -> None:
    item = TodoItem(
        text="喝水休息",
        reminder=ReminderConfig(
            enabled=True,
            repeat="daily",
            time_hm="10:00",
            strong=True,
            last_triggered_slot="2026-12-14 10:00",
        ),
    )
    state = AppState(
        last_reset_date="2026-12-14",
        tabs=[NoteTab(title="任务", tab_type="todo", items=[item])],
    )

    base_now = _local_dt(2026, 12, 14, 10, 0)
    snooze_target = schedule_snooze(item, minutes=10, now=base_now)
    assert snooze_target == _local_dt(2026, 12, 14, 10, 10)
    assert item.reminder.repeat == "daily"
    assert item.reminder.time_hm == "10:00"

    # Before snooze time: not due, next wakeup is 10:10
    assert collect_due_reminders(state, _local_dt(2026, 12, 14, 10, 5)) == []
    assert compute_next_wakeup(state, _local_dt(2026, 12, 14, 10, 5)) == _local_dt(2026, 12, 14, 10, 10)

    # At 10:10: due as snooze!
    due = collect_due_reminders(state, _local_dt(2026, 12, 14, 10, 10))
    assert len(due) == 1
    assert due[0].is_snooze is True

    mark_reminder_triggered(due[0], _local_dt(2026, 12, 14, 10, 10))
    assert item.reminder.snooze_until is None
    # Next wakeup should now be tomorrow's midnight reset (00:00:01)
    assert compute_next_wakeup(state, _local_dt(2026, 12, 14, 10, 11)) == _local_dt(
        2026, 12, 15, 0, 0, 1
    )
