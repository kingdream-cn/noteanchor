"""Todo checklist view with inline edit, smooth in-widget pointer drag reordering, and reminders."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from PyQt5.QtCore import QEvent, QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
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
from noteanchor.models import NoteTab, TodoItem
from noteanchor.recurrence import is_item_overdue
from noteanchor.ui.theme import ThemePalette, get_palette


class TodoRowWidget(QFrame):
    toggled = pyqtSignal(str, bool)
    edited = pyqtSignal(str, str)
    reminder_clicked = pyqtSignal(str)
    deleted = pyqtSignal(str)
    drag_requested = pyqtSignal(object, QPoint, QPoint)  # row, global_pos, local_hotspot

    def __init__(
        self,
        item: TodoItem,
        palette: ThemePalette,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.item_id = item.id
        self.is_completed = item.completed
        self._item = item
        self._palette = palette
        self._press_global: Optional[QPoint] = None
        self._press_local: Optional[QPoint] = None

        self.setProperty("class", "todoRow")
        self.setObjectName("todoRow")

        root = QHBoxLayout(self)
        root.setContentsMargins(2, 5, 4, 5)
        root.setSpacing(6)

        # Subtle drag grip handle on left
        self._grip = QLabel(self)
        self._grip.setFixedSize(14, 20)
        self._grip.setAlignment(Qt.AlignCenter)
        self._grip.setCursor(Qt.OpenHandCursor)
        self._grip.setToolTip("按住上下拖动排序")
        self._grip.setPixmap(svg_icon("grip", palette.muted, 13).pixmap(QSize(13, 13)))
        self._grip.setStyleSheet("background: transparent;")
        root.addWidget(self._grip, 0, Qt.AlignTop)

        # Custom circular checkbox button
        self._check_btn = QToolButton(self)
        self._check_btn.setFixedSize(20, 20)
        self._check_btn.setCursor(Qt.PointingHandCursor)
        self._check_btn.clicked.connect(
            lambda: self.toggled.emit(self.item_id, not self._item.completed)
        )
        self._apply_checkbox_style()
        root.addWidget(self._check_btn, 0, Qt.AlignTop)

        # Center column: text / inline editor + optional reminder badge
        center = QVBoxLayout()
        center.setContentsMargins(2, 0, 0, 0)
        center.setSpacing(3)

        self._label = QLabel(item.text, self)
        self._label.setWordWrap(True)
        self._label.setTextInteractionFlags(Qt.NoTextInteraction)
        self._label.setProperty(
            "class", "todoTextCompleted" if item.completed else "todoText"
        )
        self._label.setToolTip("按住上下拖动排序，双击编辑任务内容")
        center.addWidget(self._label)

        self._editor = QLineEdit(item.text, self)
        self._editor.setProperty("class", "todoInlineEdit")
        self._editor.hide()
        self._editor.returnPressed.connect(self._commit_edit)
        center.addWidget(self._editor)

        self._grip.installEventFilter(self)
        self._label.installEventFilter(self)
        self._editor.installEventFilter(self)

        badge_text, overdue = self._build_badge(item)
        if badge_text:
            badge_btn = QPushButton(badge_text, self)
            badge_btn.setCursor(Qt.PointingHandCursor)
            badge_btn.setProperty(
                "class", "reminderBadgeOverdue" if overdue else "reminderBadge"
            )
            badge_btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            badge_btn.setToolTip("点击修改提醒时间或循环规则")
            badge_btn.clicked.connect(lambda: self.reminder_clicked.emit(self.item_id))
            center.addWidget(badge_btn, 0, Qt.AlignLeft)

        root.addLayout(center, 1)

        # Right action icons
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(2)

        has_rem = item.reminder.enabled or bool(item.reminder.snooze_until)
        bell_btn = QToolButton(self)
        bell_btn.setProperty("class", "rowActionBtn")
        bell_btn.setFixedSize(24, 24)
        bell_btn.setCursor(Qt.PointingHandCursor)
        bell_btn.setToolTip("设置定时/循环提醒")
        bell_icon_name = "bell_filled" if has_rem else "bell"
        bell_color = palette.accent if has_rem else palette.muted
        bell_btn.setIcon(svg_icon(bell_icon_name, bell_color, 14))
        bell_btn.setIconSize(QSize(14, 14))
        bell_btn.clicked.connect(lambda: self.reminder_clicked.emit(self.item_id))
        actions.addWidget(bell_btn)

        del_btn = QToolButton(self)
        del_btn.setProperty("class", "rowActionBtn")
        del_btn.setFixedSize(24, 24)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setToolTip("删除任务")
        del_btn.setIcon(svg_icon("close", palette.muted, 13))
        del_btn.setIconSize(QSize(13, 13))
        del_btn.clicked.connect(lambda: self.deleted.emit(self.item_id))
        actions.addWidget(del_btn)

        root.addLayout(actions, 0)
        root.setAlignment(actions, Qt.AlignTop)

    def _apply_checkbox_style(self) -> None:
        p = self._palette
        if self._item.completed:
            self._check_btn.setIcon(svg_icon("check", "#FFFFFF", 12))
            self._check_btn.setIconSize(QSize(12, 12))
            self._check_btn.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {p.accent};
                    border: 1.5px solid {p.accent};
                    border-radius: 10px;
                }}
                """
            )
        else:
            self._check_btn.setIcon(svg_icon("check", "transparent", 12))
            self._check_btn.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {p.input_bg};
                    border: 1.5px solid {p.muted};
                    border-radius: 10px;
                }}
                QToolButton:hover {{
                    border-color: {p.accent};
                }}
                """
            )

    @staticmethod
    def _build_badge(item: TodoItem) -> Tuple[str, bool]:
        if item.reminder.snooze_until and not item.completed:
            try:
                dt = datetime.fromisoformat(item.reminder.snooze_until).astimezone()
                return (f"稍后至 {dt.strftime('%H:%M')}", False)
            except ValueError:
                pass
        if not item.reminder.enabled:
            return ("", False)
        summary = item.reminder.summary_text()
        overdue = is_item_overdue(item)
        if overdue:
            return (f"已逾期 · {summary}", True)
        return (summary, False)

    def set_drag_source_dimmed(self, dimmed: bool) -> None:
        if dimmed:
            self.setStyleSheet(
                f"QFrame#todoRow {{ background-color: {self._palette.hover_bg}; "
                f"border: 1px dashed {self._palette.accent}; border-radius: 8px; }}"
            )
        else:
            self.setStyleSheet("")

    def start_editing(self) -> None:
        self._press_global = None
        self._press_local = None
        self._label.hide()
        self._editor.setText(self._item.text)
        self._editor.show()
        self._editor.setFocus()
        self._editor.selectAll()

    def _commit_edit(self) -> None:
        if not self._editor.isVisible():
            return
        new_text = self._editor.text().strip()
        self._editor.hide()
        self._label.show()
        if new_text and new_text != self._item.text:
            self.edited.emit(self.item_id, new_text)

    def _cancel_edit(self) -> None:
        self._editor.hide()
        self._label.show()

    def _maybe_start_drag(self, global_pos: QPoint) -> bool:
        if self._press_global is None or self._press_local is None or self._editor.isVisible():
            return False
        threshold = max(4, QApplication.startDragDistance() // 2)
        if (global_pos - self._press_global).manhattanLength() >= threshold:
            hotspot = self._press_local
            self._press_global = None
            self._press_local = None
            self.drag_requested.emit(self, global_pos, hotspot)
            return True
        return False

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._editor.isVisible():
            self._press_global = event.globalPos()
            self._press_local = event.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (event.buttons() & Qt.LeftButton) and self._maybe_start_drag(event.globalPos()):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_global = None
        self._press_local = None
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj in (self._grip, self._label):
            if obj is self._label and event.type() == QEvent.MouseButtonDblClick:
                self.start_editing()
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                if not self._editor.isVisible():
                    self._press_global = event.globalPos()
                    self._press_local = obj.mapTo(self, event.pos())
                    return True
            if event.type() == QEvent.MouseMove and (event.buttons() & Qt.LeftButton):
                if self._maybe_start_drag(event.globalPos()):
                    return True
            if event.type() == QEvent.MouseButtonRelease:
                self._press_global = None
                self._press_local = None
                return False
        if obj is self._editor:
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self._cancel_edit()
                return True
            if event.type() == QEvent.FocusOut:
                self._commit_edit()
                return False
        return super().eventFilter(obj, event)


class _SortableListContainer(QWidget):
    """Pure in-widget pointer drag-and-drop list container.

    Avoids OS-level XDND so reordering works identically on X11 desktop-below mode,
    translucent frameless windows, locked windows, and Wayland.
    """

    reorder_requested = pyqtSignal(list)  # full ordered list of active item IDs

    def __init__(self, scroll_area: QScrollArea, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scroll = scroll_area
        self._accent_color = QColor("#2484D6")
        self._drop_indicator_y: Optional[int] = None

        # Active pointer-drag state
        self._dragging_row: Optional[TodoRowWidget] = None
        self._drag_hotspot = QPoint()
        self._ghost: Optional[QLabel] = None
        self._auto_scroll_dir = 0
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(30)
        self._scroll_timer.timeout.connect(self._tick_auto_scroll)

    def set_accent(self, hex_color: str) -> None:
        self._accent_color = QColor(hex_color)

    def _rows_for_group(self, is_completed: bool) -> List[TodoRowWidget]:
        rows: List[TodoRowWidget] = []
        layout = self.layout()
        if layout is None:
            return rows
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if isinstance(w, TodoRowWidget) and w.is_completed == is_completed:
                rows.append(w)
        return rows

    def _compute_drop_slot(self, is_completed: bool, y: int) -> Tuple[int, Optional[int]]:
        """Return (target_index_in_group, indicator_y_px)."""
        group_rows = self._rows_for_group(is_completed)
        if not group_rows:
            return (0, None)

        for idx, row in enumerate(group_rows):
            mid = row.y() + row.height() // 2
            if y < mid:
                return (idx, max(2, row.y() - 1))

        last = group_rows[-1]
        return (len(group_rows), last.y() + last.height() + 1)

    def begin_pointer_drag(self, row: TodoRowWidget, global_pos: QPoint, hotspot: QPoint) -> None:
        if self._dragging_row is not None:
            self.cancel_drag()

        group_rows = self._rows_for_group(row.is_completed)
        if len(group_rows) <= 1:
            return

        self._dragging_row = row
        self._drag_hotspot = hotspot
        row.set_drag_source_dimmed(True)

        # Create crisp translucent floating preview inside scroll viewport
        raw = row.grab()
        ghost_pix = QPixmap(raw.size())
        ghost_pix.fill(Qt.transparent)
        painter = QPainter(ghost_pix)
        painter.setOpacity(0.88)
        painter.drawPixmap(0, 0, raw)
        painter.end()

        ghost = QLabel(self._scroll.viewport())
        ghost.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        ghost.setPixmap(ghost_pix)
        ghost.resize(ghost_pix.size())
        ghost.setStyleSheet(
            f"background: transparent; border: 1px solid {self._accent_color.name()}; border-radius: 8px;"
        )
        ghost.show()
        ghost.raise_()
        self._ghost = ghost

        self.setCursor(Qt.ClosedHandCursor)
        self.grabMouse()
        self.setFocus()
        self._update_drag_position(global_pos)

    def _update_drag_position(self, global_pos: QPoint) -> None:
        if self._dragging_row is None:
            return
        local_pos = self.mapFromGlobal(global_pos)
        vp_pos = self._scroll.viewport().mapFromGlobal(global_pos)

        if self._ghost is not None:
            gx = max(0, min(self._scroll.viewport().width() - self._ghost.width(), 2))
            gy = vp_pos.y() - self._drag_hotspot.y()
            self._ghost.move(gx, gy)

        # Auto-scroll near top/bottom edge of viewport
        vp_h = self._scroll.viewport().height()
        margin = 26
        if vp_pos.y() < margin:
            self._auto_scroll_dir = -8
            if not self._scroll_timer.isActive():
                self._scroll_timer.start()
        elif vp_pos.y() > vp_h - margin:
            self._auto_scroll_dir = 8
            if not self._scroll_timer.isActive():
                self._scroll_timer.start()
        else:
            self._auto_scroll_dir = 0
            self._scroll_timer.stop()

        _, ind_y = self._compute_drop_slot(self._dragging_row.is_completed, local_pos.y())
        if ind_y != self._drop_indicator_y:
            self._drop_indicator_y = ind_y
            self.update()

    def _tick_auto_scroll(self) -> None:
        if self._dragging_row is None or self._auto_scroll_dir == 0:
            self._scroll_timer.stop()
            return
        vbar = self._scroll.verticalScrollBar()
        vbar.setValue(vbar.value() + self._auto_scroll_dir)

    def _finish_drag(self, global_pos: QPoint) -> None:
        row = self._dragging_row
        if row is None:
            return

        local_pos = self.mapFromGlobal(global_pos)
        is_completed = row.is_completed
        dragged_id = row.item_id

        pending_ids = [r.item_id for r in self._rows_for_group(False)]
        completed_ids = [r.item_id for r in self._rows_for_group(True)]
        target_group = completed_ids if is_completed else pending_ids

        target_idx, _ = self._compute_drop_slot(is_completed, local_pos.y())
        self.cancel_drag()

        if dragged_id not in target_group:
            return

        old_idx = target_group.index(dragged_id)
        target_group.pop(old_idx)
        if target_idx > old_idx:
            target_idx -= 1
        target_idx = max(0, min(target_idx, len(target_group)))
        target_group.insert(target_idx, dragged_id)

        if target_idx != old_idx:
            new_order = pending_ids + completed_ids
            QTimer.singleShot(0, lambda order=new_order: self.reorder_requested.emit(order))

    def cancel_drag(self) -> None:
        self._scroll_timer.stop()
        self._auto_scroll_dir = 0
        if self._dragging_row is not None:
            try:
                self._dragging_row.set_drag_source_dimmed(False)
            except RuntimeError:
                pass
            self._dragging_row = None
        if self._ghost is not None:
            self._ghost.hide()
            self._ghost.deleteLater()
            self._ghost = None
        if self.mouseGrabber() is self:
            self.releaseMouse()
        self.unsetCursor()
        self._drop_indicator_y = None
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging_row is not None:
            self._update_drag_position(event.globalPos())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging_row is not None:
            self._finish_drag(event.globalPos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if self._dragging_row is not None and event.key() == Qt.Key_Escape:
            self.cancel_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._drop_indicator_y is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._accent_color)
        y = self._drop_indicator_y
        painter.drawEllipse(4, y - 3, 7, 7)
        painter.drawRoundedRect(10, y - 1, max(20, self.width() - 18), 2, 1, 1)
        painter.end()


class TodoView(QWidget):
    """Interactive todo list view with quick input, pointer drag-reorder, and completed section."""

    item_added = pyqtSignal(str)
    item_toggled = pyqtSignal(str, bool)
    item_edited = pyqtSignal(str, str)
    item_reminder_requested = pyqtSignal(str)
    item_deleted = pyqtSignal(str)
    items_reordered = pyqtSignal(list)
    clear_completed_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._palette = get_palette("sky")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 0)
        layout.setSpacing(8)

        # Quick add bar
        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(6)

        self._input = QLineEdit(self)
        self._input.setObjectName("quickAddInput")
        self._input.setPlaceholderText("输入今日待办，按 Enter 添加...")
        self._input.returnPressed.connect(self._on_add)
        input_row.addWidget(self._input, 1)

        self._add_btn = QToolButton(self)
        self._add_btn.setObjectName("quickAddBtn")
        self._add_btn.setFixedSize(32, 32)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.setToolTip("添加待办 (Enter)")
        self._add_btn.setIcon(svg_icon("plus", "#FFFFFF", 16))
        self._add_btn.setIconSize(QSize(16, 16))
        self._add_btn.clicked.connect(self._on_add)
        input_row.addWidget(self._add_btn)
        layout.addLayout(input_row)

        # Scroll area for sortable rows
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("todoScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)

        self._list_widget = _SortableListContainer(self._scroll)
        self._list_widget.setObjectName("todoListContent")
        self._list_widget.reorder_requested.connect(self.items_reordered.emit)
        self._list_layout = QVBoxLayout(self._list_widget)
        self._list_layout.setContentsMargins(0, 2, 2, 8)
        self._list_layout.setSpacing(3)
        self._list_layout.setAlignment(Qt.AlignTop)
        self._scroll.setWidget(self._list_widget)
        layout.addWidget(self._scroll, 1)

        # Footer
        footer = QFrame(self)
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(2, 6, 2, 8)
        footer_layout.setSpacing(6)

        self._status_label = QLabel("待完成 0 项", footer)
        self._status_label.setObjectName("footerStatus")
        footer_layout.addWidget(self._status_label, 1)

        self._clear_btn = QPushButton("清理已完成", footer)
        self._clear_btn.setObjectName("clearCompletedBtn")
        self._clear_btn.setCursor(Qt.PointingHandCursor)
        self._clear_btn.setToolTip("仅清理已完成的一次性任务，保留每日循环任务")
        self._clear_btn.clicked.connect(self.clear_completed_requested.emit)
        self._clear_btn.hide()
        footer_layout.addWidget(self._clear_btn, 0)

        layout.addWidget(footer)

    def focus_input(self) -> None:
        self._input.setFocus()

    def _on_add(self) -> None:
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self.item_added.emit(text)

    def render_tab(self, tab: NoteTab, palette: ThemePalette) -> None:
        self._palette = palette
        self._list_widget.cancel_drag()
        self._list_widget.set_accent(palette.accent)

        while self._list_layout.count():
            child = self._list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        items = tab.active_items()
        pending = [it for it in items if not it.completed]
        completed = [it for it in items if it.completed]

        if not items:
            empty = QLabel("还没有任务，在上方敲一行按 Enter 即可记录", self._list_widget)
            empty.setObjectName("emptyHint")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignCenter)
            empty.setContentsMargins(12, 36, 12, 12)
            self._list_layout.addWidget(empty)
        else:
            for item in pending:
                self._add_row(item, palette)

            if completed:
                divider = QLabel(f"已完成（{len(completed)}）", self._list_widget)
                divider.setObjectName("completedDivider")
                self._list_layout.addWidget(divider)
                for item in completed:
                    self._add_row(item, palette)

        clearable = sum(1 for it in completed if not it.reminder.is_recurring())
        if completed:
            self._status_label.setText(f"待完成 {len(pending)} 项 · 已完成 {len(completed)} 项")
        else:
            self._status_label.setText(f"待完成 {len(pending)} 项")
        self._clear_btn.setVisible(clearable > 0)

    def _add_row(self, item: TodoItem, palette: ThemePalette) -> None:
        row = TodoRowWidget(item, palette, self._list_widget)
        row.toggled.connect(self.item_toggled.emit)
        row.edited.connect(self.item_edited.emit)
        row.reminder_clicked.connect(self.item_reminder_requested.emit)
        row.deleted.connect(self.item_deleted.emit)
        row.drag_requested.connect(self._list_widget.begin_pointer_drag)
        self._list_layout.addWidget(row)
