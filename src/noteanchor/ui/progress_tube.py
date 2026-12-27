"""Pure-QPainter glass test-tube progress widget and lazy popup card."""

from __future__ import annotations

from typing import Callable, Optional, Tuple

from PyQt5.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt5.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.summary import ProgressTubeSnapshot
from noteanchor.ui.theme import ThemePalette, get_palette

# Deterministic micro-bubbles: (x_norm in 0..1, y_from_surface_norm in 0..1, radius_px, outlined)
_CLUSTER_BUBBLES: Tuple[Tuple[float, float, float, bool], ...] = (
    (0.46, 0.05, 2.1, True),
    (0.58, 0.08, 1.7, True),
    (0.38, 0.11, 1.4, True),
    (0.52, 0.14, 1.8, True),
    (0.64, 0.16, 1.2, False),
)

_RISING_DOTS: Tuple[Tuple[float, float, float], ...] = (
    (0.32, 0.24, 0.9),
    (0.55, 0.28, 1.1),
    (0.44, 0.35, 0.8),
    (0.68, 0.39, 1.0),
    (0.28, 0.45, 0.9),
    (0.58, 0.48, 1.1),
    (0.41, 0.54, 0.8),
    (0.71, 0.58, 0.9),
    (0.34, 0.63, 1.0),
    (0.51, 0.67, 0.9),
    (0.64, 0.72, 1.0),
    (0.29, 0.76, 0.8),
    (0.46, 0.80, 1.1),
    (0.59, 0.84, 0.9),
    (0.38, 0.88, 1.0),
    (0.69, 0.90, 0.8),
    (0.50, 0.93, 0.9),
)


def paint_glass_tube(
    painter: QPainter,
    tube_rect: QRectF,
    ratio: float,
    *,
    is_dark: bool = False,
    detailed: bool = True,
) -> None:
    """Render a vertical rounded glass test-tube with liquid, meniscus, highlights, and bubbles."""
    clamped = min(1.0, max(0.0, float(ratio)))
    if tube_rect.width() < 6 or tube_rect.height() < 12:
        return

    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)

    radius = tube_rect.width() / 2.0
    outer_path = QPainterPath()
    outer_path.addRoundedRect(tube_rect, radius, radius)

    # 1. Empty glass tube background
    glass_grad = QLinearGradient(tube_rect.topLeft(), tube_rect.topRight())
    if is_dark:
        glass_grad.setColorAt(0.0, QColor(30, 41, 59, 185))
        glass_grad.setColorAt(0.35, QColor(51, 65, 85, 130))
        glass_grad.setColorAt(0.75, QColor(30, 41, 59, 165))
        glass_grad.setColorAt(1.0, QColor(15, 23, 42, 200))
    else:
        glass_grad.setColorAt(0.0, QColor(203, 224, 248, 155))
        glass_grad.setColorAt(0.30, QColor(248, 251, 255, 225))
        glass_grad.setColorAt(0.75, QColor(236, 244, 255, 200))
        glass_grad.setColorAt(1.0, QColor(191, 214, 242, 165))
    painter.fillPath(outer_path, glass_grad)

    # Inner capsule clip
    inset = 1.4 if detailed else 1.1
    inner_rect = tube_rect.adjusted(inset, inset, -inset, -inset)
    inner_radius = max(2.0, inner_rect.width() / 2.0)
    inner_path = QPainterPath()
    inner_path.addRoundedRect(inner_rect, inner_radius, inner_radius)

    # 2. Liquid column + meniscus + micro-bubbles
    if clamped > 0.005:
        painter.save()
        painter.setClipPath(inner_path)

        fill_h = inner_rect.height() * clamped
        surface_y = inner_rect.bottom() - fill_h
        # Keep meniscus visibly inside inner_rect when near 100%
        min_surface = inner_rect.top() + min(4.0, inner_rect.width() * 0.16)
        if clamped >= 0.995:
            surface_y = inner_rect.top()
        else:
            surface_y = max(min_surface, surface_y)

        liquid_rect = QRectF(
            inner_rect.left(),
            surface_y,
            inner_rect.width(),
            inner_rect.bottom() - surface_y + 1.0,
        )
        liq_grad = QLinearGradient(
            QPointF(inner_rect.center().x(), surface_y),
            QPointF(inner_rect.center().x(), inner_rect.bottom()),
        )
        liq_grad.setColorAt(0.0, QColor("#3BA5F5"))
        liq_grad.setColorAt(0.42, QColor("#2576E8"))
        liq_grad.setColorAt(1.0, QColor("#1545CC"))
        painter.fillRect(liquid_rect, liq_grad)

        # Micro-bubbles inside liquid
        if fill_h > 10.0:
            if detailed and fill_h > 22.0:
                for bx, by_rel, br, outlined in _CLUSTER_BUBBLES:
                    cy = surface_y + 4.0 + by_rel * min(fill_h * 0.65, 85.0)
                    if cy + br >= inner_rect.bottom() - 2.0:
                        continue
                    cx = inner_rect.left() + bx * inner_rect.width()
                    if outlined:
                        painter.setPen(QPen(QColor(224, 245, 255, 200), 1.0))
                        painter.setBrush(QColor(255, 255, 255, 45))
                    else:
                        painter.setPen(Qt.NoPen)
                        painter.setBrush(QColor(224, 245, 255, 145))
                    painter.drawEllipse(QPointF(cx, cy), br, br)

            dot_count = len(_RISING_DOTS) if detailed else 6
            painter.setPen(Qt.NoPen)
            for idx in range(dot_count):
                dx, dy_rel, dr = _RISING_DOTS[idx]
                cy = surface_y + 4.0 + dy_rel * max(4.0, fill_h - 6.0)
                if cy + dr >= inner_rect.bottom() - 1.5:
                    continue
                cx = inner_rect.left() + dx * inner_rect.width()
                r_scaled = dr if detailed else max(0.65, dr * 0.72)
                alpha = 120 if dy_rel > 0.5 else 95
                painter.setBrush(QColor(224, 242, 255, alpha))
                painter.drawEllipse(QPointF(cx, cy), r_scaled, r_scaled)

        # Meniscus 3D ellipse (skip flat top edge when 100% full)
        if clamped < 0.995:
            meniscus_h = max(3.0, min(7.2, inner_rect.width() * 0.23))
            men_rect = QRectF(
                inner_rect.left(),
                surface_y - meniscus_h / 2.0,
                inner_rect.width(),
                meniscus_h,
            )
            painter.setBrush(QColor("#57C1FF"))
            painter.setPen(QPen(QColor("#1A62CC"), 1.0 if detailed else 0.8))
            painter.drawEllipse(men_rect)

        painter.restore()

    # 3. Cylindrical glass specular highlights (drawn over liquid)
    painter.save()
    painter.setClipPath(inner_path)

    left_hl = QRectF(
        inner_rect.left() + inner_rect.width() * 0.14,
        inner_rect.top() + inner_rect.width() * 0.28,
        max(1.8, inner_rect.width() * 0.17),
        max(4.0, inner_rect.height() - inner_rect.width() * 0.56),
    )
    hl_grad = QLinearGradient(left_hl.topLeft(), left_hl.bottomLeft())
    hl_grad.setColorAt(0.0, QColor(255, 255, 255, 35))
    hl_grad.setColorAt(0.15, QColor(255, 255, 255, 130))
    hl_grad.setColorAt(0.85, QColor(255, 255, 255, 110))
    hl_grad.setColorAt(1.0, QColor(255, 255, 255, 30))
    painter.setPen(Qt.NoPen)
    painter.setBrush(hl_grad)
    painter.drawRoundedRect(left_hl, left_hl.width() / 2.0, left_hl.width() / 2.0)

    right_hl = QRectF(
        inner_rect.right() - inner_rect.width() * 0.20,
        inner_rect.top() + inner_rect.width() * 0.35,
        max(1.2, inner_rect.width() * 0.09),
        max(4.0, inner_rect.height() - inner_rect.width() * 0.70),
    )
    painter.setBrush(QColor(255, 255, 255, 65))
    painter.drawRoundedRect(right_hl, right_hl.width() / 2.0, right_hl.width() / 2.0)

    painter.restore()

    # 4. Outer glass rim & subtle inner edge highlight
    rim_color = QColor("#64748B") if is_dark else QColor("#1E3A5F")
    painter.setPen(QPen(rim_color, 1.35 if detailed else 1.15))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(outer_path)

    painter.setPen(QPen(QColor(255, 255, 255, 120), 0.75))
    painter.drawPath(inner_path)

    painter.restore()


class MiniGlassTubeButton(QWidget):
    """Compact vertical glass liquid tube placed at the bottom of TabRail."""

    clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(32, 74)
        self.setCursor(Qt.PointingHandCursor)
        self._ratio = 0.0
        self._display_ratio = 0.0
        self._percent = 0
        self._is_dark = False
        self._hovered = False
        self._pressed = False
        self._anim: Optional[QVariantAnimation] = None

    def display_ratio(self) -> float:
        return self._display_ratio

    def set_snapshot(self, snapshot: ProgressTubeSnapshot, *, is_dark: bool = False) -> None:
        target = min(1.0, max(0.0, snapshot.ratio))
        self._percent = snapshot.percent
        self._is_dark = is_dark
        self.setToolTip(snapshot.tooltip_text)

        if abs(target - self._ratio) < 0.002:
            self._ratio = target
            self._display_ratio = target
            self.update()
            return

        start = self._display_ratio
        self._ratio = target
        if not self.isVisible():
            self._display_ratio = target
            self.update()
            return

        self._start_transition(start, target)

    def _start_transition(self, start: float, end: float) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        anim = QVariantAnimation(self)
        anim.setDuration(220)
        anim.setStartValue(float(start))
        anim.setEndValue(float(end))
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._on_anim_value)
        anim.finished.connect(self._on_anim_finished)
        self._anim = anim
        anim.start()

    def _on_anim_value(self, value: object) -> None:
        try:
            self._display_ratio = float(value)
        except (TypeError, ValueError):
            return
        self.update()

    def _on_anim_finished(self) -> None:
        self._display_ratio = self._ratio
        if self._anim is not None:
            self._anim.deleteLater()
            self._anim = None
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            was_pressed = self._pressed
            self._pressed = False
            self.update()
            if was_pressed and self.rect().contains(event.pos()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        bg_rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        if self._pressed:
            bg_color = QColor(37, 99, 235, 36 if not self._is_dark else 58)
            border_color = QColor("#2563EB")
        elif self._hovered:
            bg_color = QColor(255, 255, 255, 225) if not self._is_dark else QColor(30, 41, 59, 220)
            border_color = QColor("#64748B") if not self._is_dark else QColor("#60A5FA")
        else:
            bg_color = QColor(255, 255, 255, 195) if not self._is_dark else QColor(15, 23, 42, 180)
            border_color = QColor("#CBD5E1") if not self._is_dark else QColor("#334155")

        pill_path = QPainterPath()
        pill_path.addRoundedRect(bg_rect, 8.0, 8.0)
        painter.fillPath(pill_path, bg_color)
        painter.setPen(QPen(border_color, 1.0))
        painter.drawPath(pill_path)

        # Top percentage label
        text_color = QColor("#E2E8F0") if self._is_dark else QColor("#1E293B")
        painter.setPen(text_color)
        font = QFont(self.font())
        font.setPointSize(7)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(0.0, 3.0, float(self.width()), 13.0),
            Qt.AlignCenter,
            f"{self._percent}%",
        )

        # Vertical mini glass tube
        tube_w = 14.0
        tube_h = 50.0
        tube_x = (self.width() - tube_w) / 2.0
        tube_y = 18.0
        paint_glass_tube(
            painter,
            QRectF(tube_x, tube_y, tube_w, tube_h),
            self._display_ratio,
            is_dark=self._is_dark,
            detailed=False,
        )


class HeaderGlassTubePill(QWidget):
    """Compact header capsule showing a miniature glass tube and percentage."""

    clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(56, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._ratio = 0.0
        self._display_ratio = 0.0
        self._percent = 0
        self._is_dark = False
        self._hovered = False
        self._pressed = False
        self._anim: Optional[QVariantAnimation] = None

    def display_ratio(self) -> float:
        return self._display_ratio

    def set_snapshot(self, snapshot: ProgressTubeSnapshot, *, is_dark: bool = False) -> None:
        target = min(1.0, max(0.0, snapshot.ratio))
        self._percent = snapshot.percent
        self._is_dark = is_dark
        self.setToolTip(snapshot.tooltip_text)

        if abs(target - self._ratio) < 0.002:
            self._ratio = target
            self._display_ratio = target
            self.update()
            return

        start = self._display_ratio
        self._ratio = target
        if not self.isVisible():
            self._display_ratio = target
            self.update()
            return

        self._start_transition(start, target)

    def _start_transition(self, start: float, end: float) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        anim = QVariantAnimation(self)
        anim.setDuration(220)
        anim.setStartValue(float(start))
        anim.setEndValue(float(end))
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._on_anim_value)
        anim.finished.connect(self._on_anim_finished)
        self._anim = anim
        anim.start()

    def _on_anim_value(self, value: object) -> None:
        try:
            self._display_ratio = float(value)
        except (TypeError, ValueError):
            return
        self.update()

    def _on_anim_finished(self) -> None:
        self._display_ratio = self._ratio
        if self._anim is not None:
            self._anim.deleteLater()
            self._anim = None
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            was_pressed = self._pressed
            self._pressed = False
            self.update()
            if was_pressed and self.rect().contains(event.pos()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        bg_rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        if self._pressed:
            bg_color = QColor(37, 99, 235, 32 if not self._is_dark else 58)
            border_color = QColor("#2563EB")
        elif self._hovered:
            bg_color = QColor("#F8FAFC") if not self._is_dark else QColor("#1E293B")
            border_color = QColor("#94A3B8") if not self._is_dark else QColor("#60A5FA")
        else:
            bg_color = QColor("#FFFFFF") if not self._is_dark else QColor("#172033")
            border_color = QColor("#E2E8F0") if not self._is_dark else QColor("#334155")

        pill_path = QPainterPath()
        pill_path.addRoundedRect(bg_rect, 9.0, 9.0)
        painter.fillPath(pill_path, bg_color)
        painter.setPen(QPen(border_color, 1.0))
        painter.drawPath(pill_path)

        paint_glass_tube(
            painter,
            QRectF(7.0, 4.0, 10.0, 18.0),
            self._display_ratio,
            is_dark=self._is_dark,
            detailed=False,
        )

        text_color = QColor("#E2E8F0") if self._is_dark else QColor("#1E293B")
        painter.setPen(text_color)
        font = QFont(self.font())
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(19.0, 0.0, 33.0, 26.0),
            Qt.AlignCenter,
            f"{self._percent}%",
        )


class GlassProgressTubeWidget(QWidget):
    """Detailed vertical glass test-tube widget with right-side graduation scale."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(136, 152)
        self._ratio = 0.0
        self._display_ratio = 0.0
        self._total_count = 0
        self._is_dark = False
        self._anim: Optional[QVariantAnimation] = None

    def display_ratio(self) -> float:
        return self._display_ratio

    def set_snapshot(self, snapshot: ProgressTubeSnapshot, *, is_dark: bool = False) -> None:
        target = min(1.0, max(0.0, snapshot.ratio))
        self._total_count = snapshot.total_count
        self._is_dark = is_dark
        if abs(target - self._ratio) < 0.002:
            self._ratio = target
            self._display_ratio = target
            self.update()
            return

        start = self._display_ratio
        self._ratio = target
        if not self.isVisible():
            self._display_ratio = target
            self.update()
            return
        self._start_transition(start, target)

    def _start_transition(self, start: float, end: float) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        anim = QVariantAnimation(self)
        anim.setDuration(220)
        anim.setStartValue(float(start))
        anim.setEndValue(float(end))
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.valueChanged.connect(self._on_anim_value)
        anim.finished.connect(self._on_anim_finished)
        self._anim = anim
        anim.start()

    def _on_anim_value(self, value: object) -> None:
        try:
            self._display_ratio = float(value)
        except (TypeError, ValueError):
            return
        self.update()

    def _on_anim_finished(self) -> None:
        self._display_ratio = self._ratio
        if self._anim is not None:
            self._anim.deleteLater()
            self._anim = None
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        tube_rect = QRectF(28.0, 6.0, 34.0, 140.0)
        paint_glass_tube(
            painter,
            tube_rect,
            self._display_ratio,
            is_dark=self._is_dark,
            detailed=True,
        )

        # Right-side scale ticks (7 subdivisions: 12.5% .. 87.5%; major labels at 25%, 50%, 75%)
        scale_x = tube_rect.right() + 5.0
        font = QFont(self.font())
        font.setPointSize(8)
        painter.setFont(font)

        inner_top = tube_rect.top() + 2.0
        inner_bottom = tube_rect.bottom() - 2.0
        inner_h = inner_bottom - inner_top

        for step in range(1, 8):
            frac = step / 8.0
            y = inner_bottom - inner_h * frac
            is_major = step in (2, 4, 6)
            submerged = self._display_ratio >= frac - 0.01

            tick_len = 5.5 if is_major else 3.2
            if submerged:
                tick_color = QColor("#3B82F6")
            else:
                tick_color = QColor("#475569") if self._is_dark else QColor("#CBD5E1")
            painter.setPen(QPen(tick_color, 1.2 if is_major else 1.0))
            painter.drawLine(QPointF(scale_x, y), QPointF(scale_x + tick_len, y))

            if is_major:
                pct = int(round(frac * 100))
                if self._total_count >= 4 and (self._total_count * step) % 8 == 0:
                    label = f"{(self._total_count * step) // 8} 项"
                else:
                    label = f"{pct}%"
                if submerged:
                    text_color = QColor("#E2E8F0") if self._is_dark else QColor("#1E293B")
                else:
                    text_color = QColor("#94A3B8") if self._is_dark else QColor("#64748B")
                painter.setPen(text_color)
                painter.drawText(
                    QRectF(scale_x + 9.0, y - 8.0, 50.0, 16.0),
                    Qt.AlignVCenter | Qt.AlignLeft,
                    label,
                )


class GlassTubePopup(QFrame):
    """Lazy-loaded, WA_DeleteOnClose floating card showing full glass test-tube progress."""

    mode_changed = pyqtSignal(str)
    tab_jump_requested = pyqtSignal(str)

    def __init__(
        self,
        snapshot_loader: Callable[[str], ProgressTubeSnapshot],
        *,
        initial_mode: str = "today",
        palette: Optional[ThemePalette] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setObjectName("glassTubePopup")
        self._snapshot_loader = snapshot_loader
        self._mode = "7d" if initial_mode == "7d" else "today"
        self._palette = palette or get_palette("pure")

        self._build_ui()
        self._apply_styles()
        self.refresh()

    def _build_ui(self) -> None:
        self.setFixedWidth(216)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        # Mode switcher pills
        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self._btn_today = QPushButton("今日", self)
        self._btn_today.setObjectName("tubeModeBtn")
        self._btn_today.setCursor(Qt.PointingHandCursor)
        self._btn_today.clicked.connect(lambda: self.set_mode("today"))

        self._btn_7d = QPushButton("近 7 日", self)
        self._btn_7d.setObjectName("tubeModeBtn")
        self._btn_7d.setCursor(Qt.PointingHandCursor)
        self._btn_7d.clicked.connect(lambda: self.set_mode("7d"))

        mode_row.addWidget(self._btn_today, 1)
        mode_row.addWidget(self._btn_7d, 1)
        root.addLayout(mode_row)

        # Header row: label + bold percentage (matches reference image)
        header_row = QHBoxLayout()
        header_row.setContentsMargins(2, 2, 2, 0)
        self._caption_label = QLabel("TODAY", self)
        self._caption_label.setObjectName("tubeCaption")
        self._percent_label = QLabel("0%", self)
        self._percent_label.setObjectName("tubePercent")
        self._percent_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header_row.addWidget(self._caption_label)
        header_row.addStretch(1)
        header_row.addWidget(self._percent_label)
        root.addLayout(header_row)

        # Central glass test-tube
        self._tube = GlassProgressTubeWidget(self)
        root.addWidget(self._tube, 0, Qt.AlignHCenter)

        # Footer readout
        self._footer_label = QLabel("", self)
        self._footer_label.setObjectName("tubeFooter")
        self._footer_label.setAlignment(Qt.AlignCenter)
        self._footer_label.setWordWrap(True)
        root.addWidget(self._footer_label)

        # Compact per-tab breakdown container
        self._tabs_box = QWidget(self)
        self._tabs_layout = QVBoxLayout(self._tabs_box)
        self._tabs_layout.setContentsMargins(0, 4, 0, 0)
        self._tabs_layout.setSpacing(3)
        root.addWidget(self._tabs_box)

    def _apply_styles(self) -> None:
        is_dark = self._palette.is_dark
        bg = "#1E293B" if is_dark else "#FFFFFF"
        border = "#334155" if is_dark else "#CBD5E1"
        text = "#F1F5F9" if is_dark else "#0F172A"
        muted = "#94A3B8" if is_dark else "#64748B"
        btn_bg = "#0F172A" if is_dark else "#F1F5F9"
        btn_active_bg = "#2563EB"
        row_hover = "#334155" if is_dark else "#EFF6FF"

        self.setStyleSheet(
            f"""
            QFrame#glassTubePopup {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 12px;
            }}
            QLabel#tubeCaption {{
                color: {muted};
                font-size: 11px;
                font-weight: 600;
                letter-spacing: 0.8px;
                background: transparent;
            }}
            QLabel#tubePercent {{
                color: {text};
                font-size: 16px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#tubeFooter {{
                color: {muted};
                font-size: 11px;
                background: transparent;
            }}
            QPushButton#tubeModeBtn {{
                background-color: {btn_bg};
                color: {muted};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton#tubeModeBtn[active="true"] {{
                background-color: {btn_active_bg};
                color: #FFFFFF;
                border-color: {btn_active_bg};
            }}
            QPushButton.tubeTabRow {{
                background: transparent;
                color: {text};
                border: none;
                border-radius: 6px;
                padding: 3px 6px;
                font-size: 11px;
                text-align: left;
            }}
            QPushButton.tubeTabRow:hover {{
                background-color: {row_hover};
            }}
            """
        )

    def set_mode(self, mode: str) -> None:
        norm = "7d" if mode == "7d" else "today"
        if norm == self._mode:
            return
        self._mode = norm
        self.mode_changed.emit(norm)
        self.refresh()

    def refresh(self) -> None:
        snapshot = self._snapshot_loader(self._mode)
        self._caption_label.setText(snapshot.label)
        self._percent_label.setText(f"{snapshot.percent}%")
        self._footer_label.setText(snapshot.footer_text)
        self._tube.set_snapshot(snapshot, is_dark=self._palette.is_dark)

        for btn, is_active in (
            (self._btn_today, self._mode == "today"),
            (self._btn_7d, self._mode == "7d"),
        ):
            btn.setProperty("active", is_active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        while self._tabs_layout.count():
            item = self._tabs_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if snapshot.tab_stats:
            self._tabs_box.show()
            for stat in snapshot.tab_stats[:4]:
                row_btn = QPushButton(
                    f"• {stat.tab_title}   {stat.completed_count}/{stat.total_count} ({stat.percent}%)",
                    self._tabs_box,
                )
                row_btn.setProperty("class", "tubeTabRow")
                row_btn.setCursor(Qt.PointingHandCursor)
                row_btn.clicked.connect(
                    lambda _checked=False, tid=stat.tab_id: self._on_tab_row_clicked(tid)
                )
                self._tabs_layout.addWidget(row_btn)
        else:
            self._tabs_box.hide()

        self.adjustSize()

    def _on_tab_row_clicked(self, tab_id: str) -> None:
        self.tab_jump_requested.emit(tab_id)
        self.close()

    def popup_near(self, anchor: QWidget) -> None:
        self.adjustSize()
        pos = anchor.mapToGlobal(
            QPoint(anchor.width() - self.width(), anchor.height() + 6)
        )
        screen = QApplication.screenAt(anchor.mapToGlobal(anchor.rect().center()))
        if screen is not None:
            avail = screen.availableGeometry()
            pos.setX(max(avail.left() + 8, min(pos.x(), avail.right() - self.width() - 8)))
            pos.setY(max(avail.top() + 8, min(pos.y(), avail.bottom() - self.height() - 8)))
        self.move(pos)
        self.show()
