"""Local-time recurrence calculations, midnight rollover, and wake-up planning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from noteanchor.models import AppState, NoteTab, TodoItem, local_now, now_iso, today_local_str


@dataclass
class DueReminder:
    tab_id: str
    tab_title: str
    item: TodoItem
    slot_key: str
    scheduled_at: datetime
    is_snooze: bool = False


def _ensure_local(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return local_now()
    if dt.tzinfo is None:
        return dt.astimezone()
    return dt.astimezone()


def _parse_hm(time_hm: str) -> Tuple[int, int]:
    hour_s, min_s = time_hm.split(":")
    return int(hour_s), int(min_s)


def _matches_repeat_day(repeat: str, weekdays: List[int], day_dt: datetime) -> bool:
    wd = day_dt.weekday()  # 0=Mon .. 6=Sun
    if repeat == "daily":
        return True
    if repeat == "workdays":
        return 0 <= wd <= 4
    if repeat == "weekly":
        return wd in weekdays
    return False


def _make_local_dt(base_day: datetime, hour: int, minute: int) -> datetime:
    return base_day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _slot_key(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def apply_daily_reset(state: AppState, now: Optional[datetime] = None) -> List[str]:
    """Advance daily calendar state at midnight or next launch:

    1. Promote any scheduled future/tomorrow tasks whose scheduled_date <= today into today.
    2. Reset completed recurring todo items once local calendar date advances.
    Returns list of affected item IDs (promoted or reset).
    """
    current = _ensure_local(now)
    today = today_local_str(current)
    date_advanced = state.last_reset_date < today

    affected_ids: List[str] = []
    ts = now_iso(current)

    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        tab_changed = False
        for item in tab.active_items():
            # Always promote tasks whose scheduled_date has arrived (<= today).
            if item.scheduled_date is not None and item.scheduled_date <= today:
                item.scheduled_date = None
                item.updated_at = ts
                affected_ids.append(item.id)
                tab_changed = True

            if not date_advanced:
                continue

            if item.reminder.is_recurring() and item.completed:
                item.completed = False
                item.completed_at = None
                item.updated_at = ts
                if item.id not in affected_ids:
                    affected_ids.append(item.id)
                tab_changed = True
            # Clear stale expired snoozes from previous days for recurring items.
            if item.reminder.is_recurring() and item.reminder.snooze_until:
                try:
                    snooze_dt = datetime.fromisoformat(item.reminder.snooze_until).astimezone()
                    if snooze_dt.strftime("%Y-%m-%d") < today:
                        item.reminder.snooze_until = None
                        tab_changed = True
                except ValueError:
                    item.reminder.snooze_until = None
                    tab_changed = True
        if tab_changed:
            tab.updated_at = ts

    if date_advanced:
        state.last_reset_date = today
    if date_advanced or affected_ids:
        state.updated_at = ts
    return affected_ids


def _parse_snooze(item: TodoItem) -> Optional[datetime]:
    if not item.reminder.snooze_until:
        return None
    try:
        dt = datetime.fromisoformat(item.reminder.snooze_until)
        return _ensure_local(dt)
    except ValueError:
        return None


def next_trigger_for_item(
    item: TodoItem,
    now: Optional[datetime] = None,
    *,
    max_catchup_minutes: int = 30,
) -> Optional[Tuple[datetime, str, bool]]:
    """Compute the next relevant trigger (due now or upcoming) for a todo item.

    Returns (trigger_dt, slot_key, is_snooze) or None.
    """
    current = _ensure_local(now)
    if item.deleted_at is not None or item.completed:
        return None

    # 1. Active snooze takes precedence if earlier or due.
    snooze_dt = _parse_snooze(item)
    snooze_candidate: Optional[Tuple[datetime, str, bool]] = None
    if snooze_dt is not None:
        snooze_slot = f"snooze:{item.reminder.snooze_until}"
        if item.reminder.last_triggered_slot != snooze_slot:
            # Skip snoozes that are stale by > 12 hours (e.g. PC off overnight).
            if current - snooze_dt <= timedelta(hours=12):
                snooze_candidate = (snooze_dt, snooze_slot, True)

    rem = item.reminder
    regular_candidate: Optional[Tuple[datetime, str, bool]] = None

    if rem.enabled:
        hour, minute = _parse_hm(rem.time_hm)
        if rem.repeat == "once":
            date_str = rem.date_ymd or today_local_str(current)
            try:
                y, m, d = (int(p) for p in date_str.split("-"))
                target_dt = current.replace(
                    year=y, month=m, day=d, hour=hour, minute=minute, second=0, microsecond=0
                )
            except ValueError:
                target_dt = _make_local_dt(current, hour, minute)
            slot = _slot_key(target_dt)
            if rem.last_triggered_slot != slot:
                # One-time reminders catch up up to 24h if missed while offline/asleep.
                if current - target_dt <= timedelta(hours=24):
                    regular_candidate = (target_dt, slot, False)
        else:
            # Recurring: daily / workdays / weekly
            if rem.repeat == "weekly" and not rem.weekdays:
                regular_candidate = None
            else:
                min_day_str = item.scheduled_date if item.is_scheduled_future(today_local_str(current)) else None
                start_offset = 0
                if min_day_str:
                    try:
                        min_d = datetime.strptime(min_day_str, "%Y-%m-%d").date()
                        start_offset = max(0, (min_d - current.date()).days)
                    except ValueError:
                        start_offset = 0
                for offset in range(start_offset, start_offset + 8):
                    candidate_day = current + timedelta(days=offset)
                    if min_day_str and candidate_day.strftime("%Y-%m-%d") < min_day_str:
                        continue
                    if not _matches_repeat_day(rem.repeat, rem.weekdays, candidate_day):
                        continue
                    target_dt = _make_local_dt(candidate_day, hour, minute)
                    slot = _slot_key(target_dt)
                    if rem.last_triggered_slot == slot:
                        continue
                    if offset == 0 and target_dt <= current:
                        # Within catch-up window -> trigger now; else move to next occurrence.
                        if current - target_dt <= timedelta(minutes=max_catchup_minutes):
                            regular_candidate = (target_dt, slot, False)
                            break
                        continue
                    regular_candidate = (target_dt, slot, False)
                    break

    if snooze_candidate and regular_candidate:
        return snooze_candidate if snooze_candidate[0] <= regular_candidate[0] else regular_candidate
    return snooze_candidate or regular_candidate


def collect_due_reminders(
    state: AppState,
    now: Optional[datetime] = None,
    *,
    max_catchup_minutes: int = 30,
) -> List[DueReminder]:
    current = _ensure_local(now)
    due: List[DueReminder] = []

    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        for item in tab.active_items():
            trig = next_trigger_for_item(
                item, current, max_catchup_minutes=max_catchup_minutes
            )
            if trig is None:
                continue
            trig_dt, slot, is_snooze = trig
            if trig_dt <= current:
                due.append(
                    DueReminder(
                        tab_id=tab.id,
                        tab_title=tab.title,
                        item=item,
                        slot_key=slot,
                        scheduled_at=trig_dt,
                        is_snooze=is_snooze,
                    )
                )

    due.sort(key=lambda d: d.scheduled_at)
    return due


def mark_reminder_triggered(due: DueReminder, now: Optional[datetime] = None) -> None:
    current = _ensure_local(now)
    if due.is_snooze:
        # Clearing snooze_until prevents re-firing while preserving last_triggered_slot
        # so the base schedule slot for today is not re-triggered inside the catch-up window.
        due.item.reminder.snooze_until = None
    else:
        due.item.reminder.last_triggered_slot = due.slot_key
    due.item.updated_at = now_iso(current)


def schedule_snooze(item: TodoItem, minutes: int = 10, now: Optional[datetime] = None) -> datetime:
    current = _ensure_local(now)
    target = (current + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    if target <= current:
        target = current + timedelta(minutes=minutes)
    item.reminder.snooze_until = now_iso(target)
    item.updated_at = now_iso(current)
    return target


def next_midnight_local(now: Optional[datetime] = None) -> datetime:
    current = _ensure_local(now)
    tomorrow = current + timedelta(days=1)
    return tomorrow.replace(hour=0, minute=0, second=1, microsecond=0)


def compute_next_wakeup(
    state: AppState,
    now: Optional[datetime] = None,
    *,
    max_catchup_minutes: int = 30,
) -> datetime:
    """Compute the earliest future local datetime we need to wake up for."""
    current = _ensure_local(now)
    earliest = next_midnight_local(current)

    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        for item in tab.active_items():
            trig = next_trigger_for_item(
                item, current, max_catchup_minutes=max_catchup_minutes
            )
            if trig is None:
                continue
            trig_dt, _, _ = trig
            if trig_dt <= current:
                return current
            if trig_dt < earliest:
                earliest = trig_dt

    return earliest


def is_item_overdue(item: TodoItem, now: Optional[datetime] = None) -> bool:
    """Returns True if an uncompleted one-time reminder has already passed."""
    if item.completed or not item.reminder.enabled or item.reminder.repeat != "once":
        return False
    if not item.reminder.date_ymd:
        return False
    current = _ensure_local(now)
    try:
        y, m, d = (int(p) for p in item.reminder.date_ymd.split("-"))
        h, mi = _parse_hm(item.reminder.time_hm)
        target = current.replace(year=y, month=m, day=d, hour=h, minute=mi, second=0, microsecond=0)
        return target < current
    except ValueError:
        return False


@dataclass(frozen=True)
class TrayStatusSummary:
    pending_count: int
    next_trigger_at: Optional[datetime]
    next_task_text: str
    tooltip_text: str
    menu_label: str


def build_tray_summary(
    state: AppState,
    now: Optional[datetime] = None,
    *,
    app_name: str = "NoteAnchor 锚记",
) -> TrayStatusSummary:
    """Compute concise tray tooltip and menu status line from current state."""
    current = _ensure_local(now)
    today_str = today_local_str(current)
    tomorrow_str = (current + timedelta(days=1)).strftime("%Y-%m-%d")
    pending_count = 0
    future_count = 0
    has_later_future = False
    earliest_dt: Optional[datetime] = None
    earliest_text = ""

    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        for item in tab.active_items():
            if not item.completed:
                if item.is_scheduled_future(today_str):
                    future_count += 1
                    if item.scheduled_date and item.scheduled_date > tomorrow_str:
                        has_later_future = True
                else:
                    pending_count += 1
            trig = next_trigger_for_item(item, current)
            if trig is None:
                continue
            trig_dt, _, _ = trig
            if earliest_dt is None or trig_dt < earliest_dt:
                earliest_dt = trig_dt
                earliest_text = item.text.strip()

    if pending_count == 0:
        base = "今日待办已全部完成"
        if future_count > 0:
            label = "后续计划" if has_later_future else "明日计划"
            base += f" · {label} {future_count} 项"
    else:
        base = f"剩余 {pending_count} 项待办"

    if earliest_dt is not None:
        if earliest_dt.strftime("%Y-%m-%d") == today_str:
            when = earliest_dt.strftime("%H:%M")
        else:
            when = earliest_dt.strftime("%m-%d %H:%M")
        menu_label = f"{base} · 下次提醒 {when}"
        short_task = (earliest_text[:14] + "…") if len(earliest_text) > 15 else earliest_text
        if short_task:
            tooltip = f"{app_name}\n{menu_label}（{short_task}）"
        else:
            tooltip = f"{app_name}\n{menu_label}"
    else:
        menu_label = base
        tooltip = f"{app_name}\n{base}"

    return TrayStatusSummary(
        pending_count=pending_count,
        next_trigger_at=earliest_dt,
        next_task_text=earliest_text,
        tooltip_text=tooltip,
        menu_label=menu_label,
    )
