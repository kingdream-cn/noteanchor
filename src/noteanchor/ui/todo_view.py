"""Todo checklist view with inline edit, drag-and-drop reordering, and integrated reminders."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from PyQt5.QtCore import QEvent, QMimeData, QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QDrag, QPainter, QPixmap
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

_MIME_TODO_ITEM = "application/x-noteanchor-todo-id"


class TodoRowWidget(QFrame):
    toggled = pyqtSignal(str, bool)
    edited = pyqtSignal(str, str)
    reminder_clicked = pyqtSignal(str)
    deleted = pyqtSignal(str)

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
        self._drag_start_pos: Optional[QPoint] = None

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
        self._label.setToolTip("按住可拖动排序，双击编辑任务内容")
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

    def start_editing(self) -> None:
        self._drag_start_pos = None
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

    def _begin_drag(self, hotspot: QPoint) -> None:
        drag = QDrag(self)
        mime = QMimeData()
        payload = f"{'1' if self.is_completed else '0'}:{self.item_id}".encode("utf-8")
        mime.setData(_MIME_TODO_ITEM, payload)
        drag.setMimeData(mime)

        # Render a crisp translucent floating ghost of this row
        raw = self.grab()
        ghost = QPixmap(raw.size())
        ghost.fill(Qt.transparent)
        painter = QPainter(ghost)
        painter.setOpacity(0.86)
        painter.drawPixmap(0, 0, raw)
        painter.end()
        drag.setPixmap(ghost)
        drag.setHotSpot(hotspot)

        self._grip.setCursor(Qt.ClosedHandCursor)
        drag.exec_(Qt.MoveAction)
        try:
            self._grip.setCursor(Qt.OpenHandCursor)
        except RuntimeError:
            pass

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._editor.isVisible():
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_start_pos is not None
            and (event.buttons() & Qt.LeftButton)
            and not self._editor.isVisible()
        ):
            if (event.pos() - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                hotspot = self._drag_start_pos
                self._drag_start_pos = None
                self._begin_drag(hotspot)
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_start_pos = None
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj in (self._grip, self._label):
            if obj is self._label and event.type() == QEvent.MouseButtonDblClick:
                self.start_editing()
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                if not self._editor.isVisible():
                    self._drag_start_pos = obj.mapTo(self, event.pos())
                return False
            if event.type() == QEvent.MouseMove and (event.buttons() & Qt.LeftButton):
                if self._drag_start_pos is not None and not self._editor.isVisible():
                    cur_pos = obj.mapTo(self, event.pos())
                    if (cur_pos - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                        hotspot = self._drag_start_pos
                        self._drag_start_pos = None
                        self._begin_drag(hotspot)
                        return True
            if event.type() == QEvent.MouseButtonRelease:
                self._drag_start_pos = None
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
    """Scroll content widget supporting drag-and-drop reordering with live drop indicator."""

    reorder_requested = pyqtSignal(list)  # full ordered list of active item IDs

    def __init__(self, scroll_area: QScrollArea, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scroll = scroll_area
        self._accent_color = QColor("#2484D6")
        self._drop_indicator_y: Optional[int] = None
        self.setAcceptDrops(True)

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

    def _all_rows(self) -> List[TodoRowWidget]:
        rows: List[TodoRowWidget] = []
        layout = self.layout()
        if layout is None:
            return rows
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if isinstance(w, TodoRowWidget):
                rows.append(w)
        return rows

    @staticmethod
    def _decode_mime(mime: QMimeData) -> Optional[Tuple[bool, str]]:
        if not mime.hasFormat(_MIME_TODO_ITEM):
            return None
        raw = bytes(mime.data(_MIME_TODO_ITEM)).decode("utf-8", errors="ignore")
        if ":" not in raw:
            return None
        flag, item_id = raw.split(":", 1)
        if not item_id:
            return None
        return (flag == "1", item_id)

    def _compute_drop_slot(self, is_completed: bool, y: int) -> Tuple[int, Optional[int]]:
        """Return (target_index_in_group, indicator_y_px)."""
        group_rows = self._rows_for_group(is_completed)
        if not group_rows:
            return (0, None)

        for idx, row in enumerate(group_rows):
            mid = row.y() + row.height() // 2
            if y < mid:
                return (idx, max(1, row.y() - 1))

        last = group_rows[-1]
        return (len(group_rows), last.y() + last.height() + 1)

    def _auto_scroll(self, pos: QPoint) -> None:
        vp_pos = self.mapTo(self._scroll.viewport(), pos)
        vp_h = self._scroll.viewport().height()
        vbar = self._scroll.verticalScrollBar()
        margin = 28
        if vp_pos.y() < margin:
            vbar.setValue(vbar.value() - 10)
        elif vp_pos.y() > vp_h - margin:
            vbar.setValue(vbar.value() + 10)

    def dragEnterEvent(self, event) -> None:
        if self._decode_mime(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        decoded = self._decode_mime(event.mimeData())
        if decoded is None:
            event.ignore()
            return
        is_completed, _ = decoded
        pos = event.pos()
        self._auto_scroll(pos)
        _, ind_y = self._compute_drop_slot(is_completed, pos.y())
        if ind_y != self._drop_indicator_y:
            self._drop_indicator_y = ind_y
            self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._drop_indicator_y = None
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._drop_indicator_y = None
        self.update()

        decoded = self._decode_mime(event.mimeData())
        if decoded is None:
            event.ignore()
            return

        is_completed, dragged_id = decoded
        pending_ids = [r.item_id for r in self._rows_for_group(False)]
        completed_ids = [r.item_id for r in self._rows_for_group(True)]
        target_group = completed_ids if is_completed else pending_ids

        if dragged_id not in target_group:
            event.ignore()
            return

        target_idx, _ = self._compute_drop_slot(is_completed, event.pos().y())
        old_idx = target_group.index(dragged_id)

        target_group.pop(old_idx)
        if target_idx > old_idx:
            target_idx -= 1
        target_idx = max(0, min(target_idx, len(target_group)))
        target_group.insert(target_idx, dragged_id)

        new_order = pending_ids + completed_ids
        event.acceptProposedAction()
        # Defer rebuild until after QDrag.exec_() exits cleanly.
        QTimer.singleShot(0, lambda order=new_order: self.reorder_requested.emit(order))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._drop_indicator_y is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._accent_color)
        y = self._drop_indicator_y
        # Crisp 2px insertion line with small left anchor dot
        painter.drawEllipse(4, y - 3, 7, 7)
        painter.drawRoundedRect(10, y - 1, max(20, self.width() - 18), 2, 1, 1)
        painter.end()


class TodoView(QWidget):
    """Interactive todo list view with quick input, drag-reorder, and completed section."""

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
        self._list_layout.addWidget(row)
