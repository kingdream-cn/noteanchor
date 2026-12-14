"""Compact dialog for configuring one-time or recurring reminders on a todo item."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

from PyQt5.QtCore import QDate, QTime, Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from noteanchor.models import ReminderConfig, WEEKDAY_LABELS, local_now

_REPEAT_OPTIONS = (
    ("once", "仅一次"),
    ("daily", "每天循环（次日自动重置）"),
    ("workdays", "工作日（周一至五，次日自动重置）"),
    ("weekly", "每周指定星期（次日自动重置）"),
)


class ReminderDialog(QDialog):
    def __init__(
        self,
        task_text: str,
        config: ReminderConfig,
        parent: Optional[QWidget] = None,
        *,
        default_date_ymd: Optional[str] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置任务提醒")
        self.setModal(True)
        self.setMinimumWidth(360)
        self._result_config: Optional[ReminderConfig] = None

        now = local_now()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        preview = QLabel(task_text.strip() or "未命名任务", self)
        preview.setWordWrap(True)
        preview.setStyleSheet("font-weight: 600; font-size: 13px; color: #1E293B;")
        layout.addWidget(preview)

        self._enable_chk = QCheckBox("启用定时提醒", self)
        self._enable_chk.setChecked(True)
        self._enable_chk.toggled.connect(self._update_enabled_state)
        layout.addWidget(self._enable_chk)

        self._fields_frame = QFrame(self)
        fields = QVBoxLayout(self._fields_frame)
        fields.setContentsMargins(0, 2, 0, 2)
        fields.setSpacing(8)

        # Repeat selector
        repeat_row = QHBoxLayout()
        repeat_row.addWidget(QLabel("重复规则：", self._fields_frame))
        self._repeat_combo = QComboBox(self._fields_frame)
        for key, label in _REPEAT_OPTIONS:
            self._repeat_combo.addItem(label, key)
        idx = next(
            (i for i, (k, _) in enumerate(_REPEAT_OPTIONS) if k == config.repeat),
            0,
        )
        self._repeat_combo.setCurrentIndex(idx)
        self._repeat_combo.currentIndexChanged.connect(self._update_repeat_widgets)
        repeat_row.addWidget(self._repeat_combo, 1)
        fields.addLayout(repeat_row)

        # One-time date picker
        self._date_row_widget = QWidget(self._fields_frame)
        date_row = QHBoxLayout(self._date_row_widget)
        date_row.setContentsMargins(0, 0, 0, 0)
        date_row.addWidget(QLabel("提醒日期：", self._date_row_widget))
        self._date_edit = QDateEdit(self._date_row_widget)
        self._date_edit.setCalendarPopup(True)
        self._date_edit.setDisplayFormat("yyyy-MM-dd")
        initial_date = config.date_ymd or default_date_ymd
        if initial_date:
            try:
                y, m, d = (int(x) for x in initial_date.split("-"))
                self._date_edit.setDate(QDate(y, m, d))
            except ValueError:
                self._date_edit.setDate(QDate(now.year, now.month, now.day))
        else:
            self._date_edit.setDate(QDate(now.year, now.month, now.day))
        date_row.addWidget(self._date_edit, 1)
        fields.addWidget(self._date_row_widget)

        # Weekly day toggles
        self._weekday_widget = QWidget(self._fields_frame)
        wd_layout = QHBoxLayout(self._weekday_widget)
        wd_layout.setContentsMargins(0, 0, 0, 0)
        wd_layout.setSpacing(4)
        wd_layout.addWidget(QLabel("星期：", self._weekday_widget))
        self._wd_buttons: List[QPushButton] = []
        selected_days = set(config.weekdays) if config.weekdays else {now.weekday()}
        for day_idx, label in enumerate(WEEKDAY_LABELS):
            btn = QPushButton(label, self._weekday_widget)
            btn.setCheckable(True)
            btn.setChecked(day_idx in selected_days)
            btn.setFixedSize(30, 28)
            btn.setStyleSheet(
                """
                QPushButton {
                    border: 1px solid #CBD5E1;
                    border-radius: 6px;
                    background: #FFFFFF;
                    color: #334155;
                }
                QPushButton:checked {
                    background: #2484D6;
                    border-color: #2484D6;
                    color: #FFFFFF;
                    font-weight: 600;
                }
                """
            )
            wd_layout.addWidget(btn)
            self._wd_buttons.append(btn)
        wd_layout.addStretch(1)
        fields.addWidget(self._weekday_widget)

        # Time picker
        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("提醒时间：", self._fields_frame))
        self._time_edit = QTimeEdit(self._fields_frame)
        self._time_edit.setDisplayFormat("HH:mm")
        if config.enabled and config.time_hm:
            h, mi = (int(x) for x in config.time_hm.split(":"))
            self._time_edit.setTime(QTime(h, mi))
        else:
            default_dt = now + timedelta(minutes=15)
            self._time_edit.setTime(QTime(default_dt.hour, default_dt.minute))
        time_row.addWidget(self._time_edit, 1)
        fields.addLayout(time_row)

        # Quick time chips
        preset_row = QHBoxLayout()
        preset_row.setSpacing(5)
        for label, action in (
            ("09:00", ("hm", 9, 0)),
            ("14:00", ("hm", 14, 0)),
            ("18:00", ("hm", 18, 0)),
            ("+30分", ("rel", 30, 0)),
            ("+1小时", ("rel", 60, 0)),
        ):
            chip = QPushButton(label, self._fields_frame)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(
                """
                QPushButton {
                    border: 1px solid #CBD5E1;
                    border-radius: 10px;
                    padding: 2px 8px;
                    font-size: 11px;
                    background: #F8FAFC;
                    color: #475569;
                }
                QPushButton:hover {
                    border-color: #2484D6;
                    color: #2484D6;
                }
                """
            )
            chip.clicked.connect(lambda _c=False, a=action: self._apply_preset(a))
            preset_row.addWidget(chip)
        preset_row.addStretch(1)
        fields.addLayout(preset_row)

        # Options
        self._strong_chk = QCheckBox("开启强提醒（到点弹出桌面居中提醒窗）", self._fields_frame)
        self._strong_chk.setChecked(config.strong)
        fields.addWidget(self._strong_chk)

        self._sound_chk = QCheckBox("提醒时播放轻提示音", self._fields_frame)
        self._sound_chk.setChecked(config.sound)
        fields.addWidget(self._sound_chk)

        layout.addWidget(self._fields_frame)

        # Bottom buttons
        btn_row = QHBoxLayout()
        if config.enabled or config.snooze_until:
            clear_btn = QPushButton("清除提醒", self)
            clear_btn.setStyleSheet("color: #D9485F;")
            clear_btn.clicked.connect(self._on_clear)
            btn_row.addWidget(clear_btn)
        btn_row.addStretch(1)

        cancel_btn = QPushButton("取消", self)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("保存提醒", self)
        save_btn.setDefault(True)
        save_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #2484D6;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 5px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1B72BD;
            }
            """
        )
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self._update_repeat_widgets()
        self._update_enabled_state(True)

    def _apply_preset(self, action: tuple) -> None:
        kind, v1, v2 = action
        if kind == "hm":
            self._time_edit.setTime(QTime(v1, v2))
        else:
            target = local_now() + timedelta(minutes=v1)
            self._date_edit.setDate(QDate(target.year, target.month, target.day))
            self._time_edit.setTime(QTime(target.hour, target.minute))

    def _update_enabled_state(self, enabled: bool) -> None:
        self._fields_frame.setEnabled(enabled)

    def _update_repeat_widgets(self) -> None:
        mode = self._repeat_combo.currentData()
        self._date_row_widget.setVisible(mode == "once")
        self._weekday_widget.setVisible(mode == "weekly")
        self.adjustSize()

    def _on_clear(self) -> None:
        self._result_config = ReminderConfig(enabled=False)
        self.accept()

    def _on_save(self) -> None:
        if not self._enable_chk.isChecked():
            self._result_config = ReminderConfig(enabled=False)
            self.accept()
            return

        repeat = self._repeat_combo.currentData()
        t = self._time_edit.time()
        time_hm = f"{t.hour():02d}:{t.minute():02d}"
        date_ymd = (
            self._date_edit.date().toString("yyyy-MM-dd") if repeat == "once" else None
        )
        weekdays = [i for i, b in enumerate(self._wd_buttons) if b.isChecked()]
        if repeat == "weekly" and not weekdays:
            weekdays = [local_now().weekday()]

        self._result_config = ReminderConfig(
            enabled=True,
            repeat=repeat,
            time_hm=time_hm,
            date_ymd=date_ymd,
            weekdays=weekdays,
            strong=self._strong_chk.isChecked(),
            sound=self._sound_chk.isChecked(),
            last_triggered_slot=None,
            snooze_until=None,
        )
        self.accept()

    def result_config(self) -> Optional[ReminderConfig]:
        return self._result_config
