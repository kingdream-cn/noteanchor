"""Sticky note editor with Markdown syntax highlighting, instant preview toggle, and debounced autosave."""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Set

from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import DEFAULT_FONT_SIZE, NoteTab
from noteanchor.ui.markdown_widgets import (
    MarkdownPreviewBrowser,
    MarkdownSyntaxHighlighter,
    palette_to_markdown_colors,
)
from noteanchor.ui.theme import ThemePalette, get_palette


class NoteView(QWidget):
    content_changed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._palette: ThemePalette = get_palette("lavender")
        self._font_size = DEFAULT_FONT_SIZE
        self._current_tab_id: Optional[str] = None
        self._preview_tab_ids: Set[str] = set()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self._emit_change)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 0)
        layout.setSpacing(0)

        self._stack = QStackedWidget(self)

        self._editor = QPlainTextEdit(self._stack)
        self._editor.setObjectName("noteEditor")
        self._editor.viewport().setAutoFillBackground(False)
        self._editor.setPlaceholderText(
            "直接敲字记录想法、会议纪要或 Markdown 笔记（支持 # 标题、**加粗**、> [!tip] 卡片，按 Ctrl+E 预览）..."
        )
        self._editor.setTabStopDistance(24)
        self._editor.textChanged.connect(self._on_text_changed)
        self._highlighter = MarkdownSyntaxHighlighter(
            self._editor.document(),
            palette_to_markdown_colors(self._palette),
        )
        self._stack.addWidget(self._editor)

        self._preview = MarkdownPreviewBrowser(self._stack)
        self._preview.setObjectName("notePreview")
        self._preview.viewport().setAutoFillBackground(False)
        self._preview.double_clicked.connect(
            lambda: self.set_preview_mode(False, focus_editor=True)
        )
        self._stack.addWidget(self._preview)

        layout.addWidget(self._stack, 1)

        footer = QFrame(self)
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(6, 5, 6, 7)
        footer_layout.setSpacing(6)

        self._status_label = QLabel("字数 0", footer)
        self._status_label.setObjectName("footerStatus")
        footer_layout.addWidget(self._status_label, 1)

        self._mode_btn = QPushButton("预览", footer)
        self._mode_btn.setObjectName("noteModeToggleBtn")
        self._mode_btn.setCheckable(True)
        self._mode_btn.setCursor(Qt.PointingHandCursor)
        self._mode_btn.setToolTip("切换 Markdown 渲染预览 / 编辑模式 (Ctrl+E)")
        self._mode_btn.clicked.connect(self._on_mode_btn_clicked)
        footer_layout.addWidget(self._mode_btn, 0)

        layout.addWidget(footer)
        self._sync_mode_button()

    def is_preview_mode(self) -> bool:
        return self._stack.currentWidget() is self._preview

    def set_preview_mode(self, preview: bool, *, focus_editor: bool = False) -> None:
        if preview:
            self.flush_pending()
            if self._current_tab_id:
                self._preview_tab_ids.add(self._current_tab_id)
            self._render_preview()
            self._stack.setCurrentWidget(self._preview)
        else:
            if self._current_tab_id:
                self._preview_tab_ids.discard(self._current_tab_id)
            self._stack.setCurrentWidget(self._editor)
            if focus_editor:
                self._editor.setFocus()
        self._sync_mode_button()

    def toggle_preview_mode(self) -> None:
        self.set_preview_mode(not self.is_preview_mode(), focus_editor=True)

    def _on_mode_btn_clicked(self, checked: bool) -> None:
        self.set_preview_mode(checked, focus_editor=not checked)

    def _sync_mode_button(self) -> None:
        preview = self.is_preview_mode()
        self._mode_btn.blockSignals(True)
        self._mode_btn.setChecked(preview)
        if preview:
            self._mode_btn.setText("编辑")
            self._mode_btn.setIcon(svg_icon("edit", self._palette.badge_text, 12))
            self._mode_btn.setToolTip("返回 Markdown 编辑模式（也可双击内容区域，快捷键 Ctrl+E）")
        else:
            self._mode_btn.setText("预览")
            self._mode_btn.setIcon(svg_icon("eye", self._palette.muted, 13))
            self._mode_btn.setToolTip("切换 Markdown 效果预览 (Ctrl+E)")
        self._mode_btn.setIconSize(QSize(13, 13))
        self._mode_btn.blockSignals(False)

    def _render_preview(self) -> None:
        colors = palette_to_markdown_colors(self._palette)
        self._preview.render_markdown(
            self._editor.toPlainText(),
            colors,
            font_size=self._font_size,
            empty_hint="暂无内容，双击此处或点击右下角「编辑」开始书写…",
        )

    def set_font_size(self, font_size: int) -> None:
        self._font_size = font_size
        self._editor.style().unpolish(self._editor)
        self._editor.style().polish(self._editor)
        self._editor.document().setDefaultFont(self._editor.font())
        if self.is_preview_mode():
            vbar = self._preview.verticalScrollBar()
            prev_scroll = vbar.value()
            self._render_preview()
            vbar.setValue(min(prev_scroll, vbar.maximum()))

    def render_tab(
        self,
        tab: NoteTab,
        palette: Optional[ThemePalette] = None,
        font_size: int = DEFAULT_FONT_SIZE,
    ) -> None:
        self._debounce.stop()
        self._loading = True
        try:
            self._current_tab_id = tab.id
            if palette is not None:
                self._palette = palette
            self._font_size = font_size
            self._highlighter.set_palette(self._palette)
            self._editor.document().setDefaultFont(self._editor.font())

            if self._editor.toPlainText() != tab.content:
                self._editor.setPlainText(tab.content)
            self._update_status(tab.content, tab.updated_at)

            want_preview = tab.id in self._preview_tab_ids
            if want_preview:
                self._render_preview()
                self._stack.setCurrentWidget(self._preview)
            else:
                self._stack.setCurrentWidget(self._editor)
            self._sync_mode_button()
        finally:
            self._loading = False

    def flush_pending(self) -> None:
        if self._debounce.isActive():
            self._debounce.stop()
            self._emit_change()

    def focus_editor(self) -> None:
        if self.is_preview_mode():
            self.set_preview_mode(False, focus_editor=True)
        else:
            self._editor.setFocus()

    def _on_text_changed(self) -> None:
        if self._loading:
            return
        text = self._editor.toPlainText()
        self._status_label.setText(f"字数 {len(text)} · 正在保存...")
        self._debounce.start()

    def _emit_change(self) -> None:
        text = self._editor.toPlainText()
        self.content_changed.emit(text)
        now_hm = datetime.now().strftime("%H:%M")
        self._status_label.setText(f"字数 {len(text)} · 已自动保存 {now_hm}")

    def _update_status(self, text: str, updated_at: str) -> None:
        time_part = ""
        try:
            dt = datetime.fromisoformat(updated_at).astimezone()
            time_part = f" · 更新于 {dt.strftime('%m-%d %H:%M')}"
        except ValueError:
            pass
        self._status_label.setText(f"字数 {len(text)}{time_part}")
