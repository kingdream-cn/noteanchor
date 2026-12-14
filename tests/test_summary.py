"""Tests for v0.3.0 daily/weekly summary engine, daily_logs compatibility, and SummaryDialog."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    AppState,
    DailyCompletionRecord,
    NoteTab,
    ReminderConfig,
    TodoItem,
    create_default_state,
)
from noteanchor.storage import StateStorage
from noteanchor.summary import (
    append_new_completions_to_draft,
    build_daily_summary,
    build_weekly_summary,
    clean_task_title,
    find_unsynced_completions,
)
from noteanchor.ui.summary_dialog import SummaryDialog


def _local_dt(y: int, m: int, d: int, h: int = 18, mi: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_clean_task_title_strips_manual_numbers_but_keeps_times_and_dates() -> None:
    assert clean_task_title("1.两道算法题") == "两道算法题"
    assert clean_task_title("2、整理第七周测试题") == "整理第七周测试题"
    assert clean_task_title("（3）了解元创兴的比赛") == "了解元创兴的比赛"
    assert clean_task_title("- 提交日报") == "提交日报"
    # Must NOT strip timestamps or ISO dates
    assert clean_task_title("18:00 提交日报") == "18:00 提交日报"
    assert clean_task_title("2026-12-14 评审方案") == "2026-12-14 评审方案"


def test_backward_compatibility_with_v020_json_without_daily_logs(tmp_path: Path) -> None:
    legacy_payload = {
        "schema_version": 1,
        "last_reset_date": "2026-12-14",
        "settings": {"window_mode": "desktop"},
        "tabs": [
            {
                "id": "tab1",
                "title": "今日任务",
                "tab_type": "todo",
                "color": "sky",
                "items": [
                    {
                        "id": "i1",
                        "text": "1.完成老版本迁移测试",
                        "completed": True,
                        "completed_at": "2026-12-14T15:00:00+08:00",
                    }
                ],
            }
        ],
    }
    storage = StateStorage(data_dir=tmp_path)
    storage.ensure_dirs()
    storage.data_file.write_text(json.dumps(legacy_payload), encoding="utf-8")

    res = storage.load()
    assert res.recovered_from is None
    assert res.state.daily_logs == {}

    # Backfill should capture today's already-completed legacy item
    now = _local_dt(2026, 12, 14, 18, 0)
    assert res.state.backfill_today_completions(now) is True
    assert len(res.state.daily_logs["2026-12-14"].completed) == 1
    assert res.state.daily_logs["2026-12-14"].completed[0].item_id == "i1"


def test_daily_and_weekly_summary_survives_clear_completed_and_uncheck() -> None:
    now_mon = _local_dt(2026, 12, 14, 18, 0)  # Monday
    now_tue = _local_dt(2026, 12, 15, 18, 0)  # Tuesday

    i1 = TodoItem(text="1.两道算法题", completed=True, completed_at=now_mon.isoformat())
    i2 = TodoItem(text="2.整理八界决赛作品", completed=True, completed_at=now_mon.isoformat())
    i3 = TodoItem(text="3.深度了解团队协作", completed=False)
    tab = NoteTab(title="今日任务", tab_type="todo", items=[i1, i2, i3])
    state = AppState(last_reset_date="2026-12-14", tabs=[tab])

    state.record_completion(tab, i1, now_mon)
    state.record_completion(tab, i2, now_mon)

    # User unchecks i2 -> removed from today's log; checks again -> re-added cleanly
    state.unrecord_completion(i2.id, now_mon)
    assert len(state.daily_logs["2026-12-14"].completed) == 1
    state.record_completion(tab, i2, now_mon)
    assert len(state.daily_logs["2026-12-14"].completed) == 2

    # User clears completed items at noon (soft-delete) -> daily log STILL preserves them!
    i1.deleted_at = now_mon.isoformat()
    i2.deleted_at = now_mon.isoformat()

    daily_md = build_daily_summary(state, "2026-12-14", format_mode="markdown", now=now_mon)
    assert daily_md.completed_count == 2
    assert daily_md.pending_count == 1
    assert "1. **两道算法题**：" in daily_md.text
    assert "2. **整理八界决赛作品**：" in daily_md.text
    assert "1. **1." not in daily_md.text
    assert "#### 明日待续" in daily_md.text
    assert "- 深度了解团队协作" in daily_md.text

    daily_plain = build_daily_summary(state, "2026-12-14", format_mode="plain", now=now_mon)
    assert "今日共完成 2 项任务" in daily_plain.text
    assert "两道算法题、整理八界决赛作品" in daily_plain.text

    # Add a Tuesday completion and build weekly summary (Mon 12-14 ~ Sun 12-20)
    i4 = TodoItem(text="排查雷达数据断流原因", completed=True, completed_at=now_tue.isoformat())
    tab.items.append(i4)
    state.record_completion(tab, i4, now_tue)

    weekly = build_weekly_summary(state, "2026-12-15", format_mode="markdown", now=now_tue)
    assert weekly.completed_count == 3
    assert "12-14 ～ 12-20" in weekly.header_label
    assert "#### 周一（12-14）" in weekly.text
    assert "#### 周二（12-15）" in weekly.text
    assert "排查雷达数据断流原因" in weekly.text


def test_append_new_completions_preserves_user_edits_without_duplicates() -> None:
    existing = (
        "### 每日总结（2026-12-14 周一）\n\n"
        "今日共完成 1 项任务。\n\n"
        "#### 今日完成\n"
        "1. **两道算法题**：完成了动态规划和双指针两题，AC 通过。\n\n"
        "#### 明日待续\n"
        "- 准备测试题"
    )
    rec1 = DailyCompletionRecord("a", "t1", "今日任务", "1.两道算法题")
    rec2 = DailyCompletionRecord("b", "t1", "今日任务", "2.调整蛇形路线间距")

    unsynced = find_unsynced_completions([rec1, rec2], ["a"])
    assert [r.item_id for r in unsynced] == ["b"]

    merged = append_new_completions_to_draft(existing, unsynced, format_mode="markdown")
    assert "完成了动态规划和双指针两题，AC 通过。" in merged
    assert "2. **调整蛇形路线间距**：" in merged
    assert merged.index("2. **调整蛇形路线间距**：") < merged.index("#### 明日待续")


def test_summary_dialog_draft_persistence_and_append(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = state.active_tabs()[0]
    i1 = TodoItem(text="完成算法题", completed=True)
    tab.items.append(i1)
    state.record_completion(tab, i1)
    storage.save(state, create_backup=False)

    dlg = SummaryDialog(
        get_state=lambda: state,
        save_state=lambda: storage.save(state),
        current_tab_id=tab.id,
        current_tab_title=tab.title,
    )
    assert "完成算法题" in dlg._editor.toPlainText()

    # User edits draft manually and persists
    custom_text = dlg._editor.toPlainText() + "\n补充细节：全部用例通过。"
    dlg._editor.setPlainText(custom_text)
    dlg._persist_custom_draft()

    # Later user completes another task -> reopening dialog offers unsynced append banner
    i2 = TodoItem(text="提交周报", completed=True)
    tab.items.append(i2)
    state.record_completion(tab, i2)
    dlg.close()

    dlg2 = SummaryDialog(
        get_state=lambda: state,
        save_state=lambda: storage.save(state),
        current_tab_id=tab.id,
        current_tab_title=tab.title,
    )
    assert "补充细节：全部用例通过。" in dlg2._editor.toPlainText()
    assert not dlg2._sync_banner.isHidden()

    # Click append -> adds i2 without wiping user's custom details, banner hides
    dlg2._on_append_unsynced()
    assert "补充细节：全部用例通过。" in dlg2._editor.toPlainText()
    assert "提交周报" in dlg2._editor.toPlainText()
    assert dlg2._sync_banner.isHidden()
    dlg2.close()


def test_cli_summary_flag_parses_cleanly() -> None:
    from noteanchor.app import parse_args

    args = parse_args(["--summary"])
    assert args.summary is True
    assert args.toggle is False
    assert args.hide is False
