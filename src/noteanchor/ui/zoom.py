"""Shared Ctrl+Wheel zoom helpers for NoteAnchor windows and dialogs."""

from __future__ import annotations

import time
from typing import Callable

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import QWidget

from noteanchor.models import DEFAULT_FONT_SIZE, MAX_FONT_SIZE, MIN_FONT_SIZE


class WheelZoomAccumulator:
    """Normalizes discrete mouse wheel notches and smooth touchpad pixel deltas."""

    STEP_THRESHOLD = 120
    IDLE_RESET_SEC = 0.35

    def __init__(self) -> None:
        self._accum = 0
        self._last_ts = 0.0

    def reset(self) -> None:
        self._accum = 0
        self._last_ts = 0.0

    def feed(self, event) -> int:
        now = time.monotonic()
        if (now - self._last_ts) > self.IDLE_RESET_SEC:
            self._accum = 0
        self._last_ts = now

        delta = event.angleDelta().y()
        if delta == 0:
            delta = event.pixelDelta().y()
        if delta == 0:
            return 0

        if (self._accum > 0 and delta < 0) or (self._accum < 0 and delta > 0):
            self._accum = 0

        self._accum += delta
        steps = 0
        while self._accum >= self.STEP_THRESHOLD:
            self._accum -= self.STEP_THRESHOLD
            steps += 1
        while self._accum <= -self.STEP_THRESHOLD:
            self._accum += self.STEP_THRESHOLD
            steps -= 1
        return steps


class CtrlWheelZoomFilter(QObject):
    """App-level wheel filter scoped to descendants of a single target window."""

    def __init__(
        self,
        target_window: QWidget,
        handler: Callable[[object], bool],
    ) -> None:
        super().__init__(target_window)
        self._target_window = target_window
        self._handler = handler

    def eventFilter(self, obj, event) -> bool:
        if event.type() != QEvent.Wheel:
            return False
        if not (event.modifiers() & Qt.ControlModifier):
            return False
        if not isinstance(obj, QWidget):
            return False
        if obj.window() is not self._target_window:
            return False
        return bool(self._handler(event))


def format_zoom_label(font_size: int) -> str:
    """Format a concise transient zoom indicator label for the floating badge."""
    pct = round(font_size * 100 / DEFAULT_FONT_SIZE)
    if font_size == DEFAULT_FONT_SIZE:
        return f"字号 {DEFAULT_FONT_SIZE}px（默认）"
    if font_size <= MIN_FONT_SIZE:
        return f"字号 {font_size}px ({pct}% · 最小)"
    if font_size >= MAX_FONT_SIZE:
        return f"字号 {font_size}px ({pct}% · 最大)"
    return f"字号 {font_size}px ({pct}%)"
