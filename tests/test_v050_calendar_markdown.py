"""Tests for v0.5.0 calendar scheduling, Markdown highlighting/preview, and deb metadata."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QApplication

import noteanchor
from noteanchor.markdown_render import MarkdownThemeColors, markdown_to_html
from noteanchor.models import (
    AppState,
    DailyCompletionRecord,
    NoteTab,
    ReminderConfig,
    TodoItem,
    create_default_state,
    format_scheduled_badge,
    format_scheduled_short,
    local_now,
)
from noteanchor.recurrence import (
    apply_daily_reset,
    build_tray_summary,
    next_trigger_for_item,
)
from noteanchor.search import search_workspace
from noteanchor.storage import StateStorage
from noteanchor.summary import append_new_completions_to_draft, build_daily_summary
from noteanchor.ui.calendar_popup import ScheduleCalendarPopup
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.note_view import NoteView
from noteanchor.ui.summary_dialog import SummaryDialog
from noteanchor.ui.theme import get_palette
from noteanchor.window_manager import WindowLayerManager, detect_session


def _local_dt(y: int, m: int, d: int, h: int = 10, mi: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_scheduled_date_formatting_helpers() -> None:
    today = "2026-12-15"
    assert format_scheduled_short(None, today) == "今日"
    assert format_scheduled_short("2026-12-15", today) == "今日"
    assert format_scheduled_short("2026-12-16", today) == "明日"
    assert format_scheduled_short("2026-12-17", today) == "后天"
    assert format_scheduled_short("2026-12-20", today) == "12-20"

    assert format_scheduled_badge("2026-12-16", today) == "明日 12-16"
    assert format_scheduled_badge("2026-12-17", today) == "后天 12-17"
    assert format_scheduled_badge("2026-12-18", today) == "12-18 周五"
    assert format_scheduled_badge("2027-01-05", today) == "2027-01-05 周二"


def test_far_future_calendar_scheduling_recurrence_rollover_summary_and_search() -> None:
    now_tue = _local_dt(2026, 12, 15, 11, 0)
    now_fri = _local_dt(2026, 12, 18, 0, 1)

    tm_item = TodoItem(text="明日复盘接口", scheduled_date="2026-12-16")
    fri_item = TodoItem(text="提交周评审文档", scheduled_date="2026-12-18")
    far_recurring = TodoItem(
        text="下月巡检",
        scheduled_date="2027-01-10",
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="09:30"),
    )
    tab = NoteTab(title="工作清单", tab_type="todo", items=[far_recurring, fri_item, tm_item])
    state = AppState(last_reset_date="2026-12-15", tabs=[tab])

    # Recurring task scheduled 26 days ahead still resolves its exact future trigger!
    trig = next_trigger_for_item(far_recurring, now_tue)
    assert trig is not None
    assert trig[0] == _local_dt(2027, 1, 10, 9, 30)

    # Tray summary distinguishes multi-day future plans
    tray = build_tray_summary(state, now_tue)
    assert tray.pending_count == 0
    assert "后续计划 3 项" in tray.menu_label

    # Daily summary sorts chronologically and annotates post-tomorrow dates
    daily = build_daily_summary(state, "2026-12-15", format_mode="markdown", now=now_tue)
    assert "#### 明日及后续计划" in daily.text
    assert "- 明日复盘接口" in daily.text
    assert "- [12-18 周五] 提交周评审文档" in daily.text
    assert daily.text.index("明日复盘接口") < daily.text.index("提交周评审文档")

    # Appending new completion inserts before #### 明日及后续计划
    appended = append_new_completions_to_draft(
        daily.text,
        [
            DailyCompletionRecord(
                item_id="x1",
                tab_id=tab.id,
                tab_title=tab.title,
                text="修复打包乱码",
                completed_at=now_tue.isoformat(),
            )
        ],
    )
    assert appended.index("修复打包乱码") < appended.index("#### 明日及后续计划")

    # Search finds by future date string
    hits = search_workspace(state, "12-18", now=now_tue)
    assert len(hits) == 1
    assert hits[0].title_text == "提交周评审文档"
    assert "12-18 周五" in hits[0].snippet

    # At Friday 00:01: Dec 16 & Dec 18 promote to today, Jan 10 stays future!
    affected = apply_daily_reset(state, now_fri)
    assert tm_item.id in affected
    assert fri_item.id in affected
    assert far_recurring.id not in affected
    assert tm_item.scheduled_date is None
    assert fri_item.scheduled_date is None
    assert far_recurring.scheduled_date == "2027-01-10"


def test_markdown_renderer_features_and_html_safety() -> None:
    md = "\n".join(
        [
            "# 期末知识点",
            "### 数据交换方式",
            "普通段落包含 **加粗**、*斜体*、~~删除线~~ 与 `inline <tag>`，以及 [文档](https://example.com) 和 [坏链](javascript:alert(1))。",
            "",
            "> [!note] 1.电路交换 (物理电路)",
            "> 以电路连接为目的的交换方式",
            "",
            "- [x] 已完成任务",
            "- [ ] 未完成任务",
            "",
            "| 方式 | 特点 |",
            "| --- | --- |",
            "| 分组交换 | 高效灵活 |",
            "",
            "```python",
            "print('<safe>')",
            "```",
            "",
            "<script>alert('xss')</script>",
        ]
    )
    rendered = markdown_to_html(md, MarkdownThemeColors(is_dark=True), font_size=14)
    assert "期末知识点" in rendered
    assert "数据交换方式" in rendered
    assert "<b>加粗</b>" in rendered
    assert "<i>斜体</i>" in rendered
    assert "line-through" in rendered
    assert "inline &lt;tag&gt;" in rendered
    assert 'href="https://example.com"' in rendered
    assert 'href="javascript:' not in rendered
    assert "1.电路交换 (物理电路)" in rendered
    assert "以电路连接为目的的交换方式" in rendered
    assert "☑" in rendered and "☐" in rendered
    assert "分组交换" in rendered
    assert "print(&#x27;&lt;safe&gt;&#x27;)" in rendered
    assert "<script>" not in rendered

    empty_html = markdown_to_html("   ")
    assert "暂无内容" in empty_html


def test_calendar_popup_and_mainwindow_future_date_flow(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    future_ymd = (local_now().date() + timedelta(days=4)).strftime("%Y-%m-%d")

    popup = ScheduleCalendarPopup(
        current_date=None,
        planned_by_date={future_ymd: ["准备汇报 PPT"]},
        palette=get_palette("sky"),
    )
    picked: list[object] = []
    popup.date_selected.connect(picked.append)

    fy, fm, fd = (int(p) for p in future_ymd.split("-"))
    popup._calendar.setSelectedDate(QDate(fy, fm, fd))
    popup._sync_preview()
    assert "已有 1 项计划" in popup._preview_title.text()
    assert "准备汇报 PPT" in popup._preview_items.text()
    popup._on_confirm_clicked()
    assert picked == [future_ymd]

    # End-to-end MainWindow + TodoView calendar date add & reschedule
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    storage.save(state, create_backup=False)
    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))

    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    win._todo_view.set_target_schedule_date(future_ymd)
    assert win._todo_view._day_toggle.isChecked() is True
    assert win._todo_view._day_toggle.text() == future_ymd[5:]

    win._todo_view._input.setText("周五方案评审")
    win._todo_view._on_add()
    tab = state.active_tabs()[0]
    added = tab.active_items()[-1]
    assert added.text == "周五方案评审"
    assert added.scheduled_date == future_ymd

    # Reschedule back to today via MainWindow slot
    win._on_schedule_todo_date(added.id, None)
    assert added.scheduled_date is None

    win.prepare_quit()
    win.close()


def test_note_view_and_summary_dialog_markdown_preview(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])

    # 1. NoteView edit <-> preview toggle & per-tab memory
    nv = NoteView()
    note_tab = NoteTab(
        title="计网笔记",
        tab_type="note",
        color="charcoal",
        content="# 期末知识点\n\n> [!note] 电路交换\n> 独占物理通路",
    )
    nv.render_tab(note_tab, get_palette("charcoal"), 13)
    assert nv.is_preview_mode() is False
    nv.toggle_preview_mode()
    assert nv.is_preview_mode() is True
    assert "期末知识点" in nv._preview.toPlainText()
    assert "电路交换" in nv._preview.toPlainText()
    nv._preview.double_clicked.emit()
    assert nv.is_preview_mode() is False
    nv.close()

    # 2. SummaryDialog preview toggle preserves raw Markdown for copy
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = state.active_tabs()[0]
    done = TodoItem(text="实现 Markdown 预览", completed=True)
    tab.items.append(done)
    state.record_completion(tab, done)
    storage.save(state, create_backup=False)

    dlg = SummaryDialog(
        get_state=lambda: state,
        save_state=lambda: storage.save(state, create_backup=False),
        current_tab_id=tab.id,
        current_tab_title=tab.title,
    )
    assert dlg.is_preview_mode() is False
    raw_md = dlg._editor.toPlainText()
    assert "### 每日总结" in raw_md

    dlg.toggle_preview_mode()
    assert dlg.is_preview_mode() is True
    assert "实现 Markdown 预览" in dlg._preview.toPlainText()

    # Switching to weekly while in preview refreshes rendered preview cleanly
    dlg._set_period_mode("weekly")
    assert dlg.is_preview_mode() is True
    assert "本周总结" in dlg._preview.toPlainText()

    # Copying in preview still copies raw Markdown source
    dlg._on_copy()
    assert "### 本周总结" in QApplication.clipboard().text()
    dlg.close()


def test_packaging_metadata_v050_integrity() -> None:
    root = Path(__file__).resolve().parents[1]
    pyproject_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{noteanchor.__version__}"' in pyproject_text

    control_text = (root / "packaging/debian/control.in").read_text(encoding="utf-8")
    # Pure ASCII ensures Ubuntu App Center never mangles characters into "???"
    assert control_text.isascii()
    assert "NoteAnchor" in control_text
    assert "Markdown" in control_text

    metainfo_path = root / "packaging/debian/io.github.kingdream_cn.noteanchor.metainfo.xml"
    tree = ET.parse(metainfo_path)
    comp = tree.getroot()
    assert comp.findtext("project_license") == "MIT"
    releases = [r.attrib.get("version") for r in comp.findall("./releases/release")]
    assert noteanchor.__version__ in releases

    copyright_path = root / "packaging/debian/copyright"
    assert "License: MIT" in copyright_path.read_text(encoding="utf-8")
