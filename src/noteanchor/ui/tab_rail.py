"""Left vertical colored folder-tab rail inspired by classic desktop sticky notes."""

from __future__ import annotations

from typing import List, Optional

from PyQt5.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import svg_icon
from noteanchor.models import NoteTab
from noteanchor.ui.theme import PALETTE_ORDER, PALETTES, get_palette


class TabButton(QToolButton):
    context_requested = pyqtSignal(str, QPoint)

    def __init__(self, tab: NoteTab, active: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.tab_id = tab.id
        self._active = active
        self.setCursor(Qt.PointingHandCursor)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context)
        self.update_visual(tab, active)

    def update_visual(self, tab: NoteTab, active: bool) -> None:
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
            icon_color = "#FFFFFF"
            self.setFixedSize(28, 34)
            self.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {bg};
                    border: none;
                    border-top-left-radius: 7px;
                    border-bottom-left-radius: 7px;
                    padding: 3px;
                }}
                QToolButton:hover {{
                    background-color: {palette.accent};
                }}
                """
            )

        self.setIcon(svg_icon(icon_name, icon_color, 15))
        self.setIconSize(QSize(15, 15))

        if tab.tab_type == "todo":
            pending = sum(1 for it in tab.active_items() if not it.completed)
            tip = f"{tab.title}（待办 · {pending} 项未完成）"
        else:
            tip = f"{tab.title}（普通便签）"
        self.setToolTip(tip)

    def _on_context(self, pos: QPoint) -> None:
        self.context_requested.emit(self.tab_id, self.mapToGlobal(pos))


class TabRail(QWidget):
    """Vertical strip of colored sticky tabs on the left edge of the note card."""

    tab_selected = pyqtSignal(str)
    add_tab_requested = pyqtSignal(str)  # "todo" or "note"
    rename_tab_requested = pyqtSignal(str)
    change_color_requested = pyqtSignal(str, str)  # tab_id, color_key
    move_tab_requested = pyqtSignal(str, int)  # tab_id, delta (-1 or +1)
    delete_tab_requested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(36)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 8)
        outer.setSpacing(6)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet("background: transparent;")

        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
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
        self._tabs = list(tabs)
        self._active_tab_id = active_tab_id
        while self._tabs_layout.count():
            item = self._tabs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for tab in self._tabs:
            btn = TabButton(tab, tab.id == active_tab_id, self._container)
            btn.clicked.connect(lambda _checked=False, tid=tab.id: self.tab_selected.emit(tid))
            btn.context_requested.connect(self._open_tab_context_menu)
            self._tabs_layout.addWidget(btn, 0, Qt.AlignRight)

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
