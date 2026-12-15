"""Lazy-loaded compact calendar popup for scheduling tasks to any future date."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

from PyQt5.QtCore import QDate, QLocale, QPoint, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QTextCharFormat
from PyQt5.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.models import WEEKDAY_LABELS, format_scheduled_badge, local_now
from noteanchor.ui.theme import ThemePalette


class ScheduleCalendarPopup(QFrame):
    """Lightweight on-demand calendar popup with quick chips and date task preview."""

    date_selected = pyqtSignal(object)  # None (today) or "YYYY-MM-DD"

    def __init__(
        self,
        current_date: Optional[str],
        planned_by_date: Dict[str, List[str]],
        palette: ThemePalette,
        *,
        title: str = "选择任务排期",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setObjectName("calendarPopupOuter")

        self._palette = palette
        self._planned_by_date = planned_by_date
        now_d = local_now().date()
        self._today = now_d
        self._today_str = now_d.strftime("%Y-%m-%d")
        self._selected_ymd: Optional[str] = (
            current_date if (current_date and current_date > self._today_str) else None
        )

        self._build_ui(title)
        self._apply_styles()
        self._mark_planned_dates()
        self._sync_preview()

    def _next_monday(self) -> date:
        days_ahead = 7 - self._today.weekday()
        return self._today + timedelta(days=days_ahead)

    def _build_ui(self, title: str) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("calendarPopup")
        outer.addWidget(card)

        root = QVBoxLayout(card)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        header = QLabel(title, card)
        header.setObjectName("calPopupTitle")
        root.addWidget(header)

        # Quick-pick chips: Today / Tomorrow / Day after / Next Monday
        chips_row = QHBoxLayout()
        chips_row.setContentsMargins(0, 0, 0, 0)
        chips_row.setSpacing(5)

        tomorrow_ymd = (self._today + timedelta(days=1)).strftime("%Y-%m-%d")
        day_after_ymd = (self._today + timedelta(days=2)).strftime("%Y-%m-%d")
        next_mon_ymd = self._next_monday().strftime("%Y-%m-%d")

        quick_options = [
            ("今天", None),
            ("明天", tomorrow_ymd),
            ("后天", day_after_ymd),
            ("下周一", next_mon_ymd),
        ]
        for label, ymd in quick_options:
            btn = QPushButton(label, card)
            btn.setProperty("class", "calQuickChip")
            btn.setProperty("active", ymd == self._selected_ymd)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"立即选择 {ymd or self._today_str}")
            btn.clicked.connect(lambda _c=False, target=ymd: self._emit_and_close(target))
            chips_row.addWidget(btn)
        root.addLayout(chips_row)

        # Compact native QCalendarWidget (zero external dependencies)
        self._calendar = QCalendarWidget(card)
        self._calendar.setObjectName("scheduleCalendar")
        self._calendar.setLocale(QLocale(QLocale.Chinese, QLocale.China))
        self._calendar.setMinimumDate(QDate(self._today.year, self._today.month, self._today.day))
        self._calendar.setFirstDayOfWeek(Qt.Monday)
        self._calendar.setGridVisible(False)
        self._calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self._calendar.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        self._calendar.setNavigationBarVisible(True)
        self._calendar.setFixedSize(268, 214)

        init_ymd = self._selected_ymd or tomorrow_ymd
        try:
            iy, im, iday = (int(p) for p in init_ymd.split("-"))
            self._calendar.setSelectedDate(QDate(iy, im, iday))
        except ValueError:
            self._calendar.setSelectedDate(QDate.currentDate().addDays(1))

        self._calendar.clicked.connect(self._on_calendar_clicked)
        self._calendar.activated.connect(self._on_calendar_activated)
        root.addWidget(self._calendar)

        # Preview strip showing existing scheduled tasks on the highlighted date
        preview_box = QFrame(card)
        preview_box.setObjectName("calPreviewBox")
        pv_layout = QVBoxLayout(preview_box)
        pv_layout.setContentsMargins(8, 6, 8, 6)
        pv_layout.setSpacing(3)

        self._preview_title = QLabel("", preview_box)
        self._preview_title.setObjectName("calPreviewTitle")
        pv_layout.addWidget(self._preview_title)

        self._preview_items = QLabel("", preview_box)
        self._preview_items.setObjectName("calPreviewItems")
        self._preview_items.setWordWrap(True)
        pv_layout.addWidget(self._preview_items)

        root.addWidget(preview_box)

        # Confirm footer
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(6)

        hint = QLabel("双击日期可直接确定", card)
        hint.setObjectName("calPopupHint")
        footer.addWidget(hint, 1)

        self._confirm_btn = QPushButton("确定", card)
        self._confirm_btn.setObjectName("calConfirmBtn")
        self._confirm_btn.setCursor(Qt.PointingHandCursor)
        self._confirm_btn.clicked.connect(self._on_confirm_clicked)
        footer.addWidget(self._confirm_btn, 0)

        root.addLayout(footer)

    def _apply_styles(self) -> None:
        p = self._palette
        surface = "#232935" if p.is_dark else "#FFFFFF"
        sub_bg = "#2B3342" if p.is_dark else p.input_bg
        nav_bg = p.header_bg
        self.setStyleSheet(
            f"""
            QFrame#calendarPopup {{
                background-color: {surface};
                border: 1px solid {p.border};
                border-radius: 12px;
            }}
            QLabel#calPopupTitle {{
                color: {p.text};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }}
            QPushButton.calQuickChip {{
                background-color: {sub_bg};
                color: {p.text};
                border: 1px solid {p.border};
                border-radius: 7px;
                padding: 4px 8px;
                font-size: 11px;
            }}
            QPushButton.calQuickChip:hover {{
                border-color: {p.accent};
                color: {p.accent};
            }}
            QPushButton.calQuickChip[active="true"] {{
                background-color: {p.accent};
                border-color: {p.accent};
                color: #FFFFFF;
                font-weight: 600;
            }}
            QCalendarWidget#scheduleCalendar QWidget {{
                background-color: {surface};
                color: {p.text};
            }}
            QCalendarWidget#scheduleCalendar QWidget#qt_calendar_navigationbar {{
                background-color: {nav_bg};
                border-radius: 6px;
                padding: 2px;
            }}
            QCalendarWidget#scheduleCalendar QToolButton {{
                background: transparent;
                color: {p.text};
                border: none;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 600;
                padding: 2px 6px;
            }}
            QCalendarWidget#scheduleCalendar QToolButton:hover {{
                background-color: {p.hover_bg};
            }}
            QCalendarWidget#scheduleCalendar QMenu {{
                background-color: {surface};
                color: {p.text};
            }}
            QCalendarWidget#scheduleCalendar QSpinBox {{
                background-color: {sub_bg};
                color: {p.text};
                border: 1px solid {p.border};
                border-radius: 4px;
                padding: 1px 4px;
            }}
            QCalendarWidget#scheduleCalendar QAbstractItemView:enabled {{
                background-color: {surface};
                color: {p.text};
                selection-background-color: {p.accent};
                selection-color: #FFFFFF;
                outline: 0;
                font-size: 12px;
            }}
            QCalendarWidget#scheduleCalendar QAbstractItemView:disabled {{
                color: {p.muted};
            }}
            QFrame#calPreviewBox {{
                background-color: {sub_bg};
                border: 1px solid {p.border};
                border-radius: 8px;
            }}
            QLabel#calPreviewTitle {{
                color: {p.badge_text};
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#calPreviewItems {{
                color: {p.muted};
                font-size: 11px;
                background: transparent;
            }}
            QLabel#calPopupHint {{
                color: {p.muted};
                font-size: 11px;
                background: transparent;
            }}
            QPushButton#calConfirmBtn {{
                background-color: {p.accent};
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#calConfirmBtn:hover {{
                background-color: {p.tab_bg};
            }}
            """
        )

    def _mark_planned_dates(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Bold)
        fmt.setForeground(QColor(self._palette.accent))
        fmt.setFontUnderline(True)
        bg_color = QColor(self._palette.accent)
        bg_color.setAlpha(36 if self._palette.is_dark else 28)
        fmt.setBackground(bg_color)

        for ymd, tasks in self._planned_by_date.items():
            if not tasks:
                continue
            try:
                y, m, d = (int(part) for part in ymd.split("-"))
                self._calendar.setDateTextFormat(QDate(y, m, d), fmt)
            except ValueError:
                continue

    def _highlighted_ymd(self) -> str:
        qd = self._calendar.selectedDate()
        return f"{qd.year():04d}-{qd.month():02d}-{qd.day():02d}"

    def _sync_preview(self) -> None:
        ymd = self._highlighted_ymd()
        if ymd <= self._today_str:
            self._preview_title.setText(f"今天（{self._today.strftime('%m-%d')} 周{WEEKDAY_LABELS[self._today.weekday()]}）")
            self._preview_items.setText("将作为今日待办直接显示在主清单中")
            self._confirm_btn.setText("选为今日")
            return

        badge = format_scheduled_badge(ymd, self._today_str)
        tasks = self._planned_by_date.get(ymd, [])
        if tasks:
            self._preview_title.setText(f"{badge} · 已有 {len(tasks)} 项计划")
            preview_lines = [
                f"• {t[:18] + '…' if len(t) > 19 else t}" for t in tasks[:2]
            ]
            if len(tasks) > 2:
                preview_lines.append(f"  …等共 {len(tasks)} 项")
            self._preview_items.setText("\n".join(preview_lines))
        else:
            self._preview_title.setText(f"{badge} · 暂无安排")
            self._preview_items.setText("到期零点自动转入今日待办")
        self._confirm_btn.setText(f"安排到 {ymd[5:]}")

    def _on_calendar_clicked(self, _qdate: QDate) -> None:
        self._sync_preview()

    def _on_calendar_activated(self, qdate: QDate) -> None:
        ymd = f"{qdate.year():04d}-{qdate.month():02d}-{qdate.day():02d}"
        self._emit_and_close(None if ymd <= self._today_str else ymd)

    def _on_confirm_clicked(self) -> None:
        ymd = self._highlighted_ymd()
        self._emit_and_close(None if ymd <= self._today_str else ymd)

    def _emit_and_close(self, target_ymd: Optional[str]) -> None:
        self.date_selected.emit(target_ymd)
        self.close()

    def popup_below(self, anchor: QWidget) -> None:
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = min(pos.x(), avail.right() - self.width() - 6)
            x = max(avail.left() + 6, x)
            y = pos.y()
            if y + self.height() > avail.bottom() - 6:
                y = anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 4
            y = max(avail.top() + 6, y)
            pos = QPoint(x, y)
        self.move(pos)
        self.show()
