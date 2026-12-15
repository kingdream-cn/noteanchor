"""Todo checklist view with tomorrow planning section, long-term progress bars, and pointer drag."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import (
    NoteTab,
    ProgressConfig,
    TodoItem,
    format_scheduled_badge,
    format_scheduled_short,
    local_now,
    today_local_str,
)
from noteanchor.recurrence import is_item_overdue
from noteanchor.ui.theme import ThemePalette, get_palette


class _ProgressTrackWidget(QWidget):
    """Clickable, sleek rounded horizontal progress track for long-term tasks."""

    ratio_clicked = pyqtSignal(float)  # 0.0 .. 1.0
    double_clicked = pyqtSignal()

    def __init__(
        self,
        percent: int,
        track_color: str,
        fill_color: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._percent = max(0, min(100, int(percent)))
        self._track_color = QColor(track_color)
        self._fill_color = QColor(fill_color)
        self.setFixedHeight(14)
        self.setMinimumWidth(68)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击进度条直接定位进度，双击打开详细设置")

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            w = max(1, self.width())
            ratio = max(0.0, min(1.0, event.x() / float(w)))
            self.ratio_clicked.emit(ratio)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)

        bar_h = 6.0
        y = (self.height() - bar_h) / 2.0
        w = float(self.width())
        radius = bar_h / 2.0

        painter.setBrush(self._track_color)
        painter.drawRoundedRect(QRectF(0.0, y, w, bar_h), radius, radius)

        if self._percent > 0:
            fill_w = max(bar_h, w * (self._percent / 100.0))
            fill_w = min(w, fill_w)
            painter.setBrush(self._fill_color)
            painter.drawRoundedRect(QRectF(0.0, y, fill_w, bar_h), radius, radius)
        painter.end()


class TodoRowWidget(QFrame):
    toggled = pyqtSignal(str, bool)
    edited = pyqtSignal(str, str)
    reminder_clicked = pyqtSignal(str)
    progress_clicked = pyqtSignal(str)
    progress_stepped = pyqtSignal(str, int)  # item_id, direction (-1 or +1)
    progress_ratio_set = pyqtSignal(str, float)  # item_id, ratio 0..1
    move_day_requested = pyqtSignal(str, bool)  # item_id, to_tomorrow
    schedule_pick_requested = pyqtSignal(str, object)  # item_id, anchor_widget
    deleted = pyqtSignal(str)
    drag_requested = pyqtSignal(object, QPoint, QPoint)  # row, global_pos, local_hotspot

    def __init__(
        self,
        item: TodoItem,
        palette: ThemePalette,
        group_key: str,  # "today", "tomorrow", or "completed"
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.item_id = item.id
        self.group_key = group_key
        self.is_completed = group_key == "completed"
        self._item = item
        self._palette = palette
        self._press_global: Optional[QPoint] = None
        self._press_local: Optional[QPoint] = None

        self.setProperty("class", "todoRow")
        self.setObjectName("todoRow")
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._open_context_menu)

        root = QHBoxLayout(self)
        root.setContentsMargins(2, 5, 4, 5)
        root.setSpacing(5)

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

        # Center column: text / inline editor + optional progress bar + badges
        center = QVBoxLayout()
        center.setContentsMargins(2, 0, 0, 0)
        center.setSpacing(4)

        self._label = QLabel(item.text, self)
        self._label.setWordWrap(True)
        self._label.setTextInteractionFlags(Qt.NoTextInteraction)
        self._label.setProperty(
            "class", "todoTextCompleted" if item.completed else "todoText"
        )
        self._label.setToolTip("按住上下拖动排序，双击编辑任务内容，右键更多操作")
        center.addWidget(self._label)

        self._editor = QLineEdit(item.text, self)
        self._editor.setProperty("class", "todoInlineEdit")
        self._editor.hide()
        self._editor.returnPressed.connect(self._commit_edit)
        center.addWidget(self._editor)

        self._grip.installEventFilter(self)
        self._label.installEventFilter(self)
        self._editor.installEventFilter(self)

        # Optional inline progress bar for long-term tasks
        if item.progress.enabled:
            prog_row = QHBoxLayout()
            prog_row.setContentsMargins(0, 1, 0, 0)
            prog_row.setSpacing(4)

            track_bg = "#334155" if palette.is_dark else palette.border
            track = _ProgressTrackWidget(
                item.progress.percent(),
                track_bg,
                palette.accent,
                self,
            )
            track.ratio_clicked.connect(
                lambda r: self.progress_ratio_set.emit(self.item_id, r)
            )
            track.double_clicked.connect(
                lambda: self.progress_clicked.emit(self.item_id)
            )
            prog_row.addWidget(track, 1)

            prog_lbl = QLabel(item.progress.compact_label(), self)
            prog_lbl.setProperty("class", "progressLabel")
            prog_row.addWidget(prog_lbl, 0)

            step_delta = item.progress.step_delta()
            unit_hint = "%" if item.progress.mode == "percent" else ""

            minus_btn = QToolButton(self)
            minus_btn.setProperty("class", "progressStepBtn")
            minus_btn.setText("−")
            minus_btn.setFixedSize(18, 18)
            minus_btn.setCursor(Qt.PointingHandCursor)
            minus_btn.setToolTip(f"减少进度 (-{step_delta}{unit_hint})")
            minus_btn.clicked.connect(lambda: self.progress_stepped.emit(self.item_id, -1))
            prog_row.addWidget(minus_btn, 0)

            plus_btn = QToolButton(self)
            plus_btn.setProperty("class", "progressStepBtn")
            plus_btn.setText("+")
            plus_btn.setFixedSize(18, 18)
            plus_btn.setCursor(Qt.PointingHandCursor)
            plus_btn.setToolTip(f"推进进度 (+{step_delta}{unit_hint})")
            plus_btn.clicked.connect(lambda: self.progress_stepped.emit(self.item_id, 1))
            prog_row.addWidget(plus_btn, 0)

            center.addLayout(prog_row)

        # Badges row (tomorrow tag and/or reminder badge)
        badge_text, overdue = self._build_badge(item)
        show_tomorrow_pill = group_key == "tomorrow"
        if badge_text or show_tomorrow_pill:
            badges_row = QHBoxLayout()
            badges_row.setContentsMargins(0, 0, 0, 0)
            badges_row.setSpacing(5)

            if show_tomorrow_pill:
                today_ymd = today_local_str()
                date_label = (
                    format_scheduled_badge(item.scheduled_date, today_ymd)
                    if item.scheduled_date
                    else "明日"
                )
                tm_btn = QPushButton(f"{date_label} · 移入今日", self)
                tm_btn.setCursor(Qt.PointingHandCursor)
                tm_btn.setProperty("class", "tomorrowPill")
                tm_btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
                tm_btn.setToolTip("点击立即移入今日待办；右键可重新排期到其他日期")
                tm_btn.clicked.connect(lambda: self.move_day_requested.emit(self.item_id, False))
                badges_row.addWidget(tm_btn, 0, Qt.AlignLeft)

            if badge_text:
                badge_btn = QPushButton(badge_text, self)
                badge_btn.setCursor(Qt.PointingHandCursor)
                badge_btn.setProperty(
                    "class", "reminderBadgeOverdue" if overdue else "reminderBadge"
                )
                badge_btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
                badge_btn.setToolTip("点击修改提醒时间或循环规则")
                badge_btn.clicked.connect(lambda: self.reminder_clicked.emit(self.item_id))
                badges_row.addWidget(badge_btn, 0, Qt.AlignLeft)

            badges_row.addStretch(1)
            center.addLayout(badges_row)

        root.addLayout(center, 1)

        # Right action icons (compact 22x22)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(1)

        prog_btn = QToolButton(self)
        prog_btn.setProperty("class", "rowActionBtn")
        prog_btn.setFixedSize(22, 22)
        prog_btn.setCursor(Qt.PointingHandCursor)
        prog_btn.setToolTip(
            f"修改长期进度（当前 {item.progress.compact_label()}）"
            if item.progress.enabled
            else "开启长期任务进度条"
        )
        prog_icon = "progress_active" if item.progress.enabled else "progress"
        prog_color = palette.accent if item.progress.enabled else palette.muted
        prog_btn.setIcon(svg_icon(prog_icon, prog_color, 13))
        prog_btn.setIconSize(QSize(13, 13))
        prog_btn.clicked.connect(lambda: self.progress_clicked.emit(self.item_id))
        actions.addWidget(prog_btn)

        has_rem = item.reminder.enabled or bool(item.reminder.snooze_until)
        bell_btn = QToolButton(self)
        bell_btn.setProperty("class", "rowActionBtn")
        bell_btn.setFixedSize(22, 22)
        bell_btn.setCursor(Qt.PointingHandCursor)
        bell_btn.setToolTip("设置定时/循环提醒")
        bell_icon_name = "bell_filled" if has_rem else "bell"
        bell_color = palette.accent if has_rem else palette.muted
        bell_btn.setIcon(svg_icon(bell_icon_name, bell_color, 13))
        bell_btn.setIconSize(QSize(13, 13))
        bell_btn.clicked.connect(lambda: self.reminder_clicked.emit(self.item_id))
        actions.addWidget(bell_btn)

        del_btn = QToolButton(self)
        del_btn.setProperty("class", "rowActionBtn")
        del_btn.setFixedSize(22, 22)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setToolTip("删除任务（5 秒内可撤销）")
        del_btn.setIcon(svg_icon("close", palette.muted, 12))
        del_btn.setIconSize(QSize(12, 12))
        del_btn.clicked.connect(lambda: self.deleted.emit(self.item_id))
        actions.addWidget(del_btn)

        root.addLayout(actions, 0)
        root.setAlignment(actions, Qt.AlignTop)

    def _open_context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        act_move_day = None
        act_pick_date = None
        if self.group_key == "today":
            act_move_day = menu.addAction(
                svg_icon("calendar", self._palette.accent, 14), "移至明日计划"
            )
            act_pick_date = menu.addAction(
                svg_icon("calendar", self._palette.muted, 14), "排期到指定日期..."
            )
        elif self.group_key == "tomorrow":
            act_move_day = menu.addAction(
                svg_icon("calendar", self._palette.accent, 14), "移入今日待办"
            )
            act_pick_date = menu.addAction(
                svg_icon("calendar", self._palette.muted, 14), "修改排期日期..."
            )

        act_prog = menu.addAction(
            svg_icon("progress", self._palette.accent, 14),
            "调整长期任务进度..." if self._item.progress.enabled else "开启长期任务进度条...",
        )
        act_rem = menu.addAction(svg_icon("bell", self._palette.accent, 14), "设置定时 / 循环提醒...")
        act_edit = menu.addAction("编辑任务文字")
        menu.addSeparator()
        act_del = menu.addAction("删除任务")

        chosen = menu.exec_(self.mapToGlobal(pos))
        if chosen is None:
            return
        if act_move_day is not None and chosen == act_move_day:
            self.move_day_requested.emit(self.item_id, self.group_key == "today")
        elif act_pick_date is not None and chosen == act_pick_date:
            self.schedule_pick_requested.emit(self.item_id, self)
        elif chosen == act_prog:
            self.progress_clicked.emit(self.item_id)
        elif chosen == act_rem:
            self.reminder_clicked.emit(self.item_id)
        elif chosen == act_edit:
            self.start_editing()
        elif chosen == act_del:
            self.deleted.emit(self.item_id)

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
    """Pure in-widget pointer drag-and-drop list container supporting today/tomorrow/completed groups."""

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

    def _rows_for_group(self, group_key: str) -> List[TodoRowWidget]:
        rows: List[TodoRowWidget] = []
        layout = self.layout()
        if layout is None:
            return rows
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if isinstance(w, TodoRowWidget) and w.group_key == group_key:
                rows.append(w)
        return rows

    def _compute_drop_slot(self, group_key: str, y: int) -> Tuple[int, Optional[int]]:
        """Return (target_index_in_group, indicator_y_px)."""
        group_rows = self._rows_for_group(group_key)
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

        group_rows = self._rows_for_group(row.group_key)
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

        _, ind_y = self._compute_drop_slot(self._dragging_row.group_key, local_pos.y())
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
        group_key = row.group_key
        dragged_id = row.item_id

        groups = {
            "today": [r.item_id for r in self._rows_for_group("today")],
            "tomorrow": [r.item_id for r in self._rows_for_group("tomorrow")],
            "completed": [r.item_id for r in self._rows_for_group("completed")],
        }
        target_group = groups[group_key]

        target_idx, _ = self._compute_drop_slot(group_key, local_pos.y())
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
            new_order = groups["today"] + groups["tomorrow"] + groups["completed"]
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
    """Interactive todo list with Today/Tomorrow/Calendar quick-add, future section, and progress bars."""

    item_added = pyqtSignal(str, object)  # text, scheduled_date (None or "YYYY-MM-DD")
    item_toggled = pyqtSignal(str, bool)
    item_edited = pyqtSignal(str, str)
    item_reminder_requested = pyqtSignal(str)
    item_progress_requested = pyqtSignal(str)
    item_progress_stepped = pyqtSignal(str, int)
    item_progress_ratio_set = pyqtSignal(str, float)
    item_move_day_requested = pyqtSignal(str, bool)  # item_id, to_tomorrow
    item_schedule_date_requested = pyqtSignal(str, object)  # item_id, scheduled_date
    item_deleted = pyqtSignal(str)
    items_reordered = pyqtSignal(list)
    clear_completed_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._palette = get_palette("sky")
        self._tomorrow_expanded = True
        self._last_tab: Optional[NoteTab] = None
        self._target_scheduled_date: Optional[str] = None
        self._calendar_popup = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 0)
        layout.setSpacing(8)

        # Quick add bar with Today/Tomorrow toggle + Calendar date picker
        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(4)

        self._input = QLineEdit(self)
        self._input.setObjectName("quickAddInput")
        self._input.setPlaceholderText("输入今日待办，按 Enter 添加...")
        self._input.returnPressed.connect(self._on_add)
        input_row.addWidget(self._input, 1)

        self._day_toggle = QPushButton("今日", self)
        self._day_toggle.setObjectName("dayTargetToggle")
        self._day_toggle.setCheckable(True)
        self._day_toggle.setFixedHeight(32)
        self._day_toggle.setCursor(Qt.PointingHandCursor)
        self._day_toggle.setToolTip("一键切换「今日 / 明日」；右侧日历图标可选任意未来日期")
        self._day_toggle.clicked.connect(self._on_day_toggle_clicked)
        input_row.addWidget(self._day_toggle, 0)

        self._cal_btn = QToolButton(self)
        self._cal_btn.setObjectName("calendarPickBtn")
        self._cal_btn.setFixedSize(30, 32)
        self._cal_btn.setCursor(Qt.PointingHandCursor)
        self._cal_btn.setToolTip("打开迷你日历选择任意未来排期日期")
        self._cal_btn.clicked.connect(self._on_open_input_calendar)
        input_row.addWidget(self._cal_btn, 0)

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
        self._sync_day_controls()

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
        self._clear_btn.setToolTip("仅清理已完成的一次性任务，保留每日循环任务与每日总结日志")
        self._clear_btn.clicked.connect(self.clear_completed_requested.emit)
        self._clear_btn.hide()
        footer_layout.addWidget(self._clear_btn, 0)

        layout.addWidget(footer)

    def focus_input(self) -> None:
        self._input.setFocus()

    @staticmethod
    def _tomorrow_ymd() -> str:
        return (local_now() + timedelta(days=1)).strftime("%Y-%m-%d")

    def _planned_by_date_map(self) -> Dict[str, List[str]]:
        planned: Dict[str, List[str]] = {}
        if self._last_tab is None:
            return planned
        today = today_local_str()
        for it in self._last_tab.active_items():
            if not it.completed and it.is_scheduled_future(today) and it.scheduled_date:
                planned.setdefault(it.scheduled_date, []).append(it.text)
        return planned

    def set_target_schedule_date(self, date_ymd: Optional[str]) -> None:
        today = today_local_str()
        if date_ymd and date_ymd > today:
            self._target_scheduled_date = date_ymd
        else:
            self._target_scheduled_date = None
        self._sync_day_controls()

    def _sync_day_controls(self) -> None:
        today = today_local_str()
        if self._target_scheduled_date and self._target_scheduled_date <= today:
            self._target_scheduled_date = None

        target = self._target_scheduled_date
        is_future = target is not None
        self._day_toggle.blockSignals(True)
        self._day_toggle.setChecked(is_future)
        self._day_toggle.setText(format_scheduled_short(target, today))
        self._day_toggle.blockSignals(False)

        if is_future and target:
            badge = format_scheduled_badge(target, today)
            self._day_toggle.setToolTip(f"当前录入目标：{badge}（点击一键切回今日）")
            self._input.setPlaceholderText(f"输入 {badge} 计划，到期零点自动转入今日...")
        else:
            self._day_toggle.setToolTip("一键切换「今日 / 明日」；右侧日历图标可选任意未来日期")
            self._input.setPlaceholderText("输入今日待办，按 Enter 添加...")

        cal_color = self._palette.accent if is_future else self._palette.muted
        self._cal_btn.setIcon(svg_icon("calendar", cal_color, 14))
        self._cal_btn.setIconSize(QSize(14, 14))
        self._cal_btn.setProperty("active", is_future)
        self._cal_btn.style().unpolish(self._cal_btn)
        self._cal_btn.style().polish(self._cal_btn)

    def _on_day_toggle_clicked(self, checked: bool) -> None:
        if checked:
            self.set_target_schedule_date(self._tomorrow_ymd())
        else:
            self.set_target_schedule_date(None)

    def _on_open_input_calendar(self) -> None:
        from noteanchor.ui.calendar_popup import ScheduleCalendarPopup

        popup = ScheduleCalendarPopup(
            current_date=self._target_scheduled_date,
            planned_by_date=self._planned_by_date_map(),
            palette=self._palette,
            title="安排新任务日期",
            parent=self,
        )
        popup.date_selected.connect(self._on_input_calendar_picked)
        self._calendar_popup = popup
        popup.popup_below(self._cal_btn)

    def _on_input_calendar_picked(self, date_ymd: Optional[str]) -> None:
        self.set_target_schedule_date(date_ymd)
        self._input.setFocus()

    def _on_open_item_calendar(self, item_id: str, anchor: QWidget) -> None:
        if self._last_tab is None:
            return
        target_item = next(
            (it for it in self._last_tab.active_items() if it.id == item_id), None
        )
        if target_item is None:
            return
        from noteanchor.ui.calendar_popup import ScheduleCalendarPopup

        popup = ScheduleCalendarPopup(
            current_date=target_item.scheduled_date,
            planned_by_date=self._planned_by_date_map(),
            palette=self._palette,
            title="选择任务排期日期",
            parent=self,
        )
        popup.date_selected.connect(
            lambda ymd, iid=item_id: self.item_schedule_date_requested.emit(iid, ymd)
        )
        self._calendar_popup = popup
        popup.popup_below(anchor)

    def _on_add(self) -> None:
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        today = today_local_str()
        target = (
            self._target_scheduled_date
            if (self._target_scheduled_date and self._target_scheduled_date > today)
            else None
        )
        if target is not None:
            self._tomorrow_expanded = True
        self.item_added.emit(text, target)

    def _toggle_tomorrow_section(self) -> None:
        self._tomorrow_expanded = not self._tomorrow_expanded
        if self._last_tab is not None:
            self.render_tab(self._last_tab, self._palette)

    def render_tab(self, tab: NoteTab, palette: ThemePalette) -> None:
        self._last_tab = tab
        self._palette = palette
        self._sync_day_controls()
        self._list_widget.cancel_drag()
        self._list_widget.set_accent(palette.accent)

        while self._list_layout.count():
            child = self._list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        today = today_local_str()
        tomorrow = self._tomorrow_ymd()
        items = tab.active_items()
        today_pending = [it for it in items if not it.completed and not it.is_scheduled_future(today)]
        tomorrow_items = [it for it in items if not it.completed and it.is_scheduled_future(today)]
        tomorrow_items.sort(key=lambda it: it.scheduled_date or "")
        completed = [it for it in items if it.completed]
        has_later_future = any(
            it.scheduled_date and it.scheduled_date > tomorrow for it in tomorrow_items
        )

        if not items:
            empty = QLabel("还没有任务，在上方敲一行按 Enter 即可记录", self._list_widget)
            empty.setObjectName("emptyHint")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignCenter)
            empty.setContentsMargins(12, 36, 12, 12)
            self._list_layout.addWidget(empty)
        else:
            for item in today_pending:
                self._add_row(item, palette, "today")

            if tomorrow_items:
                arrow = "▾" if self._tomorrow_expanded else "▸"
                if has_later_future:
                    header_text = (
                        f"{arrow} 后续计划（{len(tomorrow_items)}）· 到期零点自动转入今日"
                    )
                else:
                    header_text = (
                        f"{arrow} 明日计划（{len(tomorrow_items)}）· 次日零点自动转入今日"
                    )
                tm_header = QPushButton(header_text, self._list_widget)
                tm_header.setObjectName("tomorrowHeaderBtn")
                tm_header.setCursor(Qt.PointingHandCursor)
                tm_header.clicked.connect(self._toggle_tomorrow_section)
                self._list_layout.addWidget(tm_header)

                if self._tomorrow_expanded:
                    for item in tomorrow_items:
                        self._add_row(item, palette, "tomorrow")

            if completed:
                divider = QLabel(f"已完成（{len(completed)}）", self._list_widget)
                divider.setObjectName("completedDivider")
                self._list_layout.addWidget(divider)
                for item in completed:
                    self._add_row(item, palette, "completed")

        clearable = sum(1 for it in completed if not it.reminder.is_recurring())
        parts = [f"待完成 {len(today_pending)} 项"]
        if tomorrow_items:
            parts.append(
                f"后续 {len(tomorrow_items)} 项" if has_later_future else f"明日 {len(tomorrow_items)} 项"
            )
        if completed:
            parts.append(f"已完成 {len(completed)} 项")
        self._status_label.setText(" · ".join(parts))
        self._clear_btn.setVisible(clearable > 0)

    def _add_row(self, item: TodoItem, palette: ThemePalette, group_key: str) -> None:
        row = TodoRowWidget(item, palette, group_key, self._list_widget)
        row.toggled.connect(self.item_toggled.emit)
        row.edited.connect(self.item_edited.emit)
        row.reminder_clicked.connect(self.item_reminder_requested.emit)
        row.progress_clicked.connect(self.item_progress_requested.emit)
        row.progress_stepped.connect(self.item_progress_stepped.emit)
        row.progress_ratio_set.connect(self.item_progress_ratio_set.emit)
        row.move_day_requested.connect(self.item_move_day_requested.emit)
        row.schedule_pick_requested.connect(self._on_open_item_calendar)
        row.deleted.connect(self.item_deleted.emit)
        row.drag_requested.connect(self._list_widget.begin_pointer_drag)
        self._list_layout.addWidget(row)
