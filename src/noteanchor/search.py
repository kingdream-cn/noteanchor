"""Fast cross-tab search and reminder aggregation for NoteAnchor."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

from noteanchor.models import (
    AppState,
    NoteTab,
    PRIORITY_LABELS,
    TodoItem,
    format_scheduled_badge,
    local_now,
    today_local_str,
)
from noteanchor.recurrence import is_item_overdue, next_trigger_for_item


@dataclass(frozen=True)
class SearchHit:
    kind: str  # "todo" or "note"
    tab_id: str
    tab_title: str
    tab_color: str
    item_id: Optional[str]
    title_text: str
    snippet: str = ""
    completed: bool = False
    reminder_badge: str = ""
    overdue: bool = False
    next_trigger_at: Optional[datetime] = None


def _extract_note_snippet(content: str, needle_lower: str) -> str:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return "（空白便签）"
    if not needle_lower:
        first = lines[0]
        return first if len(first) <= 46 else first[:45] + "…"
    for line in lines:
        if needle_lower in line.lower():
            return line if len(line) <= 50 else line[:49] + "…"
    first = lines[0]
    return first if len(first) <= 46 else first[:45] + "…"


def _extract_task_note_snippet(note: str, needle_lower: str) -> str:
    lines = [line.strip() for line in note.splitlines() if line.strip()]
    if not lines:
        return ""
    chosen = lines[0]
    if needle_lower:
        for line in lines:
            if needle_lower in line.lower():
                chosen = line
                break
    return chosen if len(chosen) <= 32 else chosen[:31] + "…"


def count_active_reminders(state: AppState) -> int:
    count = 0
    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        for item in tab.active_items():
            if item.reminder.enabled or bool(item.reminder.snooze_until):
                count += 1
    return count


def search_workspace(
    state: AppState,
    query: str = "",
    *,
    filter_mode: str = "all",  # "all", "reminders", "pending"
    now: Optional[datetime] = None,
) -> List[SearchHit]:
    """Search across all active tabs & todo items, or list all scheduled reminders."""
    current = now if now is not None else local_now()
    if current.tzinfo is None:
        current = current.astimezone()
    needle = query.strip().lower()
    today_str = today_local_str(current)
    tomorrow_str = (current + timedelta(days=1)).strftime("%Y-%m-%d")
    hits: List[SearchHit] = []

    for tab in state.active_tabs():
        tab_title_match = bool(needle) and (needle in tab.title.lower())

        if tab.tab_type == "todo":
            for item in tab.active_items():
                has_rem = item.reminder.enabled or bool(item.reminder.snooze_until)
                if filter_mode == "reminders" and not has_rem:
                    continue
                if filter_mode == "pending" and item.completed:
                    continue

                rem_badge = item.reminder.summary_text() if item.reminder.enabled else ""
                if item.reminder.snooze_until and not item.completed:
                    try:
                        sdt = datetime.fromisoformat(item.reminder.snooze_until).astimezone()
                        rem_badge = f"稍后至 {sdt.strftime('%H:%M')}"
                    except ValueError:
                        pass

                if needle:
                    extra_tags = []
                    if item.is_scheduled_future(today_str) and item.scheduled_date:
                        extra_tags.extend(
                            [
                                "明日计划",
                                "后续计划",
                                "排期",
                                item.scheduled_date,
                                format_scheduled_badge(item.scheduled_date, today_str),
                            ]
                        )
                    if item.priority in ("urgent", "important"):
                        extra_tags.append(PRIORITY_LABELS[item.priority])
                    if item.progress.enabled:
                        extra_tags.append(item.progress.compact_label())
                    if item.note.strip():
                        extra_tags.append(item.note.strip())
                    haystack = f"{item.text} {tab.title} {rem_badge} {' '.join(extra_tags)}".lower()
                    if needle not in haystack:
                        continue

                snippet_bits = []
                if item.priority in ("urgent", "important"):
                    snippet_bits.append(f"[{PRIORITY_LABELS[item.priority]}]")
                if item.is_scheduled_future(today_str) and item.scheduled_date:
                    parts = item.scheduled_date.split("-")
                    md = f"{parts[1]}-{parts[2]}" if len(parts) == 3 else item.scheduled_date
                    if item.scheduled_date == tomorrow_str:
                        snippet_bits.append(f"明日计划 {md}")
                    else:
                        snippet_bits.append(
                            f"排期 {format_scheduled_badge(item.scheduled_date, today_str)}"
                        )
                if item.progress.enabled:
                    snippet_bits.append(f"进度 {item.progress.compact_label()}")
                if item.note.strip():
                    note_snip = _extract_task_note_snippet(item.note, needle)
                    if note_snip:
                        snippet_bits.append(f"备注：{note_snip}")

                trig = next_trigger_for_item(item, current)
                next_dt = trig[0] if trig is not None else None
                hits.append(
                    SearchHit(
                        kind="todo",
                        tab_id=tab.id,
                        tab_title=tab.title,
                        tab_color=tab.color,
                        item_id=item.id,
                        title_text=item.text,
                        snippet=" · ".join(snippet_bits),
                        completed=item.completed,
                        reminder_badge=rem_badge,
                        overdue=is_item_overdue(item, current),
                        next_trigger_at=next_dt,
                    )
                )
        else:
            if filter_mode in ("reminders", "pending"):
                continue
            content_match = (not needle) or (needle in tab.content.lower()) or tab_title_match
            if not content_match:
                continue
            hits.append(
                SearchHit(
                    kind="note",
                    tab_id=tab.id,
                    tab_title=tab.title,
                    tab_color=tab.color,
                    item_id=None,
                    title_text=tab.title,
                    snippet=_extract_note_snippet(tab.content, needle),
                )
            )

    if filter_mode == "reminders":
        # Sort reminders chronologically: upcoming uncompleted first, then completed/expired.
        far_future = datetime.max.replace(tzinfo=current.tzinfo)
        hits.sort(key=lambda h: (h.completed, h.next_trigger_at or far_future, h.title_text))
    else:
        # Pending todos first, then notes, then completed todos.
        def _sort_key(h: SearchHit):
            if h.kind == "todo" and not h.completed:
                return (0, h.tab_title)
            if h.kind == "note":
                return (1, h.tab_title)
            return (2, h.tab_title)

        hits.sort(key=_sort_key)

    return hits
