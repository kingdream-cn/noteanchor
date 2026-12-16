"""Standalone lazy-loaded Daily & Weekly Summary dialog for NoteAnchor."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, List, Optional

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QShortcut,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import app_icon, svg_icon
from noteanchor.markdown_render import MarkdownThemeColors
from noteanchor.models import (
    DEFAULT_FONT_SIZE,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    AppState,
    DailyCompletionRecord,
    local_now,
    now_iso,
    today_local_str,
)
from noteanchor.summary import (
    append_new_completions_to_draft,
    build_daily_summary,
    build_weekly_summary,
    find_unsynced_completions,
    get_day_completed_records,
    parse_ymd,
)
from noteanchor.ui.markdown_widgets import (
    MarkdownPreviewBrowser,
    MarkdownSyntaxHighlighter,
)
from noteanchor.ui.zoom import CtrlWheelZoomFilter, WheelZoomAccumulator


class SummaryDialog(QDialog):
    """Comfortable daily/weekly summary preview, draft editor, and 1-click copy dialog."""

    def __init__(
        self,
        get_state: Callable[[], AppState],
        save_state: Callable[[], None],
        current_tab_id: Optional[str] = None,
        current_tab_title: str = "",
        on_font_size_changed: Optional[Callable[[int], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._get_state = get_state
        self._save_state = save_state
        self._current_tab_id = current_tab_id
        self._current_tab_title = current_tab_title
        self._on_font_size_changed = on_font_size_changed

        try:
            init_fs = int(self._get_state().settings.font_size)
        except Exception:
            init_fs = DEFAULT_FONT_SIZE
        self._font_size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, init_fs))
        self._wheel_zoom_accum = WheelZoomAccumulator()

        self._period_mode = "daily"  # "daily" or "weekly"
        self._format_mode = "markdown"  # "markdown" or "plain"
        self._anchor_ymd = today_local_str()
        self._loading = False
        self._unsynced_records: List[DailyCompletionRecord] = []
        self._last_generated_ids: List[str] = []
        self._md_colors = MarkdownThemeColors(
            text="#1E293B",
            muted="#64748B",
            accent="#3B6AE0",
            border="#CBD5E1",
            code_bg="#F1F5F9",
            code_fg="#0F172A",
            quote_bg="#F8FAFC",
            table_header_bg="#EEF2F7",
            is_dark=False,
        )

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._persist_custom_draft)

        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(2000)
        self._copy_reset_timer.timeout.connect(self._reset_copy_btn_label)

        self.setWindowTitle("NoteAnchor 锚记 · 每日 / 每周总结")
        self.setWindowIcon(app_icon(64))
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.resize(540, 580)
        self.setMinimumSize(460, 440)

        self._build_ui()
        self._apply_styles()
        self._editor.document().setDefaultFont(self._editor.font())

        self._zoom_wheel_filter = CtrlWheelZoomFilter(self, self._handle_ctrl_wheel)
        qt_app = QApplication.instance()
        if qt_app is not None:
            qt_app.installEventFilter(self._zoom_wheel_filter)

        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.toggle_preview_mode)
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.step_font_size(1))
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.step_font_size(1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.step_font_size(-1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.reset_font_size)
        self._load_view()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Row 1: Daily/Weekly segmented switch + Date navigation
        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        self._btn_daily = QPushButton("每日总结", self)
        self._btn_daily.setCheckable(True)
        self._btn_daily.setChecked(True)
        self._btn_daily.setCursor(Qt.PointingHandCursor)
        self._btn_daily.setProperty("class", "segBtn")
        self._btn_daily.clicked.connect(lambda: self._set_period_mode("daily"))
        top_row.addWidget(self._btn_daily)

        self._btn_weekly = QPushButton("本周汇总", self)
        self._btn_weekly.setCheckable(True)
        self._btn_weekly.setCursor(Qt.PointingHandCursor)
        self._btn_weekly.setProperty("class", "segBtn")
        self._btn_weekly.clicked.connect(lambda: self._set_period_mode("weekly"))
        top_row.addWidget(self._btn_weekly)

        top_row.addStretch(1)

        self._prev_btn = QToolButton(self)
        self._prev_btn.setText("‹")
        self._prev_btn.setFixedSize(28, 28)
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.setToolTip("前一天 / 上一周")
        self._prev_btn.setProperty("class", "navBtn")
        self._prev_btn.clicked.connect(lambda: self._shift_date(-1))
        top_row.addWidget(self._prev_btn)

        self._date_label = QLabel("", self)
        self._date_label.setObjectName("dateRangeLabel")
        self._date_label.setAlignment(Qt.AlignCenter)
        self._date_label.setMinimumWidth(132)
        top_row.addWidget(self._date_label)

        self._next_btn = QToolButton(self)
        self._next_btn.setText("›")
        self._next_btn.setFixedSize(28, 28)
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.setToolTip("后一天 / 下一周")
        self._next_btn.setProperty("class", "navBtn")
        self._next_btn.clicked.connect(lambda: self._shift_date(1))
        top_row.addWidget(self._next_btn)

        self._today_btn = QPushButton("今天", self)
        self._today_btn.setCursor(Qt.PointingHandCursor)
        self._today_btn.setProperty("class", "ghostBtn")
        self._today_btn.clicked.connect(self._jump_today)
        top_row.addWidget(self._today_btn)

        root.addLayout(top_row)

        # Row 2: Format toggle + Scope + Include pending
        opt_row = QHBoxLayout()
        opt_row.setSpacing(8)

        self._fmt_combo = QComboBox(self)
        self._fmt_combo.addItem("Markdown 日报骨架", "markdown")
        self._fmt_combo.addItem("极简一段话", "plain")
        self._fmt_combo.currentIndexChanged.connect(self._on_format_or_filter_changed)
        opt_row.addWidget(self._fmt_combo)

        self._scope_combo = QComboBox(self)
        self._scope_combo.addItem("全部待办标签", "")
        if self._current_tab_id and self._current_tab_title:
            self._scope_combo.addItem(f"仅：{self._current_tab_title}", self._current_tab_id)
        self._scope_combo.currentIndexChanged.connect(self._on_format_or_filter_changed)
        opt_row.addWidget(self._scope_combo)

        self._pending_chk = QCheckBox("含待续", self)
        self._pending_chk.setChecked(True)
        self._pending_chk.setToolTip("包含明日/后续计划及今日未完成待办")
        self._pending_chk.toggled.connect(self._on_format_or_filter_changed)
        opt_row.addWidget(self._pending_chk)

        self._notes_chk = QCheckBox("含备注", self)
        self._notes_chk.setChecked(True)
        self._notes_chk.setToolTip("自动将每条待办下方的任务备注带入总结草稿")
        self._notes_chk.toggled.connect(self._on_format_or_filter_changed)
        opt_row.addWidget(self._notes_chk)
        opt_row.addStretch(1)

        self._preview_btn = QPushButton("预览", self)
        self._preview_btn.setObjectName("previewToggleBtn")
        self._preview_btn.setCheckable(True)
        self._preview_btn.setCursor(Qt.PointingHandCursor)
        self._preview_btn.setIcon(svg_icon("eye", "#475569", 13))
        self._preview_btn.setIconSize(QSize(13, 13))
        self._preview_btn.setToolTip("切换 Markdown 排版预览 / 编辑模式 (Ctrl+E)")
        self._preview_btn.clicked.connect(self._on_preview_btn_clicked)
        opt_row.addWidget(self._preview_btn)

        root.addLayout(opt_row)

        # Optional banner for unsynced newly completed tasks while editing a saved draft
        self._sync_banner = QFrame(self)
        self._sync_banner.setObjectName("syncBanner")
        sb_layout = QHBoxLayout(self._sync_banner)
        sb_layout.setContentsMargins(10, 6, 8, 6)
        sb_layout.setSpacing(6)

        self._sync_label = QLabel("", self._sync_banner)
        self._sync_label.setObjectName("syncBannerText")
        sb_layout.addWidget(self._sync_label, 1)

        self._append_btn = QPushButton("追加新完成项", self._sync_banner)
        self._append_btn.setCursor(Qt.PointingHandCursor)
        self._append_btn.setProperty("class", "accentChipBtn")
        self._append_btn.clicked.connect(self._on_append_unsynced)
        sb_layout.addWidget(self._append_btn)

        self._sync_banner.hide()
        root.addWidget(self._sync_banner)

        # Editable summary editor & Markdown preview stack
        self._content_stack = QStackedWidget(self)

        self._editor = QPlainTextEdit(self._content_stack)
        self._editor.setObjectName("summaryEditor")
        self._editor.setPlaceholderText("可在此直接修改、拓展每日进展细节，写完点击右下角「一键复制」...")
        self._editor.textChanged.connect(self._on_editor_text_changed)
        self._highlighter = MarkdownSyntaxHighlighter(
            self._editor.document(),
            self._md_colors,
        )
        self._content_stack.addWidget(self._editor)

        self._preview = MarkdownPreviewBrowser(self._content_stack)
        self._preview.setObjectName("summaryPreview")
        self._preview.double_clicked.connect(
            lambda: self.set_preview_mode(False, focus_editor=True)
        )
        self._content_stack.addWidget(self._preview)

        root.addWidget(self._content_stack, 1)

        # Bottom footer + actions
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)

        self._status_label = QLabel("", self)
        self._status_label.setObjectName("summaryStatus")
        bottom_row.addWidget(self._status_label, 1)

        self._regen_btn = QPushButton("重新汇总", self)
        self._regen_btn.setIcon(svg_icon("refresh", "#475569", 14))
        self._regen_btn.setIconSize(QSize(14, 14))
        self._regen_btn.setCursor(Qt.PointingHandCursor)
        self._regen_btn.setToolTip("根据最新完成记录重新生成模板（会覆盖当前框内文字）")
        self._regen_btn.setProperty("class", "ghostBtn")
        self._regen_btn.clicked.connect(self._on_regenerate)
        bottom_row.addWidget(self._regen_btn)

        self._export_btn = QPushButton("导出 .md", self)
        self._export_btn.setCursor(Qt.PointingHandCursor)
        self._export_btn.setProperty("class", "ghostBtn")
        self._export_btn.clicked.connect(self._on_export_md)
        bottom_row.addWidget(self._export_btn)

        self._copy_btn = QPushButton("一键复制", self)
        self._copy_btn.setIcon(svg_icon("copy", "#FFFFFF", 14))
        self._copy_btn.setIconSize(QSize(14, 14))
        self._copy_btn.setCursor(Qt.PointingHandCursor)
        self._copy_btn.setObjectName("copyPrimaryBtn")
        self._copy_btn.clicked.connect(self._on_copy)
        bottom_row.addWidget(self._copy_btn)

        root.addLayout(bottom_row)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog {
                background-color: #F8FAFC;
                color: #1E293B;
            }
            QPushButton.segBtn {
                background-color: #E2E8F0;
                color: #475569;
                border: none;
                border-radius: 7px;
                padding: 5px 12px;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton.segBtn:checked {
                background-color: #4F7DF3;
                color: #FFFFFF;
                font-weight: 600;
            }
            QToolButton.navBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                font-size: 15px;
                font-weight: 600;
                color: #334155;
            }
            QToolButton.navBtn:hover {
                border-color: #4F7DF3;
                color: #4F7DF3;
            }
            QToolButton.navBtn:disabled {
                color: #CBD5E1;
                background-color: #F1F5F9;
            }
            QLabel#dateRangeLabel {
                font-size: 13px;
                font-weight: 600;
                color: #1E293B;
            }
            QPushButton.ghostBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 5px 10px;
                font-size: 12px;
                color: #334155;
            }
            QPushButton.ghostBtn:hover {
                border-color: #4F7DF3;
                color: #4F7DF3;
            }
            QComboBox {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
                color: #334155;
            }
            QCheckBox {
                font-size: 12px;
                color: #475569;
            }
            QFrame#syncBanner {
                background-color: #EFF6FF;
                border: 1px solid #BFDBFE;
                border-radius: 8px;
            }
            QLabel#syncBannerText {
                color: #1D4ED8;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton.accentChipBtn {
                background-color: #4F7DF3;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton.accentChipBtn:hover {
                background-color: #3B6AE0;
            }
            QPlainTextEdit#summaryEditor {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
                padding: 12px;
                font-size: __FONT_SIZE__px;
                selection-background-color: #4F7DF3;
                selection-color: #FFFFFF;
            }
            QPlainTextEdit#summaryEditor:focus {
                border-color: #4F7DF3;
            }
            QTextBrowser#summaryPreview {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
                padding: 12px;
                font-size: __FONT_SIZE__px;
                selection-background-color: #4F7DF3;
                selection-color: #FFFFFF;
            }
            QPushButton#previewToggleBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 12px;
                color: #334155;
                font-weight: 500;
            }
            QPushButton#previewToggleBtn:hover {
                border-color: #4F7DF3;
                color: #4F7DF3;
            }
            QPushButton#previewToggleBtn:checked {
                background-color: #EFF6FF;
                border-color: #4F7DF3;
                color: #1D4ED8;
                font-weight: 600;
            }
            QLabel#summaryStatus {
                color: #64748B;
                font-size: 12px;
            }
            QPushButton#copyPrimaryBtn {
                background-color: #4F7DF3;
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 6px 14px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#copyPrimaryBtn:hover {
                background-color: #3B6AE0;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 4px 2px 4px 0px;
            }
            QScrollBar::handle:vertical {
                background: #CBD5E1;
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #94A3B8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: transparent;
            }
            """.replace("__FONT_SIZE__", str(self._font_size))
        )

    def is_preview_mode(self) -> bool:
        return self._content_stack.currentWidget() is self._preview

    def set_preview_mode(self, preview: bool, *, focus_editor: bool = False) -> None:
        if preview:
            self._flush_pending_save()
            self._refresh_preview()
            self._content_stack.setCurrentWidget(self._preview)
        else:
            self._content_stack.setCurrentWidget(self._editor)
            if focus_editor:
                self._editor.setFocus()
        self._sync_preview_btn()

    def toggle_preview_mode(self) -> None:
        self.set_preview_mode(not self.is_preview_mode(), focus_editor=True)

    def _on_preview_btn_clicked(self, checked: bool) -> None:
        self.set_preview_mode(checked, focus_editor=not checked)

    def _sync_preview_btn(self) -> None:
        preview = self.is_preview_mode()
        self._preview_btn.blockSignals(True)
        self._preview_btn.setChecked(preview)
        if preview:
            self._preview_btn.setText("编辑")
            self._preview_btn.setIcon(svg_icon("edit", "#1D4ED8", 13))
            self._preview_btn.setToolTip("返回编辑草稿（也可双击预览区，快捷键 Ctrl+E）")
        else:
            self._preview_btn.setText("预览")
            self._preview_btn.setIcon(svg_icon("eye", "#475569", 13))
            self._preview_btn.setToolTip("切换 Markdown 排版预览 / 编辑模式 (Ctrl+E)")
        self._preview_btn.blockSignals(False)

    def _refresh_preview(self) -> None:
        vbar = self._preview.verticalScrollBar()
        prev_scroll = vbar.value()
        self._preview.render_markdown(
            self._editor.toPlainText(),
            self._md_colors,
            font_size=self._font_size,
            empty_hint="当前总结草稿为空，双击此处或点击「编辑」开始书写…",
        )
        vbar.setValue(min(prev_scroll, vbar.maximum()))

    def set_font_size(self, size: int, *, notify: bool = True) -> bool:
        clamped = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size)))
        if clamped == self._font_size:
            return False
        self._font_size = clamped
        self._apply_styles()
        self._editor.style().unpolish(self._editor)
        self._editor.style().polish(self._editor)
        self._editor.document().setDefaultFont(self._editor.font())
        if self.is_preview_mode():
            self._refresh_preview()
        if notify and self._on_font_size_changed is not None:
            self._on_font_size_changed(clamped)
        return True

    def step_font_size(self, delta: int) -> bool:
        return self.set_font_size(self._font_size + int(delta), notify=True)

    def reset_font_size(self) -> bool:
        return self.set_font_size(DEFAULT_FONT_SIZE, notify=True)

    def _handle_ctrl_wheel(self, event) -> bool:
        if not (event.modifiers() & Qt.ControlModifier):
            return False
        steps = self._wheel_zoom_accum.feed(event)
        if steps != 0:
            self.step_font_size(steps)
        event.accept()
        return True

    def wheelEvent(self, event) -> None:
        if (event.modifiers() & Qt.ControlModifier) and self._handle_ctrl_wheel(event):
            return
        super().wheelEvent(event)

    def _scope_tab_id(self) -> Optional[str]:
        val = self._scope_combo.currentData()
        return val if val else None

    def _set_period_mode(self, mode: str) -> None:
        self._flush_pending_save()
        self._period_mode = mode
        self._btn_daily.setChecked(mode == "daily")
        self._btn_weekly.setChecked(mode == "weekly")
        self._load_view()

    def _shift_date(self, step: int) -> None:
        self._flush_pending_save()
        cur = parse_ymd(self._anchor_ymd)
        delta_days = step * (7 if self._period_mode == "weekly" else 1)
        target = cur + timedelta(days=delta_days)
        today_d = parse_ymd(today_local_str())
        if target > today_d:
            target = today_d
        self._anchor_ymd = target.strftime("%Y-%m-%d")
        self._load_view()

    def _jump_today(self) -> None:
        self._flush_pending_save()
        self._anchor_ymd = today_local_str()
        self._load_view()

    def _on_format_or_filter_changed(self) -> None:
        self._format_mode = self._fmt_combo.currentData() or "markdown"
        # When user explicitly toggles format/scope/pending, regenerate live preview.
        self._load_view(force_regenerate=True)

    def _load_view(self, *, force_regenerate: bool = False) -> None:
        self._save_timer.stop()
        state = self._get_state()
        now = local_now()
        today_str = today_local_str(now)
        scope_tab = self._scope_tab_id()
        include_pending = self._pending_chk.isChecked()
        include_notes = self._notes_chk.isChecked()

        self._next_btn.setEnabled(self._anchor_ymd < today_str)
        self._today_btn.setEnabled(self._anchor_ymd != today_str)

        if self._period_mode == "daily":
            draft = build_daily_summary(
                state,
                self._anchor_ymd,
                format_mode=self._format_mode,
                scope_tab_id=scope_tab,
                include_pending=include_pending,
                include_notes=include_notes,
                now=now,
            )
            self._date_label.setText(draft.header_label)
            self._last_generated_ids = list(draft.completed_ids)

            log = state.daily_logs.get(self._anchor_ymd)
            has_saved_draft = (
                not force_regenerate
                and scope_tab is None
                and log is not None
                and bool(log.custom_draft)
            )
            self._loading = True
            try:
                if has_saved_draft and log is not None and log.custom_draft is not None:
                    self._editor.setPlainText(log.custom_draft)
                    day_records = get_day_completed_records(state, self._anchor_ymd, now=now)
                    unsynced = find_unsynced_completions(day_records, log.draft_synced_item_ids)
                    self._unsynced_records = unsynced
                    if unsynced:
                        self._sync_label.setText(f"检测到新增 {len(unsynced)} 项已完成任务尚未加入草稿")
                        self._sync_banner.show()
                    else:
                        self._sync_banner.hide()
                    self._status_label.setText(
                        f"已完成 {draft.completed_count} 项 · 已载入保存草稿"
                    )
                else:
                    self._editor.setPlainText(draft.text)
                    self._unsynced_records = []
                    self._sync_banner.hide()
                    status_parts = [f"完成 {draft.completed_count}"]
                    if draft.in_progress_count:
                        status_parts.append(f"推进 {draft.in_progress_count}")
                    if draft.tomorrow_count:
                        lbl = "后续" if "明日及后续计划" in draft.text else "明日"
                        status_parts.append(f"{lbl} {draft.tomorrow_count}")
                    elif draft.pending_count:
                        status_parts.append(f"待续 {draft.pending_count}")
                    self._status_label.setText(" · ".join(status_parts))
            finally:
                self._loading = False
        else:
            draft = build_weekly_summary(
                state,
                self._anchor_ymd,
                format_mode=self._format_mode,
                scope_tab_id=scope_tab,
                include_pending=include_pending,
                include_notes=include_notes,
                now=now,
            )
            self._date_label.setText(draft.header_label)
            self._last_generated_ids = list(draft.completed_ids)
            self._unsynced_records = []
            self._sync_banner.hide()
            self._loading = True
            try:
                self._editor.setPlainText(draft.text)
            finally:
                self._loading = False
            self._status_label.setText(
                f"本周累计完成 {draft.completed_count} 项"
                + (f" · 待续 {draft.pending_count} 项" if draft.pending_count else "")
            )
        if self.is_preview_mode():
            self._refresh_preview()

    def _on_editor_text_changed(self) -> None:
        if self._loading or self._period_mode != "daily":
            return
        if self._scope_tab_id() is not None:
            return
        self._status_label.setText("草稿编辑中...")
        self._save_timer.start()

    def _persist_custom_draft(self) -> None:
        if self._period_mode != "daily" or self._scope_tab_id() is not None:
            return
        state = self._get_state()
        now = local_now()
        log = state.ensure_daily_log(self._anchor_ymd, now)
        text = self._editor.toPlainText()
        log.custom_draft = text if text.strip() else None
        # Record all completed items currently known for this day as synced if draft was created fresh.
        if not log.draft_synced_item_ids and self._last_generated_ids:
            log.draft_synced_item_ids = list(self._last_generated_ids)
        log.updated_at = now_iso(now)
        self._save_state()
        self._status_label.setText(f"草稿已自动保存 {now.strftime('%H:%M')}")

    def _flush_pending_save(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._persist_custom_draft()

    def _on_append_unsynced(self) -> None:
        if not self._unsynced_records:
            self._sync_banner.hide()
            return
        merged = append_new_completions_to_draft(
            self._editor.toPlainText(),
            self._unsynced_records,
            format_mode=self._format_mode,
            include_notes=self._notes_chk.isChecked(),
        )
        state = self._get_state()
        now = local_now()
        log = state.ensure_daily_log(self._anchor_ymd, now)
        merged_ids = list(
            dict.fromkeys(log.draft_synced_item_ids + [r.item_id for r in self._unsynced_records])
        )
        log.draft_synced_item_ids = merged_ids
        log.custom_draft = merged
        log.updated_at = now_iso(now)
        self._unsynced_records = []
        self._sync_banner.hide()

        self._loading = True
        try:
            self._editor.setPlainText(merged)
        finally:
            self._loading = False
        if self.is_preview_mode():
            self._refresh_preview()
        self._save_state()
        self._status_label.setText(f"已追加新完成项并保存 {now.strftime('%H:%M')}")

    def _on_regenerate(self) -> None:
        if self._period_mode == "daily":
            state = self._get_state()
            log = state.daily_logs.get(self._anchor_ymd)
            if log is not None and log.custom_draft:
                reply = QMessageBox.question(
                    self,
                    "重新汇总当日总结",
                    "将根据最新完成任务重新生成总结模板，会覆盖当前已编辑的草稿，确定继续吗？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if reply != QMessageBox.Yes:
                    return
                log.custom_draft = None
                log.draft_synced_item_ids = []
                self._save_state()
        self._load_view(force_regenerate=True)

    def _on_copy(self) -> None:
        self._flush_pending_save()
        text = self._editor.toPlainText().strip()
        if not text:
            return
        QApplication.clipboard().setText(text)
        self._copy_btn.setText("✓ 已复制")
        self._copy_reset_timer.start()

    def _reset_copy_btn_label(self) -> None:
        self._copy_btn.setText("一键复制")

    def _on_export_md(self) -> None:
        self._flush_pending_save()
        prefix = "weekly" if self._period_mode == "weekly" else "daily"
        default_path = str(Path.home() / f"noteanchor-{prefix}-{self._anchor_ymd}.md")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Markdown 总结", default_path, "Markdown 文件 (*.md);;文本文件 (*.txt)"
        )
        if not path:
            return
        try:
            Path(path).write_text(self._editor.toPlainText() + "\n", encoding="utf-8")
            self._status_label.setText(f"已导出：{Path(path).name}")
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"无法写入文件：\n{exc}")

    def closeEvent(self, event) -> None:
        qt_app = QApplication.instance()
        if qt_app is not None and self._zoom_wheel_filter is not None:
            qt_app.removeEventFilter(self._zoom_wheel_filter)
        self._flush_pending_save()
        super().closeEvent(event)
