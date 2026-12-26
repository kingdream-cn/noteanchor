"""Quick Ctrl+F cross-tab search and all-reminders overview panel."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import AppState
from noteanchor.search import SearchHit, count_active_reminders, search_workspace
from noteanchor.ui.theme import ThemePalette, get_palette


class _SearchHitCard(QFrame):
    clicked = pyqtSignal(str, str)  # tab_id, item_id (empty for note)

    def __init__(
        self,
        hit: SearchHit,
        palette: ThemePalette,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._tab_id = hit.tab_id
        self._item_id = hit.item_id or ""
        self.setProperty("class", "searchHitRow")
        self.setCursor(Qt.PointingHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(8)

        # Tab color indicator dot
        tab_pal = get_palette(hit.tab_color)
        dot = QLabel(self)
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(
            f"background-color: {tab_pal.tab_bg if not tab_pal.is_dark else tab_pal.accent};"
            "border-radius: 4px;"
        )
        row.addWidget(dot, 0, Qt.AlignTop)

        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(2)

        title = QLabel(hit.title_text, self)
        title.setWordWrap(True)
        title.setProperty(
            "class", "todoTextCompleted" if hit.completed else "todoText"
        )
        center.addWidget(title)

        meta_parts = [hit.tab_title]
        if hit.snippet:
            meta_parts.append(hit.snippet)
        if hit.reminder_badge:
            prefix = "已逾期 · " if hit.overdue else "⏰ "
            meta_parts.append(f"{prefix}{hit.reminder_badge}")
        elif hit.completed:
            meta_parts.append("已完成")

        meta = QLabel(" · ".join(meta_parts), self)
        meta.setWordWrap(True)
        meta.setProperty(
            "class", "searchMetaOverdue" if hit.overdue else "searchMeta"
        )
        center.addWidget(meta)

        row.addLayout(center, 1)

        icon_name = "checklist" if hit.kind == "todo" else "note"
        type_lbl = QLabel(self)
        type_lbl.setPixmap(svg_icon(icon_name, palette.muted, 13).pixmap(QSize(13, 13)))
        type_lbl.setStyleSheet("background: transparent;")
        row.addWidget(type_lbl, 0, Qt.AlignTop)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self._tab_id, self._item_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class SearchView(QWidget):
    """Cross-tab keyword search & all-reminders summary overlay."""

    hit_selected = pyqtSignal(str, str)  # tab_id, item_id (empty string for note)
    closed = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state: Optional[AppState] = None
        self._palette = get_palette("sky")
        self._filter_mode = "all"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 0)
        layout.setSpacing(8)

        # Search input row
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self._input = QLineEdit(self)
        self._input.setObjectName("quickAddInput")
        self._input.setPlaceholderText("搜索全部便签、待办或提醒...")
        self._input.setClearButtonEnabled(True)
        self._input.textChanged.connect(self._refresh_results)
        self._input.installEventFilter(self)
        top_row.addWidget(self._input, 1)

        self._close_btn = QToolButton(self)
        self._close_btn.setProperty("class", "headerBtn")
        self._close_btn.setFixedSize(30, 30)
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.setToolTip("关闭搜索 (Esc)")
        self._close_btn.clicked.connect(self.closed.emit)
        top_row.addWidget(self._close_btn)
        layout.addLayout(top_row)

        # Filter chips row
        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(0, 0, 0, 0)
        chip_row.setSpacing(6)

        self._btn_all = self._make_chip("全部", "all")
        self._btn_reminders = self._make_chip("仅提醒", "reminders")
        self._btn_pending = self._make_chip("待完成", "pending")
        chip_row.addWidget(self._btn_all)
        chip_row.addWidget(self._btn_reminders)
        chip_row.addWidget(self._btn_pending)
        chip_row.addStretch(1)
        layout.addLayout(chip_row)

        # Scrollable results list
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("todoScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.viewport().setAutoFillBackground(False)

        self._results_widget = QWidget()
        self._results_widget.setObjectName("todoListContent")
        self._results_layout = QVBoxLayout(self._results_widget)
        self._results_layout.setContentsMargins(0, 2, 2, 8)
        self._results_layout.setSpacing(4)
        self._results_layout.setAlignment(Qt.AlignTop)
        self._scroll.setWidget(self._results_widget)
        layout.addWidget(self._scroll, 1)

        # Footer
        footer = QFrame(self)
        footer.setObjectName("footerBar")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(2, 6, 2, 8)
        self._status_label = QLabel("输入关键词筛选，或点「仅提醒」查看汇总", footer)
        self._status_label.setObjectName("footerStatus")
        f_layout.addWidget(self._status_label, 1)
        layout.addWidget(footer)

    def _make_chip(self, label: str, mode: str) -> QPushButton:
        btn = QPushButton(label, self)
        btn.setProperty("class", "filterChip")
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        btn.clicked.connect(lambda _c=False, m=mode: self.set_filter_mode(m))
        return btn

    def set_filter_mode(self, mode: str) -> None:
        self._filter_mode = mode
        self._sync_chip_checks()
        self._refresh_results()

    def _sync_chip_checks(self) -> None:
        self._btn_all.setChecked(self._filter_mode == "all")
        self._btn_reminders.setChecked(self._filter_mode == "reminders")
        self._btn_pending.setChecked(self._filter_mode == "pending")

    def open_with(
        self,
        state: AppState,
        palette: ThemePalette,
        *,
        filter_mode: str = "all",
        clear_query: bool = False,
    ) -> None:
        self._state = state
        self._palette = palette
        self._filter_mode = filter_mode
        if clear_query:
            self._input.clear()
        self._close_btn.setIcon(svg_icon("close", palette.muted, 15))
        self._close_btn.setIconSize(QSize(15, 15))
        self._sync_chip_checks()
        self._refresh_results()
        self._input.setFocus()
        self._input.selectAll()

    def update_state(self, state: AppState, palette: ThemePalette) -> None:
        self._state = state
        self._palette = palette
        self._close_btn.setIcon(svg_icon("close", palette.muted, 15))
        self._close_btn.setIconSize(QSize(15, 15))
        self._refresh_results()

    def _refresh_results(self) -> None:
        if self._state is None:
            return
        rem_count = count_active_reminders(self._state)
        self._btn_reminders.setText(f"仅提醒 ({rem_count})")

        while self._results_layout.count():
            child = self._results_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        hits = search_workspace(
            self._state,
            self._input.text(),
            filter_mode=self._filter_mode,
        )

        if not hits:
            empty_msg = (
                "暂无已设置的提醒任务"
                if self._filter_mode == "reminders" and not self._input.text().strip()
                else "没有匹配到相关便签或待办"
            )
            lbl = QLabel(empty_msg, self._results_widget)
            lbl.setObjectName("emptyHint")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setWordWrap(True)
            lbl.setContentsMargins(12, 36, 12, 12)
            self._results_layout.addWidget(lbl)
        else:
            for hit in hits:
                card = _SearchHitCard(hit, self._palette, self._results_widget)
                card.clicked.connect(self.hit_selected.emit)
                self._results_layout.addWidget(card)

        self._status_label.setText(f"共找到 {len(hits)} 条结果 · 点击直达 · Esc 返回")

    def eventFilter(self, obj, event) -> bool:
        if obj is self._input and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.closed.emit()
                return True
        return super().eventFilter(obj, event)
