"""Left vertical colored folder-tab rail with pointer drag-reorder and wheel switching."""

from __future__ import annotations

import time
from typing import List, Optional, Tuple

from PyQt5.QtCore import QEvent, QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QMenu,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import NoteTab
from noteanchor.ui.theme import PALETTE_ORDER, PALETTES, get_palette


class TabButton(QToolButton):
    tab_clicked = pyqtSignal(str)
    context_requested = pyqtSignal(str, QPoint)
    drag_requested = pyqtSignal(object, QPoint, QPoint)  # btn, global_pos, local_hotspot

    def __init__(self, tab: NoteTab, active: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.tab_id = tab.id
        self._active = active
        self._tab = tab
        self._press_global: Optional[QPoint] = None
        self._press_local: Optional[QPoint] = None
        self._drag_triggered = False

        self.setCursor(Qt.PointingHandCursor)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context)
        self.update_visual(tab, active)

    def update_visual(self, tab: NoteTab, active: bool) -> None:
        self._tab = tab
        self._active = active
        palette = get_palette(tab.color)
        icon_name = "checklist" if tab.tab_type == "todo" else "note"
        if active:
            bg = palette.header_bg
            icon_color = palette.accent if not palette.is_dark else "#FFFFFF"
            left_accent = palette.accent
            self.setFixedSize(34, 40)
            self.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {bg};
                    border-top: 1px solid {palette.border};
                    border-bottom: 1px solid {palette.border};
                    border-left: 3px solid {left_accent};
                    border-right: none;
                    border-top-left-radius: 8px;
                    border-bottom-left-radius: 8px;
                    padding: 4px;
                }}
                """
            )
        else:
            bg = palette.tab_bg
            icon_color = "#475569" if tab.color == "pure" else "#FFFFFF"
            border_css = "1px solid #CBD5E1" if tab.color == "pure" else "none"
            self.setFixedSize(28, 34)
            self.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {bg};
                    border: {border_css};
                    border-top-left-radius: 7px;
                    border-bottom-left-radius: 7px;
                    padding: 3px;
                }}
                QToolButton:hover {{
                    background-color: {palette.accent};
                    border-color: {palette.accent};
                }}
                """
            )

        self.setIcon(svg_icon(icon_name, icon_color, 15))
        self.setIconSize(QSize(15, 15))

        if tab.tab_type == "todo":
            pending = sum(1 for it in tab.active_items() if not it.completed)
            tip = f"{tab.title}（待办 · {pending} 项未完成）\n上下拖动排序 · 滚轮切换标签"
        else:
            tip = f"{tab.title}（普通便签）\n上下拖动排序 · 滚轮切换标签"
        self.setToolTip(tip)

    def set_drag_dimmed(self, dimmed: bool) -> None:
        if dimmed:
            self.setStyleSheet(
                """
                QToolButton {
                    background-color: rgba(148, 163, 184, 0.35);
                    border: 1px dashed #64748B;
                    border-top-left-radius: 7px;
                    border-bottom-left-radius: 7px;
                }
                """
            )
        else:
            self.update_visual(self._tab, self._active)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_global = event.globalPos()
            self._press_local = event.pos()
            self._drag_triggered = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._press_global is not None
            and self._press_local is not None
            and (event.buttons() & Qt.LeftButton)
            and not self._drag_triggered
        ):
            threshold = max(5, QApplication.startDragDistance() // 2)
            if (event.globalPos() - self._press_global).manhattanLength() >= threshold:
                self._drag_triggered = True
                hotspot = self._press_local
                self._press_global = None
                self._press_local = None
                self.drag_requested.emit(self, event.globalPos(), hotspot)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            was_drag = self._drag_triggered
            self._press_global = None
            self._press_local = None
            self._drag_triggered = False
            if not was_drag and self.rect().contains(event.pos()):
                self.tab_clicked.emit(self.tab_id)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _on_context(self, pos: QPoint) -> None:
        self.context_requested.emit(self.tab_id, self.mapToGlobal(pos))


class _SortableTabContainer(QWidget):
    """In-widget pointer drag-reorder container for left colored tabs."""

    tabs_reordered = pyqtSignal(list)

    def __init__(self, scroll_area: QScrollArea, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scroll = scroll_area
        self._indicator_y: Optional[int] = None
        self._indicator_color = QColor("#4F7DF3")
        self._dragging_btn: Optional[TabButton] = None
        self._hotspot = QPoint()
        self._ghost: Optional[QLabel] = None
        self.setStyleSheet("background: transparent;")

    def _tab_buttons(self) -> List[TabButton]:
        buttons: List[TabButton] = []
        layout = self.layout()
        if layout is None:
            return buttons
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if isinstance(w, TabButton):
                buttons.append(w)
        return buttons

    def _compute_drop_slot(self, y: int) -> Tuple[int, Optional[int]]:
        buttons = self._tab_buttons()
        if not buttons:
            return (0, None)
        for idx, btn in enumerate(buttons):
            mid = btn.y() + btn.height() // 2
            if y < mid:
                return (idx, max(2, btn.y() - 2))
        last = buttons[-1]
        return (len(buttons), last.y() + last.height() + 2)

    def begin_pointer_drag(self, btn: TabButton, global_pos: QPoint, hotspot: QPoint) -> None:
        if self._dragging_btn is not None:
            self.cancel_drag()
        buttons = self._tab_buttons()
        if len(buttons) <= 1:
            return

        self._dragging_btn = btn
        self._hotspot = hotspot
        pal = get_palette(btn._tab.color)
        self._indicator_color = QColor(pal.accent)

        raw = btn.grab()
        ghost_pix = QPixmap(raw.size())
        ghost_pix.fill(Qt.transparent)
        painter = QPainter(ghost_pix)
        painter.setOpacity(0.9)
        painter.drawPixmap(0, 0, raw)
        painter.end()

        btn.set_drag_dimmed(True)

        ghost = QLabel(self._scroll.viewport())
        ghost.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        ghost.setPixmap(ghost_pix)
        ghost.resize(ghost_pix.size())
        ghost.show()
        ghost.raise_()
        self._ghost = ghost

        self.setCursor(Qt.ClosedHandCursor)
        self.grabMouse()
        self.setFocus()
        self._update_drag(global_pos)

    def _update_drag(self, global_pos: QPoint) -> None:
        if self._dragging_btn is None:
            return
        local_pos = self.mapFromGlobal(global_pos)
        vp_pos = self._scroll.viewport().mapFromGlobal(global_pos)
        if self._ghost is not None:
            gx = max(0, self._scroll.viewport().width() - self._ghost.width())
            gy = vp_pos.y() - self._hotspot.y()
            self._ghost.move(gx, gy)
        _, ind_y = self._compute_drop_slot(local_pos.y())
        if ind_y != self._indicator_y:
            self._indicator_y = ind_y
            self.update()

    def _finish_drag(self, global_pos: QPoint) -> None:
        btn = self._dragging_btn
        if btn is None:
            return
        local_pos = self.mapFromGlobal(global_pos)
        dragged_id = btn.tab_id
        ids = [b.tab_id for b in self._tab_buttons()]
        target_idx, _ = self._compute_drop_slot(local_pos.y())
        self.cancel_drag()

        if dragged_id not in ids:
            return
        old_idx = ids.index(dragged_id)
        ids.pop(old_idx)
        if target_idx > old_idx:
            target_idx -= 1
        target_idx = max(0, min(target_idx, len(ids)))
        ids.insert(target_idx, dragged_id)

        if target_idx != old_idx:
            QTimer.singleShot(0, lambda order=ids: self.tabs_reordered.emit(order))

    def cancel_drag(self) -> None:
        if self._dragging_btn is not None:
            try:
                self._dragging_btn.set_drag_dimmed(False)
            except RuntimeError:
                pass
            self._dragging_btn = None
        if self._ghost is not None:
            self._ghost.hide()
            self._ghost.deleteLater()
            self._ghost = None
        if self.mouseGrabber() is self:
            self.releaseMouse()
        self.unsetCursor()
        self._indicator_y = None
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging_btn is not None:
            self._update_drag(event.globalPos())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging_btn is not None:
            self._finish_drag(event.globalPos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if self._dragging_btn is not None and event.key() == Qt.Key_Escape:
            self.cancel_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._indicator_y is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._indicator_color)
        y = self._indicator_y
        painter.drawRoundedRect(3, y - 1, max(12, self.width() - 4), 3, 1.5, 1.5)
        painter.end()


class TabRail(QWidget):
    """Vertical strip of colored sticky tabs on the left edge of the note card."""

    tab_selected = pyqtSignal(str)
    add_tab_requested = pyqtSignal(str)  # "todo" or "note"
    rename_tab_requested = pyqtSignal(str)
    change_color_requested = pyqtSignal(str, str)  # tab_id, color_key
    move_tab_requested = pyqtSignal(str, int)  # tab_id, delta (-1 or +1)
    tabs_reordered = pyqtSignal(list)  # ordered list of tab IDs
    delete_tab_requested = pyqtSignal(str)

    WHEEL_COOLDOWN_SEC = 0.08

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(36)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._last_wheel_ts: float = 0.0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 8)
        outer.setSpacing(6)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet("background: transparent;")
        self._scroll.viewport().installEventFilter(self)

        self._container = _SortableTabContainer(self._scroll)
        self._container.tabs_reordered.connect(self.tabs_reordered.emit)
        self._tabs_layout = QVBoxLayout(self._container)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(5)
        self._tabs_layout.setAlignment(Qt.AlignTop | Qt.AlignRight)

        self._scroll.setWidget(self._container)
        outer.addWidget(self._scroll, 1)

        self._add_btn = QToolButton(self)
        self._add_btn.setFixedSize(28, 28)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.setToolTip("新建便签页（待办清单 / 普通便签）")
        self._add_btn.setIcon(svg_icon("plus", "#475569", 15))
        self._add_btn.setIconSize(QSize(15, 15))
        self._add_btn.setStyleSheet(
            """
            QToolButton {
                background-color: rgba(255, 255, 255, 0.88);
                border: 1px solid #CBD5E1;
                border-top-left-radius: 7px;
                border-bottom-left-radius: 7px;
            }
            QToolButton:hover {
                background-color: #FFFFFF;
                border-color: #64748B;
            }
            """
        )
        self._add_btn.clicked.connect(self._open_add_menu)
        outer.addWidget(self._add_btn, 0, Qt.AlignRight)

        self._tabs: List[NoteTab] = []
        self._active_tab_id: Optional[str] = None

    def set_tabs(self, tabs: List[NoteTab], active_tab_id: Optional[str]) -> None:
        self._container.cancel_drag()
        self._tabs = list(tabs)
        self._active_tab_id = active_tab_id
        while self._tabs_layout.count():
            item = self._tabs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for tab in self._tabs:
            btn = TabButton(tab, tab.id == active_tab_id, self._container)
            btn.tab_clicked.connect(self.tab_selected.emit)
            btn.context_requested.connect(self._open_tab_context_menu)
            btn.drag_requested.connect(self._container.begin_pointer_drag)
            self._tabs_layout.addWidget(btn, 0, Qt.AlignRight)

    def _switch_by_wheel(self, delta_y: int) -> bool:
        if len(self._tabs) <= 1 or delta_y == 0:
            return False
        now_ts = time.monotonic()
        if (now_ts - self._last_wheel_ts) < self.WHEEL_COOLDOWN_SEC:
            return True
        idx = next((i for i, t in enumerate(self._tabs) if t.id == self._active_tab_id), 0)
        step = -1 if delta_y > 0 else 1
        target = max(0, min(len(self._tabs) - 1, idx + step))
        if target != idx:
            self._last_wheel_ts = now_ts
            self.tab_selected.emit(self._tabs[target].id)
        return True

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            event.ignore()
            return
        if self._switch_by_wheel(event.angleDelta().y()):
            event.accept()
            return
        super().wheelEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._scroll.viewport() and event.type() == QEvent.Wheel:
            if event.modifiers() & Qt.ControlModifier:
                return False
            if self._switch_by_wheel(event.angleDelta().y()):
                return True
        return super().eventFilter(obj, event)

    def _open_add_menu(self) -> None:
        menu = QMenu(self)
        act_todo = menu.addAction(svg_icon("checklist", "#2484D6", 15), "新建待办清单")
        act_note = menu.addAction(svg_icon("note", "#6B4CE0", 15), "新建普通便签")
        chosen = menu.exec_(self._add_btn.mapToGlobal(QPoint(self._add_btn.width(), 0)))
        if chosen == act_todo:
            self.add_tab_requested.emit("todo")
        elif chosen == act_note:
            self.add_tab_requested.emit("note")

    def _open_tab_context_menu(self, tab_id: str, global_pos: QPoint) -> None:
        idx = next((i for i, t in enumerate(self._tabs) if t.id == tab_id), -1)
        if idx < 0:
            return
        tab = self._tabs[idx]
        menu = QMenu(self)

        act_rename = menu.addAction("重命名")
        color_menu = menu.addMenu("切换配色")
        color_actions = {}
        for key in PALETTE_ORDER:
            pal = PALETTES[key]
            mark = "● " if key == tab.color else "○ "
            color_actions[color_menu.addAction(f"{mark}{pal.label}")] = key

        menu.addSeparator()
        act_up = menu.addAction("上移")
        act_up.setEnabled(idx > 0)
        act_down = menu.addAction("下移")
        act_down.setEnabled(idx < len(self._tabs) - 1)

        menu.addSeparator()
        act_delete = menu.addAction("删除此标签页")
        act_delete.setEnabled(len(self._tabs) > 1)

        chosen = menu.exec_(global_pos)
        if chosen is None:
            return
        if chosen == act_rename:
            self.rename_tab_requested.emit(tab_id)
        elif chosen in color_actions:
            self.change_color_requested.emit(tab_id, color_actions[chosen])
        elif chosen == act_up:
            self.move_tab_requested.emit(tab_id, -1)
        elif chosen == act_down:
            self.move_tab_requested.emit(tab_id, 1)
        elif chosen == act_delete:
            self.delete_tab_requested.emit(tab_id)
