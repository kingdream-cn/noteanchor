"""Plain-text sticky note editor with debounced autosave and subtle status footer."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PyQt5.QtCore import QTimer, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from noteanchor.models import NoteTab


class NoteView(QWidget):
    content_changed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self._emit_change)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 0)
        layout.setSpacing(0)

        self._editor = QPlainTextEdit(self)
        self._editor.setObjectName("noteEditor")
        self._editor.setPlaceholderText("点击直接敲字记录想法、会议纪要或临时备忘...")
        self._editor.setTabStopDistance(24)
        self._editor.textChanged.connect(self._on_text_changed)
        layout.addWidget(self._editor, 1)

        footer = QFrame(self)
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(6, 6, 6, 8)

        self._status_label = QLabel("字数 0", footer)
        self._status_label.setObjectName("footerStatus")
        footer_layout.addWidget(self._status_label, 1)

        layout.addWidget(footer)

    def render_tab(self, tab: NoteTab) -> None:
        self._debounce.stop()
        self._loading = True
        try:
            if self._editor.toPlainText() != tab.content:
                self._editor.setPlainText(tab.content)
            self._update_status(tab.content, tab.updated_at)
        finally:
            self._loading = False

    def flush_pending(self) -> None:
        if self._debounce.isActive():
            self._debounce.stop()
            self._emit_change()

    def focus_editor(self) -> None:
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
