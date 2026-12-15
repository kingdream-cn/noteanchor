"""Pure local daily and weekly task summary generator for NoteAnchor."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import List, Optional, Sequence, Set, Tuple

from noteanchor.models import (
    AppState,
    DailyCompletionRecord,
    DailyProgressRecord,
    TodoItem,
    WEEKDAY_LABELS,
    format_scheduled_badge,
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
    in_progress_count: int = 0
    tomorrow_count: int = 0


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
    seen: Set[str] = set()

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


def get_day_progress_records(
    state: AppState,
    date_ymd: str,
    *,
    exclude_item_ids: Sequence[str] = (),
    scope_tab_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> List[DailyProgressRecord]:
    """Collect in-progress long-term tasks that made progress on date_ymd (< 100%)."""
    excluded = set(exclude_item_ids)
    records: List[DailyProgressRecord] = []
    seen: Set[str] = set()

    log = state.daily_logs.get(date_ymd)
    if log is not None:
        for rec in log.progress_updates:
            if scope_tab_id and rec.tab_id != scope_tab_id:
                continue
            if rec.item_id in excluded or rec.item_id in seen:
                continue
            if rec.percent >= 100:
                continue
            records.append(rec)
            seen.add(rec.item_id)

    # For today, also pick up live in-progress items updated today not yet in log.
    today = today_local_str(now)
    if date_ymd == today:
        for tab in state.active_tabs():
            if tab.tab_type != "todo":
                continue
            if scope_tab_id and tab.id != scope_tab_id:
                continue
            for item in tab.active_items():
                if item.completed or not item.progress.enabled:
                    continue
                if item.id in excluded or item.id in seen:
                    continue
                if item.progress.last_updated_date == today and item.progress.percent() < 100:
                    records.append(
                        DailyProgressRecord(
                            item_id=item.id,
                            tab_id=tab.id,
                            tab_title=tab.title,
                            text=item.text,
                            mode=item.progress.mode,
                            current=item.progress.normalized_current(),
                            target=item.progress.normalized_target(),
                            unit=item.progress.unit.strip(),
                            percent=item.progress.percent(),
                            updated_at=item.updated_at,
                        )
                    )
                    seen.add(item.id)

    return records


def get_pending_items(
    state: AppState,
    *,
    scope_tab_id: Optional[str] = None,
    now: Optional[datetime] = None,
    include_future: bool = False,
) -> List[Tuple[str, TodoItem]]:
    today = today_local_str(now)
    pending: List[Tuple[str, TodoItem]] = []
    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        if scope_tab_id and tab.id != scope_tab_id:
            continue
        for item in tab.active_items():
            if item.completed:
                continue
            if not include_future and item.is_scheduled_future(today):
                continue
            pending.append((tab.title, item))
    return pending


def get_tomorrow_items(
    state: AppState,
    *,
    scope_tab_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> List[Tuple[str, TodoItem]]:
    today = today_local_str(now)
    planned: List[Tuple[str, TodoItem]] = []
    for tab in state.active_tabs():
        if tab.tab_type != "todo":
            continue
        if scope_tab_id and tab.id != scope_tab_id:
            continue
        for item in tab.active_items():
            if not item.completed and item.is_scheduled_future(today):
                planned.append((tab.title, item))
    planned.sort(key=lambda pair: pair[1].scheduled_date or "")
    return planned


def _format_overview_sentence(
    titles: List[str],
    progress_records: List[DailyProgressRecord],
    today_pending_count: int,
    tomorrow_count: int,
    *,
    period_word: str = "今日",
    include_pending_hint: bool = True,
    future_label: str = "明日任务",
) -> str:
    n = len(titles)
    p_count = len(progress_records)

    if n == 0 and p_count == 0:
        base = f"{period_word}暂未记录已完成的任务。"
    elif n == 0 and p_count > 0:
        prog_bits = [
            f"{clean_task_title(r.text)}（{r.summary_label()}）"
            for r in progress_records[:2]
            if clean_task_title(r.text)
        ]
        suffix = "等" if p_count > 2 else ""
        base = f"{period_word}重点推进了 {p_count} 项长期任务：{'、'.join(prog_bits)}{suffix}。"
    elif n == 1:
        base = f"{period_word}共完成 1 项任务：「{titles[0]}」。"
    elif n <= 3:
        joined = "、".join(titles)
        base = f"{period_word}共完成 {n} 项任务，主要推进了{joined}。"
    else:
        head = "、".join(titles[:3])
        base = f"{period_word}共完成 {n} 项任务，重点推进了{head}等事项。"

    if n > 0 and p_count > 0:
        prog_bits = [
            f"{clean_task_title(r.text)} {r.percent}%"
            for r in progress_records[:2]
            if clean_task_title(r.text)
        ]
        if prog_bits:
            extra = "等" if p_count > 2 else ""
            base += f"另有 {p_count} 项长期任务推进中（{'、'.join(prog_bits)}{extra}）。"

    if include_pending_hint:
        if tomorrow_count > 0 and today_pending_count > 0:
            base += f"已规划{future_label} {tomorrow_count} 项，另有 {today_pending_count} 项待续。"
        elif tomorrow_count > 0:
            base += f"已规划{future_label} {tomorrow_count} 项。"
        elif today_pending_count > 0:
            base += f"目前还有 {today_pending_count} 项待办待后续推进。"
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
    completed_ids = [r.item_id for r in records]
    titles = [clean_task_title(r.text) for r in records if clean_task_title(r.text)]

    progress_records = get_day_progress_records(
        state,
        target_ymd,
        exclude_item_ids=completed_ids,
        scope_tab_id=scope_tab_id,
        now=current,
    )

    tomorrow_items = (
        get_tomorrow_items(state, scope_tab_id=scope_tab_id, now=current)
        if (is_today and include_pending)
        else []
    )
    today_pending = (
        get_pending_items(state, scope_tab_id=scope_tab_id, now=current, include_future=False)
        if (is_today and include_pending)
        else []
    )

    tomorrow_ymd = (current + timedelta(days=1)).strftime("%Y-%m-%d")
    has_later_future = any(
        it.scheduled_date and it.scheduled_date > tomorrow_ymd for _, it in tomorrow_items
    )

    period_word = "今日" if is_today else f"{target_ymd}"
    overview = _format_overview_sentence(
        titles,
        progress_records,
        len(today_pending),
        len(tomorrow_items),
        period_word=period_word,
        include_pending_hint=(is_today and include_pending),
        future_label="后续计划" if has_later_future else "明日任务",
    )
    header_label = format_date_with_weekday(target_ymd)

    if format_mode == "plain":
        lines = [overview]
        if len(titles) > 3:
            lines.append("全部完成项：" + "；".join(titles) + "。")
        if progress_records and len(titles) > 0:
            p_list = [
                f"{clean_task_title(r.text)}（{r.summary_label()}）"
                for r in progress_records
                if clean_task_title(r.text)
            ]
            if p_list:
                lines.append("长期任务进展：" + "；".join(p_list) + "。")
        if tomorrow_items:
            tm_titles = [clean_task_title(it.text) for _, it in tomorrow_items if clean_task_title(it.text)]
            if tm_titles:
                lines.append("明日计划：" + "、".join(tm_titles) + "。")
        if today_pending:
            pend_titles = [clean_task_title(it.text) for _, it in today_pending if clean_task_title(it.text)]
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

        if progress_records:
            lines.extend(["", "#### 进行中（长期任务）"])
            for rec in progress_records:
                t = clean_task_title(rec.text)
                if t:
                    lines.append(f"- **{t}**（当前进度 {rec.summary_label()}）：")

        future_heading = "#### 明日及后续计划" if has_later_future else "#### 明日计划"

        def _format_future_bullet(item: TodoItem) -> str:
            t = clean_task_title(item.text)
            if not t:
                return ""
            if item.scheduled_date and item.scheduled_date > tomorrow_ymd:
                badge = format_scheduled_badge(item.scheduled_date, today)
                return f"- [{badge}] {t}"
            return f"- {t}"

        if tomorrow_items and today_pending:
            lines.extend(["", future_heading])
            for _, item in tomorrow_items:
                bullet = _format_future_bullet(item)
                if bullet:
                    lines.append(bullet)
            lines.extend(["", "#### 今日未完成（顺延）"])
            for _, item in today_pending:
                t = clean_task_title(item.text)
                if t:
                    prog_note = f"（进度 {item.progress.compact_label()}）" if item.progress.enabled else ""
                    lines.append(f"- {t}{prog_note}")
        elif tomorrow_items:
            lines.extend(["", future_heading])
            for _, item in tomorrow_items:
                bullet = _format_future_bullet(item)
                if bullet:
                    lines.append(bullet)
        elif today_pending:
            lines.extend(["", "#### 明日待续"])
            for _, item in today_pending:
                t = clean_task_title(item.text)
                if t:
                    prog_note = f"（进度 {item.progress.compact_label()}）" if item.progress.enabled else ""
                    lines.append(f"- {t}{prog_note}")
        text = "\n".join(lines)

    return SummaryDraft(
        text=text,
        completed_ids=completed_ids,
        completed_count=len(records),
        pending_count=len(today_pending),
        header_label=header_label,
        in_progress_count=len(progress_records),
        tomorrow_count=len(tomorrow_items),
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
    weekly_progress_by_id: dict[str, DailyProgressRecord] = {}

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
        day_progs = get_day_progress_records(
            state, day_ymd, scope_tab_id=scope_tab_id, now=current
        )
        for p in day_progs:
            weekly_progress_by_id[p.item_id] = p

    completed_id_set = set(all_ids)
    weekly_progress = [
        p for pid, p in weekly_progress_by_id.items() if pid not in completed_id_set and p.percent < 100
    ]

    pending = (
        get_pending_items(state, scope_tab_id=scope_tab_id, now=current, include_future=True)
        if include_pending
        else []
    )

    if not all_titles and not weekly_progress:
        overview = f"本周（{header_label}）暂未记录已完成的任务。"
    elif not all_titles and weekly_progress:
        p_bits = [f"{clean_task_title(r.text)}（{r.summary_label()}）" for r in weekly_progress[:2]]
        overview = f"本周（{header_label}）重点推进了 {len(weekly_progress)} 项长期任务：{'、'.join(p_bits)}。"
    elif len(all_titles) <= 3:
        overview = (
            f"本周（{header_label}）共在 {len(day_buckets)} 天内完成 {len(all_titles)} 项任务，"
            f"主要推进了{'、'.join(all_titles)}。"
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
        if weekly_progress:
            p_list = [f"{clean_task_title(r.text)}（{r.summary_label()}）" for r in weekly_progress]
            lines.append("长期任务进展：" + "；".join(p_list) + "。")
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

        if weekly_progress:
            lines.extend(["", "#### 进行中（长期任务）"])
            for rec in weekly_progress:
                t = clean_task_title(rec.text)
                if t:
                    lines.append(f"- **{t}**（当前进度 {rec.summary_label()}）：")

        if pending:
            lines.extend(["", "#### 未完成 / 下周待续"])
            for _, item in pending:
                t = clean_task_title(item.text)
                if t:
                    prog_note = f"（进度 {item.progress.compact_label()}）" if item.progress.enabled else ""
                    lines.append(f"- {t}{prog_note}")
        text = "\n".join(lines)

    return SummaryDraft(
        text=text,
        completed_ids=all_ids,
        completed_count=len(all_ids),
        pending_count=len(pending),
        header_label=header_label,
        in_progress_count=len(weekly_progress),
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
    # Find highest existing numbered bullet and first post-completion section header.
    max_num = 0
    insert_at: Optional[int] = None
    next_section_prefixes = (
        "#### 进行中",
        "#### 明日计划",
        "#### 明日及后续计划",
        "#### 明日待续",
        "#### 今日未完成",
    )
    for i, line in enumerate(lines):
        m = _NUMBERED_LINE_RE.match(line)
        if m:
            max_num = max(max_num, int(m.group(1)))
        if insert_at is None and line.strip().startswith(next_section_prefixes):
            insert_at = i

    appended_lines = [
        f"{max_num + offset}. **{title}**："
        for offset, title in enumerate(titles, start=1)
    ]

    if insert_at is not None:
        pos = insert_at
        while pos > 0 and lines[pos - 1].strip() == "":
            pos -= 1
        new_lines = lines[:pos] + appended_lines + [""] + lines[insert_at:]
        return "\n".join(new_lines)

    base = existing_draft.rstrip()
    joined = "\n".join(appended_lines)
    return f"{base}\n{joined}" if base else joined
