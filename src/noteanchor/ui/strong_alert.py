"""Center-screen floating strong reminder popup with Complete and Snooze actions."""

from __future__ import annotations

from typing import Dict, Optional

from PyQt5.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
    QVBoxLayout,
)

from noteanchor import APP_DISPLAY_NAME
from noteanchor.icons import svg_icon
from noteanchor.window_manager import (
    detect_session,
    is_native_wayland_qt,
    try_start_system_move,
)


class StrongAlertDialog(QWidget):
    complete_requested = pyqtSignal(str, str)  # tab_id, item_id
    snooze_requested = pyqtSignal(str, str, int)  # tab_id, item_id, minutes
    closed_alert = pyqtSignal(str)  # item_id

    def __init__(
        self,
        tab_id: str,
        tab_title: str,
        item_id: str,
        task_text: str,
        summary: str,
        offset_index: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.tab_id = tab_id
        self.item_id = item_id
        self._drag_pos: Optional[QPoint] = None

        self.setWindowFlags(
            Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedWidth(360)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        card = QFrame(self)
        card.setObjectName("strongAlertCard")
        card.setStyleSheet(
            """
            QFrame#strongAlertCard {
                background-color: #FFFFFF;
                border: 2px solid #4F7DF3;
                border-radius: 12px;
            }
            QFrame#alertHeader {
                background-color: #4F7DF3;
                border-top-left-radius: 9px;
                border-top-right-radius: 9px;
            }
            QLabel#alertTitle {
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#alertTab {
                color: rgba(255, 255, 255, 0.90);
                font-size: 11px;
            }
            QLabel#alertBody {
                color: #1E293B;
                font-size: 15px;
                font-weight: 600;
            }
            QLabel#alertMeta {
                color: #64748B;
                font-size: 12px;
            }
            """
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 14)
        card_layout.setSpacing(12)

        header = QFrame(card)
        header.setObjectName("alertHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(14, 10, 14, 10)
        h_layout.setSpacing(8)

        bell_lbl = QLabel(header)
        bell_lbl.setPixmap(svg_icon("bell_filled", "#FFFFFF", 16).pixmap(QSize(16, 16)))
        h_layout.addWidget(bell_lbl)

        title_lbl = QLabel(f"{APP_DISPLAY_NAME} · 强提醒", header)
        title_lbl.setObjectName("alertTitle")
        h_layout.addWidget(title_lbl, 1)

        tab_lbl = QLabel(tab_title, header)
        tab_lbl.setObjectName("alertTab")
        h_layout.addWidget(tab_lbl)
        card_layout.addWidget(header)

        body_box = QVBoxLayout()
        body_box.setContentsMargins(16, 4, 16, 4)
        body_box.setSpacing(6)

        task_lbl = QLabel(task_text, card)
        task_lbl.setObjectName("alertBody")
        task_lbl.setWordWrap(True)
        body_box.addWidget(task_lbl)

        meta_lbl = QLabel(f"提醒规则：{summary}", card)
        meta_lbl.setObjectName("alertMeta")
        body_box.addWidget(meta_lbl)
        card_layout.addLayout(body_box)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(16, 4, 16, 0)
        btn_row.setSpacing(8)

        complete_btn = QPushButton("标记完成", card)
        complete_btn.setCursor(Qt.PointingHandCursor)
        complete_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #188A52;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 7px 14px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #137042; }
            """
        )
        complete_btn.clicked.connect(self._on_complete)
        btn_row.addWidget(complete_btn)

        snooze_btn = QPushButton("稍后 10 分钟", card)
        snooze_btn.setCursor(Qt.PointingHandCursor)
        snooze_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #EFF6FF;
                color: #2484D6;
                border: 1px solid #BFDBFE;
                border-radius: 8px;
                padding: 7px 12px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #DBEAFE; }
            """
        )
        snooze_btn.clicked.connect(self._on_snooze)
        btn_row.addWidget(snooze_btn)

        dismiss_btn = QPushButton("知道了", card)
        dismiss_btn.setCursor(Qt.PointingHandCursor)
        dismiss_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #F1F5F9;
                color: #475569;
                border: none;
                border-radius: 8px;
                padding: 7px 12px;
            }
            QPushButton:hover { background-color: #E2E8F0; }
            """
        )
        dismiss_btn.clicked.connect(self.close)
        btn_row.addWidget(dismiss_btn)

        card_layout.addLayout(btn_row)
        outer.addWidget(card)

        self.adjustSize()
        self._center_on_screen(offset_index)

    def _center_on_screen(self, offset_index: int) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        shift = (offset_index % 5) * 26
        x = geo.center().x() - self.width() // 2 + shift
        y = geo.center().y() - self.height() // 2 + shift
        self.move(x, y)

    def _on_complete(self) -> None:
        self.complete_requested.emit(self.tab_id, self.item_id)
        self.close()

    def _on_snooze(self) -> None:
        self.snooze_requested.emit(self.tab_id, self.item_id, 10)
        self.close()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if (is_native_wayland_qt() or detect_session().is_wayland) and try_start_system_move(self):
                event.accept()
                return
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None

    def closeEvent(self, event) -> None:
        self.closed_alert.emit(self.item_id)
        super().closeEvent(event)


class StrongAlertManager:
    """Manages active center-screen strong alerts without stacking collisions."""

    def __init__(self, on_complete, on_snooze) -> None:
        self._on_complete = on_complete
        self._on_snooze = on_snooze
        self._active: Dict[str, StrongAlertDialog] = {}

    def show_alert(
        self, tab_id: str, tab_title: str, item_id: str, task_text: str, summary: str
    ) -> None:
        existing = self._active.get(item_id)
        if existing is not None:
            existing.raise_()
            existing.activateWindow()
            return
        dlg = StrongAlertDialog(
            tab_id=tab_id,
            tab_title=tab_title,
            item_id=item_id,
            task_text=task_text,
            summary=summary,
            offset_index=len(self._active),
        )
        dlg.complete_requested.connect(self._on_complete)
        dlg.snooze_requested.connect(self._on_snooze)
        dlg.closed_alert.connect(self._on_closed)
        self._active[item_id] = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_closed(self, item_id: str) -> None:
        self._active.pop(item_id, None)

    def close_all(self) -> None:
        for dlg in list(self._active.values()):
            dlg.close()
        self._active.clear()
