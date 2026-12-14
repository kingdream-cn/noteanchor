"""Pure local daily and weekly task summary generator for NoteAnchor."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import List, Optional, Tuple

from noteanchor.models import (
    AppState,
    DailyCompletionRecord,
    TodoItem,
    WEEKDAY_LABELS,
    local_now,
    today_local_str,
)

# Strip duplicate manual prefixes such as "1.", "2、", "(3)", "（4）", "- ", "• "
# without touching timestamps like "18:00 ..." or dates like "2026-12-14 ...".
_LEADING_INDEX_RE = re.compile(
    r"^\s*(?:[\(\（]\d{1,2}[\)\）]\s*|\d{1,2}[\.\、\)\）]\s*|[-•*]\s+|[①②③④⑤⑥⑦⑧⑨⑩]\s*)"
)
_NUMBERED_LINE_RE = re.compile(r"^\s*(\d+)\.\s+")


@dataclass(frozen=True)
class SummaryDraft:
    text: str
    completed_ids: List[str]
    completed_count: int
    pending_count: int
    header_label: str


def clean_task_title(text: str) -> str:
    """Remove redundant manual numbering prefix while keeping meaningful text intact."""
    stripped = text.strip()
    if not stripped:
        return ""
    cleaned = _LEADING_INDEX_RE.sub("", stripped, count=1).strip()
    return cleaned or stripped


def parse_ymd(date_ymd: str) -> date:
    return datetime.strptime(date_ymd, "%Y-%m-%d").date()


def format_date_with_weekday(date_ymd: str) -> str:
    d = parse_ymd(date_ymd)
    wd = WEEKDAY_LABELS[d.weekday()]
    return f"{date_ymd} 周{wd}"


def week_bounds(anchor_ymd: str) -> Tuple[date, date]:
    """Return (Monday, Sunday) local dates containing anchor_ymd."""
    d = parse_ymd(anchor_ymd)
    monday = d - timedelta(days=d.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def get_day_completed_records(
    state: AppState,
    date_ymd: str,
    *,
    scope_tab_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> List[DailyCompletionRecord]:
    """Collect deduplicated completed records for a specific local date."""
    records: List[DailyCompletionRecord] = []
    seen: set[str] = set()

    log = state.daily_logs.get(date_ymd)
    if log is not None:
        for rec in log.completed:
            if scope_tab_id and rec.tab_id != scope_tab_id:
                continue
            if rec.item_id not in seen:
                records.append(rec)
                seen.add(rec.item_id)

    # For today, also include any checked tasks completed today that haven't been logged yet.
    today = today_local_str(now)
    if date_ymd == today:
        for tab in state.active_tabs():
            if tab.tab_type != "todo":
                continue
            if scope_tab_id and tab.id != scope_tab_id:
                continue
            for item in tab.active_items():
                if not item.completed or item.id in seen:
                    continue
                stamp = item.completed_at or item.updated_at or ""
                if stamp.startswith(today):
                    records.append(
                        DailyCompletionRecord(
                            item_id=item.id,
                            tab_id=tab.id,
                            tab_title=tab.title,
                            text=item.text,
                            completed_at=stamp,
                        )
                    )
                    seen.add(item.id)

    return records


def get_pending_items(
    state: AppState,
    *,
    scope_tab_id: Optional[str] = None,
) -> List[Tuple[str, TodoItem]]:
    pending: List[Tuple[str, TodoItem]] = []
    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        if scope_tab_id and tab.id != scope_tab_id:
            continue
        for item in tab.active_items():
            if not item.completed:
                pending.append((tab.title, item))
    return pending


def _format_overview_sentence(
    titles: List[str],
    pending_count: int,
    *,
    period_word: str = "今日",
    include_pending_hint: bool = True,
) -> str:
    n = len(titles)
    if n == 0:
        base = f"{period_word}暂未记录已完成的任务。"
    elif n == 1:
        base = f"{period_word}共完成 1 项任务：「{titles[0]}」。"
    elif n <= 3:
        joined = "、".join(titles)
        base = f"{period_word}共完成 {n} 项任务，主要推进了{joined}。"
    else:
        head = "、".join(titles[:3])
        base = f"{period_word}共完成 {n} 项任务，重点推进了{head}等事项。"

    if include_pending_hint and pending_count > 0:
        return f"{base}目前还有 {pending_count} 项待办待后续推进。"
    return base


def build_daily_summary(
    state: AppState,
    date_ymd: Optional[str] = None,
    *,
    format_mode: str = "markdown",  # "markdown" or "plain"
    scope_tab_id: Optional[str] = None,
    include_pending: bool = True,
    now: Optional[datetime] = None,
) -> SummaryDraft:
    current = now if now is not None else local_now()
    today = today_local_str(current)
    target_ymd = date_ymd or today
    is_today = target_ymd == today

    records = get_day_completed_records(
        state, target_ymd, scope_tab_id=scope_tab_id, now=current
    )
    titles = [clean_task_title(r.text) for r in records if clean_task_title(r.text)]
    pending = get_pending_items(state, scope_tab_id=scope_tab_id) if (is_today and include_pending) else []

    period_word = "今日" if is_today else f"{target_ymd}"
    overview = _format_overview_sentence(
        titles,
        len(pending),
        period_word=period_word,
        include_pending_hint=(is_today and include_pending),
    )
    header_label = format_date_with_weekday(target_ymd)

    if format_mode == "plain":
        lines = [overview]
        if len(titles) > 3:
            lines.append("全部完成项：" + "；".join(titles) + "。")
        if pending:
            pend_titles = [clean_task_title(it.text) for _, it in pending if clean_task_title(it.text)]
            if pend_titles:
                lines.append("待续事项：" + "、".join(pend_titles) + "。")
        text = "\n".join(lines)
    else:
        lines = [f"### 每日总结（{header_label}）", "", overview]
        lines.extend(["", "#### 今日完成" if is_today else "#### 当日完成"])
        if titles:
            for idx, title in enumerate(titles, start=1):
                lines.append(f"{idx}. **{title}**：")
        else:
            lines.append("- （暂无已完成项，可在此手动补充）")

        if pending:
            lines.extend(["", "#### 明日待续"])
            for _, item in pending:
                t = clean_task_title(item.text)
                if t:
                    lines.append(f"- {t}")
        text = "\n".join(lines)

    return SummaryDraft(
        text=text,
        completed_ids=[r.item_id for r in records],
        completed_count=len(records),
        pending_count=len(pending),
        header_label=header_label,
    )


def build_weekly_summary(
    state: AppState,
    anchor_date_ymd: Optional[str] = None,
    *,
    format_mode: str = "markdown",
    scope_tab_id: Optional[str] = None,
    include_pending: bool = True,
    now: Optional[datetime] = None,
) -> SummaryDraft:
    current = now if now is not None else local_now()
    anchor = anchor_date_ymd or today_local_str(current)
    monday, sunday = week_bounds(anchor)
    header_label = f"{monday.strftime('%m-%d')} ～ {sunday.strftime('%m-%d')}"

    day_buckets: List[Tuple[str, List[DailyCompletionRecord]]] = []
    all_titles: List[str] = []
    all_ids: List[str] = []

    for offset in range(7):
        day_d = monday + timedelta(days=offset)
        day_ymd = day_d.strftime("%Y-%m-%d")
        recs = get_day_completed_records(
            state, day_ymd, scope_tab_id=scope_tab_id, now=current
        )
        if recs:
            day_buckets.append((day_ymd, recs))
            for r in recs:
                all_ids.append(r.item_id)
                t = clean_task_title(r.text)
                if t:
                    all_titles.append(t)

    pending = get_pending_items(state, scope_tab_id=scope_tab_id) if include_pending else []

    if not all_titles:
        overview = f"本周（{header_label}）暂未记录已完成的任务。"
    elif len(all_titles) <= 3:
        overview = (
            f"本周（{header_label}）共在 {len(day_buckets)} 天内完成 {len(all_titles)} 项任务，"
            f"主要完成了{'、'.join(all_titles)}。"
        )
    else:
        overview = (
            f"本周（{header_label}）共在 {len(day_buckets)} 天内完成 {len(all_titles)} 项任务，"
            f"重点推进了{'、'.join(all_titles[:3])}等工作。"
        )

    if include_pending and pending:
        overview += f"当前还有 {len(pending)} 项待办待下阶段跟进。"

    if format_mode == "plain":
        lines = [overview]
        for day_ymd, recs in day_buckets:
            d = parse_ymd(day_ymd)
            wd = WEEKDAY_LABELS[d.weekday()]
            day_titles = [clean_task_title(r.text) for r in recs if clean_task_title(r.text)]
            if day_titles:
                lines.append(f"周{wd}（{d.strftime('%m-%d')}）：" + "；".join(day_titles) + "。")
        if pending:
            pend_titles = [clean_task_title(it.text) for _, it in pending if clean_task_title(it.text)]
            if pend_titles:
                lines.append("下周待续：" + "、".join(pend_titles) + "。")
        text = "\n".join(lines)
    else:
        lines = [f"### 本周总结（{header_label}）", "", overview]
        if day_buckets:
            for day_ymd, recs in day_buckets:
                d = parse_ymd(day_ymd)
                wd = WEEKDAY_LABELS[d.weekday()]
                lines.extend(["", f"#### 周{wd}（{d.strftime('%m-%d')}）"])
                for idx, rec in enumerate(recs, start=1):
                    t = clean_task_title(rec.text)
                    if t:
                        lines.append(f"{idx}. **{t}**：")
        else:
            lines.extend(["", "- （本周暂无已完成记录）"])

        if pending:
            lines.extend(["", "#### 未完成 / 下周待续"])
            for _, item in pending:
                t = clean_task_title(item.text)
                if t:
                    lines.append(f"- {t}")
        text = "\n".join(lines)

    return SummaryDraft(
        text=text,
        completed_ids=all_ids,
        completed_count=len(all_ids),
        pending_count=len(pending),
        header_label=header_label,
    )


def find_unsynced_completions(
    records: List[DailyCompletionRecord],
    synced_item_ids: List[str],
) -> List[DailyCompletionRecord]:
    synced = set(synced_item_ids)
    return [r for r in records if r.item_id not in synced]


def append_new_completions_to_draft(
    existing_draft: str,
    new_records: List[DailyCompletionRecord],
    *,
    format_mode: str = "markdown",
) -> str:
    """Append newly completed tasks into an edited draft without overwriting user notes."""
    titles = [clean_task_title(r.text) for r in new_records if clean_task_title(r.text)]
    if not titles:
        return existing_draft

    if format_mode == "plain":
        addition = "补充完成：" + "、".join(titles) + "。"
        base = existing_draft.rstrip()
        return f"{base}\n{addition}" if base else addition

    lines = existing_draft.splitlines()
    # Find highest existing numbered bullet and optional "#### 明日待续" insertion point.
    max_num = 0
    insert_at: Optional[int] = None
    for i, line in enumerate(lines):
        m = _NUMBERED_LINE_RE.match(line)
        if m:
            max_num = max(max_num, int(m.group(1)))
        if insert_at is None and line.strip().startswith("#### 明日待续"):
            insert_at = i

    appended_lines = [
        f"{max_num + offset}. **{title}**："
        for offset, title in enumerate(titles, start=1)
    ]

    if insert_at is not None:
        # Insert right before the blank line preceding "#### 明日待续".
        pos = insert_at
        while pos > 0 and lines[pos - 1].strip() == "":
            pos -= 1
        new_lines = lines[:pos] + appended_lines + [""] + lines[insert_at:]
        return "\n".join(new_lines)

    base = existing_draft.rstrip()
    joined = "\n".join(appended_lines)
    return f"{base}\n{joined}" if base else joined
