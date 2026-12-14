"""Lazy-loaded dialog for configuring long-term task progress (percent or steps)."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from noteanchor.models import ProgressConfig, today_local_str


class ProgressDialog(QDialog):
    """Configure percent (0..100%) or steps (current/target) progress on a todo item."""

    def __init__(
        self,
        task_text: str,
        config: ProgressConfig,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置长期任务进度")
        self.setModal(True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setMinimumWidth(368)
        self._result_config: Optional[ProgressConfig] = None
        self._mode = config.mode if config.enabled else "percent"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        preview = QLabel(task_text.strip() or "未命名任务", self)
        preview.setWordWrap(True)
        preview.setStyleSheet("font-weight: 600; font-size: 13px; color: #1E293B;")
        layout.addWidget(preview)

        # Mode switch pills
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self._btn_percent = QPushButton("百分比模式 (0~100%)", self)
        self._btn_percent.setCheckable(True)
        self._btn_percent.setCursor(Qt.PointingHandCursor)
        self._btn_percent.clicked.connect(lambda: self._set_mode("percent"))

        self._btn_steps = QPushButton("目标计数 (如 3/5)", self)
        self._btn_steps.setCheckable(True)
        self._btn_steps.setCursor(Qt.PointingHandCursor)
        self._btn_steps.clicked.connect(lambda: self._set_mode("steps"))

        seg_qss = """
            QPushButton {
                background-color: #E2E8F0;
                color: #475569;
                border: none;
                border-radius: 7px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:checked {
                background-color: #4F7DF3;
                color: #FFFFFF;
                font-weight: 600;
            }
        """
        self._btn_percent.setStyleSheet(seg_qss)
        self._btn_steps.setStyleSheet(seg_qss)
        mode_row.addWidget(self._btn_percent, 1)
        mode_row.addWidget(self._btn_steps, 1)
        layout.addLayout(mode_row)

        # Percent mode controls
        self._percent_panel = QFrame(self)
        p_layout = QVBoxLayout(self._percent_panel)
        p_layout.setContentsMargins(0, 4, 0, 2)
        p_layout.setSpacing(8)

        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("当前进度：", self._percent_panel))
        self._pct_slider = QSlider(Qt.Horizontal, self._percent_panel)
        self._pct_slider.setRange(0, 100)
        initial_pct = config.percent() if config.enabled else 0
        self._pct_slider.setValue(initial_pct)
        slider_row.addWidget(self._pct_slider, 1)

        self._pct_spin = QSpinBox(self._percent_panel)
        self._pct_spin.setRange(0, 100)
        self._pct_spin.setSuffix("%")
        self._pct_spin.setValue(initial_pct)
        self._pct_spin.setFixedWidth(72)
        slider_row.addWidget(self._pct_spin)
        p_layout.addLayout(slider_row)

        self._pct_slider.valueChanged.connect(self._pct_spin.setValue)
        self._pct_spin.valueChanged.connect(self._pct_slider.setValue)
        self._pct_spin.valueChanged.connect(self._update_preview)

        # Quick percentage chips
        chip_row = QHBoxLayout()
        chip_row.setSpacing(5)
        for pct in (0, 25, 50, 75, 100):
            chip = QPushButton(f"{pct}%", self._percent_panel)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(
                """
                QPushButton {
                    border: 1px solid #CBD5E1;
                    border-radius: 10px;
                    padding: 2px 9px;
                    font-size: 11px;
                    background: #F8FAFC;
                    color: #475569;
                }
                QPushButton:hover {
                    border-color: #4F7DF3;
                    color: #4F7DF3;
                }
                """
            )
            chip.clicked.connect(lambda _c=False, v=pct: self._pct_spin.setValue(v))
            chip_row.addWidget(chip)
        chip_row.addStretch(1)
        p_layout.addLayout(chip_row)
        layout.addWidget(self._percent_panel)

        # Steps mode controls
        self._steps_panel = QFrame(self)
        s_layout = QVBoxLayout(self._steps_panel)
        s_layout.setContentsMargins(0, 4, 0, 2)
        s_layout.setSpacing(8)

        num_row = QHBoxLayout()
        num_row.addWidget(QLabel("已完成：", self._steps_panel))
        self._step_cur = QSpinBox(self._steps_panel)
        self._step_cur.setRange(0, 9999)
        self._step_cur.setValue(config.normalized_current() if config.mode == "steps" else 0)
        num_row.addWidget(self._step_cur)

        num_row.addWidget(QLabel(" / 目标总数：", self._steps_panel))
        self._step_target = QSpinBox(self._steps_panel)
        self._step_target.setRange(1, 9999)
        self._step_target.setValue(config.normalized_target() if config.mode == "steps" else 5)
        num_row.addWidget(self._step_target)
        num_row.addStretch(1)
        s_layout.addLayout(num_row)

        unit_row = QHBoxLayout()
        unit_row.addWidget(QLabel("单位（可选）：", self._steps_panel))
        self._unit_edit = QLineEdit(self._steps_panel)
        self._unit_edit.setPlaceholderText("如：题、章、页、项（可留空）")
        self._unit_edit.setMaxLength(8)
        self._unit_edit.setText(config.unit if config.mode == "steps" else "")
        unit_row.addWidget(self._unit_edit, 1)
        s_layout.addLayout(unit_row)

        self._step_cur.valueChanged.connect(self._on_steps_changed)
        self._step_target.valueChanged.connect(self._on_steps_changed)
        self._unit_edit.textChanged.connect(self._update_preview)
        layout.addWidget(self._steps_panel)

        # Live preview progress bar
        prev_box = QVBoxLayout()
        prev_box.setSpacing(4)
        self._preview_lbl = QLabel("", self)
        self._preview_lbl.setStyleSheet("font-size: 11px; color: #64748B;")
        prev_box.addWidget(self._preview_lbl)

        self._preview_bar = QProgressBar(self)
        self._preview_bar.setRange(0, 100)
        self._preview_bar.setTextVisible(False)
        self._preview_bar.setFixedHeight(8)
        self._preview_bar.setStyleSheet(
            """
            QProgressBar {
                background-color: #E2E8F0;
                border: none;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background-color: #4F7DF3;
                border-radius: 4px;
            }
            """
        )
        prev_box.addWidget(self._preview_bar)
        layout.addLayout(prev_box)

        hint = QLabel("提示：推进到 100% 时会自动勾选完成并记入今日总结。", self)
        hint.setStyleSheet("font-size: 11px; color: #64748B;")
        layout.addWidget(hint)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        if config.enabled:
            disable_btn = QPushButton("关闭进度条", self)
            disable_btn.setStyleSheet("color: #D9485F;")
            disable_btn.clicked.connect(self._on_disable)
            btn_row.addWidget(disable_btn)
        btn_row.addStretch(1)

        cancel_btn = QPushButton("取消", self)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("保存进度", self)
        save_btn.setDefault(True)
        save_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #4F7DF3;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 5px 14px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #3B6AE0; }
            """
        )
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self._set_mode(self._mode)

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self._btn_percent.setChecked(mode == "percent")
        self._btn_steps.setChecked(mode == "steps")
        self._percent_panel.setVisible(mode == "percent")
        self._steps_panel.setVisible(mode == "steps")
        self._update_preview()
        self.adjustSize()

    def _on_steps_changed(self) -> None:
        target = max(1, self._step_target.value())
        if self._step_cur.value() > target:
            self._step_cur.blockSignals(True)
            self._step_cur.setValue(target)
            self._step_cur.blockSignals(False)
        self._update_preview()

    def _build_current_config(self) -> ProgressConfig:
        if self._mode == "steps":
            target = max(1, self._step_target.value())
            current = max(0, min(target, self._step_cur.value()))
            return ProgressConfig(
                enabled=True,
                mode="steps",
                current=current,
                target=target,
                unit=self._unit_edit.text().strip(),
                last_updated_date=today_local_str(),
            )
        pct = max(0, min(100, self._pct_spin.value()))
        return ProgressConfig(
            enabled=True,
            mode="percent",
            current=pct,
            target=100,
            unit="",
            last_updated_date=today_local_str(),
        )

    def _update_preview(self) -> None:
        cfg = self._build_current_config()
        pct = cfg.percent()
        self._preview_bar.setValue(pct)
        self._preview_lbl.setText(f"预览：{cfg.summary_label()}")

    def _on_disable(self) -> None:
        self._result_config = ProgressConfig(enabled=False)
        self.accept()

    def _on_save(self) -> None:
        self._result_config = self._build_current_config()
        self.accept()

    def result_config(self) -> Optional[ProgressConfig]:
        return self._result_config
