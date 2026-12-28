"""Horizontal inner pill tab strip with pointer drag-reorder and wheel switching."""

from __future__ import annotations

import time
from typing import List, Optional, Tuple

from PyQt5.QtCore import QEvent, QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import NoteTab
from noteanchor.ui.theme import PALETTE_ORDER, PALETTES, ThemePalette, get_palette


def _tab_dot_icon(color_hex: str, size: int = 8) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color_hex))
    painter.drawEllipse(0, 0, size, size)
    painter.end()
    return QIcon(pix)


def _short_tab_title(title: str, max_chars: int = 8) -> str:
    clean = (title or "").strip() or "未命名"
    if len(clean) > max_chars:
        return clean[: max_chars - 1] + "…"
    return clean


class TabButton(QToolButton):
    tab_clicked = pyqtSignal(str)
    context_requested = pyqtSignal(str, QPoint)
    drag_requested = pyqtSignal(object, QPoint, QPoint)  # btn, global_pos, local_hotspot

    def __init__(
        self,
        tab: NoteTab,
        active: bool,
        parent: Optional[QWidget] = None,
        *,
        host_palette: Optional[ThemePalette] = None,
    ) -> None:
        super().__init__(parent)
        self.tab_id = tab.id
        self._active = active
        self._tab = tab
        self._host_palette = host_palette
        self._press_global: Optional[QPoint] = None
        self._press_local: Optional[QPoint] = None
        self._drag_triggered = False

        self.setCursor(Qt.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setFixedHeight(26)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context)
        self.update_visual(tab, active, host_palette=host_palette)

    def update_visual(
        self,
        tab: NoteTab,
        active: bool,
        *,
        host_palette: Optional[ThemePalette] = None,
    ) -> None:
        self._tab = tab
        self._active = active
        if host_palette is not None:
            self._host_palette = host_palette
        host = self._host_palette or get_palette(tab.color)
        tab_pal = get_palette(tab.color)

        dot_hex = tab_pal.accent if tab.color != "charcoal" else "#94A3B8"
        self.setIcon(_tab_dot_icon(dot_hex, 7))
        self.setIconSize(QSize(7, 7))
        self.setText(_short_tab_title(tab.title))

        if active:
            if host.is_dark:
                bg = "rgba(59, 130, 246, 0.24)"
                border = "rgba(96, 165, 250, 0.55)"
                fg = "#F8FAFC"
            else:
                bg = host.badge_bg
                border = host.border if host.key == "pure" else host.accent
                fg = host.badge_text
            self.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {bg};
                    color: {fg};
                    border: 1px solid {border};
                    border-radius: 13px;
                    padding: 0px 10px 0px 8px;
                    font-size: 12px;
                    font-weight: 600;
                }}
                """
            )
        else:
            hover_bg = host.hover_bg
            fg = host.muted
            hover_fg = host.text
            self.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: transparent;
                    color: {fg};
                    border: 1px solid transparent;
                    border-radius: 13px;
                    padding: 0px 10px 0px 8px;
                    font-size: 12px;
                    font-weight: 500;
                }}
                QToolButton:hover {{
                    background-color: {hover_bg};
                    color: {hover_fg};
                }}
                """
            )

        if tab.tab_type == "todo":
            pending = sum(1 for it in tab.active_items() if not it.completed)
            tip = f"{tab.title}（待办 · {pending} 项未完成）\n左右拖动排序 · 滚轮切换标签"
        else:
            tip = f"{tab.title}（普通便签）\n左右拖动排序 · 滚轮切换标签"
        self.setToolTip(tip)

    def update_tooltip(self, tab: NoteTab) -> None:
        self._tab = tab
        if tab.tab_type == "todo":
            pending = sum(1 for it in tab.active_items() if not it.completed)
            tip = f"{tab.title}（待办 · {pending} 项未完成）\n左右拖动排序 · 滚轮切换标签"
        else:
            tip = f"{tab.title}（普通便签）\n左右拖动排序 · 滚轮切换标签"
        self.setToolTip(tip)

    def set_drag_dimmed(self, dimmed: bool) -> None:
        if dimmed:
            self.setStyleSheet(
                """
                QToolButton {
                    background-color: rgba(148, 163, 184, 0.25);
                    border: 1px dashed #64748B;
                    border-radius: 13px;
                    padding: 0px 10px 0px 8px;
                    font-size: 12px;
                    color: #64748B;
                }
                """
            )
        else:
            self.update_visual(self._tab, self._active, host_palette=self._host_palette)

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
    """In-widget horizontal pointer drag-reorder container for pill tabs."""

    tabs_reordered = pyqtSignal(list)

    def __init__(self, scroll_area: QScrollArea, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scroll = scroll_area
        self._indicator_x: Optional[int] = None
        self._indicator_color = QColor("#2563EB")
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

    def _compute_drop_slot(self, x: int) -> Tuple[int, Optional[int]]:
        buttons = self._tab_buttons()
        if not buttons:
            return (0, None)
        for idx, btn in enumerate(buttons):
            mid = btn.x() + btn.width() // 2
            if x < mid:
                return (idx, max(2, btn.x() - 3))
        last = buttons[-1]
        return (len(buttons), last.x() + last.width() + 2)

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
            gx = vp_pos.x() - self._hotspot.x()
            gy = max(0, (self._scroll.viewport().height() - self._ghost.height()) // 2)
            self._ghost.move(gx, gy)
        _, ind_x = self._compute_drop_slot(local_pos.x())
        if ind_x != self._indicator_x:
            self._indicator_x = ind_x
            self.update()

    def _finish_drag(self, global_pos: QPoint) -> None:
        btn = self._dragging_btn
        if btn is None:
            return
        local_pos = self.mapFromGlobal(global_pos)
        dragged_id = btn.tab_id
        ids = [b.tab_id for b in self._tab_buttons()]
        target_idx, _ = self._compute_drop_slot(local_pos.x())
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
        self._indicator_x = None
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
        if self._indicator_x is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._indicator_color)
        x = self._indicator_x
        painter.drawRoundedRect(x - 1, 4, 3, max(12, self.height() - 8), 1.5, 1.5)
        painter.end()


class TabRail(QFrame):
    """Horizontal inner pill tab strip integrated inside the unified note card."""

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
        self.setObjectName("tabStripBar")
        self.setFixedHeight(36)
        self._last_wheel_ts: float = 0.0
        self._host_palette: Optional[ThemePalette] = None

        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 4, 8, 4)
        outer.setSpacing(6)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet("background: transparent;")
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._scroll.viewport().installEventFilter(self)

        self._container = _SortableTabContainer(self._scroll)
        self._container.tabs_reordered.connect(self.tabs_reordered.emit)
        self._tabs_layout = QHBoxLayout(self._container)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(5)
        self._tabs_layout.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self._scroll.setWidget(self._container)
        outer.addWidget(self._scroll, 1)

        self._add_btn = QToolButton(self)
        self._add_btn.setFixedSize(24, 24)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.setToolTip("新建便签页（待办清单 / 普通便签）")
        self._add_btn.clicked.connect(self._open_add_menu)
        outer.addWidget(self._add_btn, 0, Qt.AlignVCenter)

        self._tabs: List[NoteTab] = []
        self._active_tab_id: Optional[str] = None
        self._last_layout_sig = None
        self._apply_add_btn_style(get_palette("pure"))

    def _apply_add_btn_style(self, palette: ThemePalette) -> None:
        icon_color = "#CBD5E1" if palette.is_dark else palette.muted
        self._add_btn.setIcon(svg_icon("plus", icon_color, 13))
        self._add_btn.setIconSize(QSize(13, 13))
        self._add_btn.setStyleSheet(
            f"""
            QToolButton {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 12px;
            }}
            QToolButton:hover {{
                background-color: {palette.hover_bg};
                border-color: {palette.border};
            }}
            """
        )

    def set_tabs(
        self,
        tabs: List[NoteTab],
        active_tab_id: Optional[str],
        palette: Optional[ThemePalette] = None,
    ) -> None:
        self._tabs = list(tabs)
        self._active_tab_id = active_tab_id
        host = palette or self._host_palette or get_palette("pure")
        sig = (
            tuple((t.id, t.title, t.color, t.tab_type) for t in self._tabs),
            active_tab_id,
            host.key,
            host.is_dark,
        )
        existing_buttons = self._container._tab_buttons()
        if sig == self._last_layout_sig and len(existing_buttons) == len(self._tabs):
            for btn, tab in zip(existing_buttons, self._tabs):
                btn.update_tooltip(tab)
            return

        self._container.cancel_drag()
        if palette is not None:
            self._host_palette = palette
            self._apply_add_btn_style(palette)
        host = self._host_palette or get_palette("pure")
        self._last_layout_sig = sig

        while self._tabs_layout.count():
            item = self._tabs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for tab in self._tabs:
            btn = TabButton(
                tab,
                tab.id == active_tab_id,
                self._container,
                host_palette=host,
            )
            btn.tab_clicked.connect(self.tab_selected.emit)
            btn.context_requested.connect(self._open_tab_context_menu)
            btn.drag_requested.connect(self._container.begin_pointer_drag)
            self._tabs_layout.addWidget(btn, 0, Qt.AlignVCenter)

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
        chosen = menu.exec_(self._add_btn.mapToGlobal(QPoint(0, self._add_btn.height() + 4)))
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
        act_left = menu.addAction("左移")
        act_left.setEnabled(idx > 0)
        act_right = menu.addAction("右移")
        act_right.setEnabled(idx < len(self._tabs) - 1)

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
        elif chosen == act_left:
            self.move_tab_requested.emit(tab_id, -1)
        elif chosen == act_right:
            self.move_tab_requested.emit(tab_id, 1)
        elif chosen == act_delete:
            self.delete_tab_requested.emit(tab_id)
