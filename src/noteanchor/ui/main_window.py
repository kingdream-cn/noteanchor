"""Main frameless sticky-note window with colored left tabs, color popover, drag & resize."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import threading
from typing import TYPE_CHECKING, List, Optional, Tuple

from PyQt5.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from noteanchor import APP_DISPLAY_NAME, __version__
from noteanchor.autostart import is_autostart_enabled, set_autostart_enabled
from noteanchor.icons import app_icon, svg_icon
from noteanchor.models import (
    DEFAULT_FONT_SIZE,
    DEFAULT_SKIN_OVERLAY,
    MAX_FONT_SIZE,
    MAX_SKIN_OVERLAY,
    MIN_FONT_SIZE,
    MIN_SKIN_OVERLAY,
    AppState,
    NoteTab,
    ProgressConfig,
    TodoItem,
    VALID_PRIORITIES,
    VALID_SKIN_TONES,
    local_now,
    now_iso,
    today_local_str,
)
from noteanchor.storage import StateStorage
from noteanchor.summary import build_progress_tube_snapshot
from noteanchor.ui.note_view import NoteView
from noteanchor.ui.reminder_dialog import ReminderDialog
from noteanchor.ui.search_view import SearchView
from noteanchor.ui.skin import (
    build_card_clip_path,
    build_cover_pixmap,
    detect_image_tone,
    import_skin_image,
    resolve_skin_palette,
    skin_veil_color,
)
from noteanchor.ui.tab_rail import TabRail
from noteanchor.ui.theme import PALETTE_ORDER, PALETTES, build_card_stylesheet, get_palette
from noteanchor.ui.todo_view import TodoView
from noteanchor.ui.zoom import (
    CtrlWheelZoomFilter,
    WheelZoomAccumulator,
    format_zoom_label,
)
from noteanchor.window_manager import (
    WindowLayerManager,
    try_start_system_move,
    try_start_system_resize,
)

if TYPE_CHECKING:
    from noteanchor.updater import UpdateInfo


class _UpdateCheckBridge(QObject):
    """Thread-safe signal bridge delivering one-shot update check results to the GUI thread."""

    finished = pyqtSignal(object, object, bool)  # (UpdateInfo | None, error | None, is_manual)


class _DesktopRaiseClickFilter(QObject):
    """Raises a desktop-anchored window whenever any widget inside it receives a mouse press."""

    def __init__(self, target_window: QWidget, on_click) -> None:
        super().__init__(target_window)
        self._target = target_window
        self._on_click = on_click

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            if obj is self._target or self._target.isAncestorOf(obj):
                self._on_click()
        return False


class _SkinnedCardFrame(QFrame):
    """Main card frame that paints an optional cached cover wallpaper + readability veil."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._skin_path: Optional[Path] = None
        self._source_image: Optional[QImage] = None
        self._detected_tone: str = "light"
        self._scaled_pixmap: Optional[QPixmap] = None
        self._scaled_size = QSize()
        self._effective_dark = False
        self._overlay = DEFAULT_SKIN_OVERLAY
        self._border_color = QColor(15, 23, 42, 42)

    def has_skin(self) -> bool:
        return self._source_image is not None and not self._source_image.isNull()

    def set_skin(
        self,
        path: Optional[Path],
        *,
        tone_mode: str,
        overlay: float,
    ) -> Tuple[bool, str]:
        if path is None or not path.is_file():
            changed = self._source_image is not None or self._skin_path is not None
            self._skin_path = None
            self._source_image = None
            self._scaled_pixmap = None
            self._scaled_size = QSize()
            self._detected_tone = "light"
            if changed:
                self.update()
            return (False, "light")

        image_changed = False
        if path != self._skin_path or self._source_image is None:
            img = QImage(str(path))
            if img.isNull():
                changed = self._source_image is not None or self._skin_path is not None
                self._skin_path = None
                self._source_image = None
                self._scaled_pixmap = None
                self._scaled_size = QSize()
                self._detected_tone = "light"
                if changed:
                    self.update()
                return (False, "light")
            self._skin_path = path
            self._source_image = img
            self._detected_tone = detect_image_tone(img)
            self._scaled_pixmap = None
            self._scaled_size = QSize()
            image_changed = True

        effective = self._detected_tone if tone_mode == "auto" else tone_mode
        new_effective_dark = effective == "dark"
        new_overlay = max(MIN_SKIN_OVERLAY, min(MAX_SKIN_OVERLAY, float(overlay)))
        params_changed = (
            image_changed
            or new_effective_dark != self._effective_dark
            or abs(new_overlay - self._overlay) > 1e-4
        )
        self._effective_dark = new_effective_dark
        self._overlay = new_overlay
        self._border_color = (
            QColor(255, 255, 255, 52) if self._effective_dark else QColor(15, 23, 42, 42)
        )
        if params_changed:
            self.update()
        return (True, self._detected_tone)

    def resizeEvent(self, event) -> None:
        if event.size() != self._scaled_size:
            self._scaled_pixmap = None
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:
        if self._source_image is None or self._source_image.isNull():
            super().paintEvent(event)
            return

        if self._scaled_pixmap is None or self._scaled_size != self.size():
            self._scaled_pixmap = build_cover_pixmap(self._source_image, self.size())
            self._scaled_size = self.size()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = build_card_clip_path(rect)
        painter.save()
        painter.setClipPath(clip)
        painter.drawPixmap(0, 0, self._scaled_pixmap)
        painter.fillRect(self.rect(), skin_veil_color(self._effective_dark, self._overlay))
        # Paint translucent glass header & footer tints directly onto the opaque card backing store
        # so Qt5 WA_TranslucentBackground never punches alpha holes into child widgets.
        hdr = self.findChild(QFrame, "headerBar")
        if hdr is not None and hdr.isVisible():
            hdr_tint = QColor(15, 23, 42, 86) if self._effective_dark else QColor(255, 255, 255, 92)
            painter.fillRect(hdr.geometry(), hdr_tint)
        ftr_tint = QColor(15, 23, 42, 60) if self._effective_dark else QColor(255, 255, 255, 68)
        footer_h = 34
        painter.fillRect(0, max(0, self.height() - footer_h), self.width(), footer_h, ftr_tint)
        painter.restore()

        painter.setPen(QPen(self._border_color, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip)
        painter.end()


class ColorSwatchPopup(QFrame):
    color_picked = pyqtSignal(str)
    apply_color_all_requested = pyqtSignal(str)
    pick_skin_requested = pyqtSignal()
    clear_skin_requested = pyqtSignal()
    skin_tone_changed = pyqtSignal(str)
    skin_overlay_changed = pyqtSignal(float)
    skin_overlay_committed = pyqtSignal(float)

    def __init__(
        self,
        current_color: str,
        parent: Optional[QWidget] = None,
        *,
        has_skin: bool = False,
        skin_tone: str = "auto",
        skin_overlay: float = DEFAULT_SKIN_OVERLAY,
    ) -> None:
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setObjectName("colorPopup")
        self.setStyleSheet(
            """
            QFrame#colorPopup {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 12px;
            }
            QLabel.popTitle {
                color: #334155;
                font-size: 11px;
                font-weight: 600;
                background: transparent;
            }
            QLabel.popMuted {
                color: #64748B;
                font-size: 11px;
                background: transparent;
            }
            QPushButton.popLink {
                background: transparent;
                color: #2563EB;
                border: none;
                padding: 0px 2px;
                font-size: 11px;
            }
            QPushButton.popLink:hover {
                text-decoration: underline;
            }
            QPushButton.popActionBtn {
                background-color: #F8FAFC;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 500;
            }
            QPushButton.popActionBtn:hover {
                border-color: #2563EB;
                color: #2563EB;
                background-color: #EFF6FF;
            }
            QPushButton.popToneBtn {
                background-color: #F1F5F9;
                color: #475569;
                border: 1px solid #E2E8F0;
                border-radius: 6px;
                padding: 3px 8px;
                font-size: 11px;
            }
            QPushButton.popToneBtn:hover {
                border-color: #94A3B8;
            }
            QPushButton.popToneBtn:checked {
                background-color: #2563EB;
                color: #FFFFFF;
                border-color: #2563EB;
                font-weight: 600;
            }
            QFrame.popDivider {
                background-color: #E2E8F0;
                max-height: 1px;
                min-height: 1px;
                border: none;
            }
            """
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(11, 9, 11, 10)
        outer.setSpacing(7)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        lbl_color = QLabel("标签配色", self)
        lbl_color.setProperty("class", "popTitle")
        hdr.addWidget(lbl_color, 1)

        btn_all = QPushButton("应用到全部标签", self)
        btn_all.setProperty("class", "popLink")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.clicked.connect(lambda: self._apply_all(current_color))
        hdr.addWidget(btn_all, 0)
        outer.addLayout(hdr)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        for key in PALETTE_ORDER:
            pal = PALETTES[key]
            btn = QToolButton(self)
            btn.setFixedSize(24, 24)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(pal.label)
            is_selected = key == current_color
            is_pure = key == "pure"
            fill = "#FFFFFF" if is_pure else (pal.tab_bg if not pal.is_dark else pal.body_bg)
            border_color = "#1E293B" if is_selected else ("#CBD5E1" if is_pure else pal.border)
            border_w = "2px" if is_selected else "1px"
            btn.setStyleSheet(
                f"""
                QToolButton {{
                    background-color: {fill};
                    border: {border_w} solid {border_color};
                    border-radius: 12px;
                }}
                QToolButton:hover {{
                    border: 2px solid {pal.accent};
                }}
                """
            )
            if is_selected:
                check_color = "#2563EB" if is_pure else "#FFFFFF"
                btn.setIcon(svg_icon("check", check_color, 12))
                btn.setIconSize(QSize(12, 12))
            btn.clicked.connect(lambda _c=False, k=key: self._pick(k))
            row.addWidget(btn)
        outer.addLayout(row)

        div = QFrame(self)
        div.setProperty("class", "popDivider")
        outer.addWidget(div)

        lbl_skin = QLabel("自定义图片皮肤（全局）", self)
        lbl_skin.setProperty("class", "popTitle")
        outer.addWidget(lbl_skin)

        skin_btns = QHBoxLayout()
        skin_btns.setContentsMargins(0, 0, 0, 0)
        skin_btns.setSpacing(6)

        pick_btn = QPushButton("选择背景图片…" if not has_skin else "更换背景图片…", self)
        pick_btn.setProperty("class", "popActionBtn")
        pick_btn.setCursor(Qt.PointingHandCursor)
        pick_btn.clicked.connect(self._on_pick_skin)
        skin_btns.addWidget(pick_btn, 1)

        if has_skin:
            clear_btn = QPushButton("恢复纯色", self)
            clear_btn.setProperty("class", "popActionBtn")
            clear_btn.setCursor(Qt.PointingHandCursor)
            clear_btn.clicked.connect(self._on_clear_skin)
            skin_btns.addWidget(clear_btn, 0)
        outer.addLayout(skin_btns)

        if has_skin:
            tone_row = QHBoxLayout()
            tone_row.setContentsMargins(0, 2, 0, 0)
            tone_row.setSpacing(4)
            tone_lbl = QLabel("文字明暗", self)
            tone_lbl.setProperty("class", "popMuted")
            tone_row.addWidget(tone_lbl, 0)
            tone_row.addStretch(1)

            self._tone_buttons = {}
            for t_key, t_lbl in (("auto", "自动"), ("light", "浅底深字"), ("dark", "深底浅字")):
                tb = QPushButton(t_lbl, self)
                tb.setProperty("class", "popToneBtn")
                tb.setCheckable(True)
                tb.setChecked(skin_tone == t_key)
                tb.setCursor(Qt.PointingHandCursor)
                tb.clicked.connect(lambda _c=False, tk=t_key: self._on_tone_clicked(tk))
                tone_row.addWidget(tb, 0)
                self._tone_buttons[t_key] = tb
            outer.addLayout(tone_row)

            ov_row = QHBoxLayout()
            ov_row.setContentsMargins(0, 0, 0, 0)
            ov_row.setSpacing(6)
            ov_lbl = QLabel("遮罩浓度", self)
            ov_lbl.setProperty("class", "popMuted")
            ov_row.addWidget(ov_lbl, 0)

            ov_slider = QSlider(Qt.Horizontal, self)
            ov_slider.setRange(int(round(MIN_SKIN_OVERLAY * 100)), int(round(MAX_SKIN_OVERLAY * 100)))
            cur_pct = max(
                int(round(MIN_SKIN_OVERLAY * 100)),
                min(int(round(MAX_SKIN_OVERLAY * 100)), int(round(skin_overlay * 100))),
            )
            ov_slider.setValue(cur_pct)
            ov_val = QLabel(f"{cur_pct}%", self)
            ov_val.setProperty("class", "popMuted")
            ov_val.setFixedWidth(30)

            def _on_ov_change(v: int) -> None:
                ov_val.setText(f"{v}%")
                self.skin_overlay_changed.emit(round(v / 100.0, 2))

            ov_slider.valueChanged.connect(_on_ov_change)
            ov_slider.sliderReleased.connect(
                lambda: self.skin_overlay_committed.emit(round(ov_slider.value() / 100.0, 2))
            )
            ov_row.addWidget(ov_slider, 1)
            ov_row.addWidget(ov_val, 0)
            outer.addLayout(ov_row)

    def _pick(self, color_key: str) -> None:
        self.color_picked.emit(color_key)
        self.close()

    def _apply_all(self, color_key: str) -> None:
        self.apply_color_all_requested.emit(color_key)
        self.close()

    def _on_pick_skin(self) -> None:
        self.close()
        self.pick_skin_requested.emit()

    def _on_clear_skin(self) -> None:
        self.close()
        self.clear_skin_requested.emit()

    def _on_tone_clicked(self, tone_key: str) -> None:
        for tk, btn in self._tone_buttons.items():
            btn.setChecked(tk == tone_key)
        self.skin_tone_changed.emit(tone_key)


class MainWindow(QWidget):
    """Frameless desktop sticky note window."""

    state_mutated = pyqtSignal()
    quit_requested = pyqtSignal()
    update_available_changed = pyqtSignal(object)  # UpdateInfo or None

    RESIZE_MARGIN = 6

    def __init__(
        self,
        storage: StateStorage,
        state: AppState,
        window_mgr: WindowLayerManager,
        startup_notice: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._state = state
        self._window_mgr = window_mgr
        self._force_quit = False
        self._startup_notice_is_wayland = False

        # Drag / resize tracking
        self._dragging = False
        self._drag_offset = QPoint()
        self._drag_press_local: Optional[QPoint] = None
        self._resize_edges = 0
        self._resize_start_global = QPoint()
        self._resize_start_geo = QRect()
        self._geo_ready = False

        # Debounced geometry persistence
        self._geo_timer = QTimer(self)
        self._geo_timer.setSingleShot(True)
        self._geo_timer.setInterval(400)
        self._geo_timer.timeout.connect(self._persist_geometry)

        # 5-second undo deletion state
        self._pending_undo_tab_id: Optional[str] = None
        self._pending_undo_item_ids: List[str] = []
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.setInterval(5000)
        self._undo_timer.timeout.connect(self._hide_undo_bar)

        self._search_open = False
        self._progress_tube_mode = "today"
        self._last_card_style_key: Optional[Tuple[str, bool, int, bool]] = None
        self._last_opacity: Optional[float] = None
        self._summary_dialog = None
        self._update_dialog = None
        self._available_update: Optional[UpdateInfo] = None
        self._update_check_in_flight = False
        self._update_bridge = _UpdateCheckBridge(self)
        self._update_bridge.finished.connect(self._on_update_check_finished)

        # Ctrl+Wheel / keyboard font zoom state & debounced persistence
        self._wheel_zoom_accum = WheelZoomAccumulator()
        self._zoom_dirty = False
        self._zoom_save_timer = QTimer(self)
        self._zoom_save_timer.setSingleShot(True)
        self._zoom_save_timer.setInterval(350)
        self._zoom_save_timer.timeout.connect(self._flush_pending_zoom_save)

        self._zoom_badge_timer = QTimer(self)
        self._zoom_badge_timer.setSingleShot(True)
        self._zoom_badge_timer.setInterval(1200)
        self._zoom_badge_timer.timeout.connect(lambda: self._zoom_badge.hide())

        self._zoom_wheel_filter = CtrlWheelZoomFilter(self, self._handle_ctrl_wheel)
        self._desktop_raise_filter = _DesktopRaiseClickFilter(
            self, lambda: self._raise_desktop_temporarily(force=True)
        )
        self._desktop_temp_raised = False
        self._desktop_sink_timer = QTimer(self)
        self._desktop_sink_timer.setSingleShot(True)
        self._desktop_sink_timer.setInterval(140)
        self._desktop_sink_timer.timeout.connect(self._maybe_sink_desktop_window)
        self._desktop_raise_followup_timer = QTimer(self)
        self._desktop_raise_followup_timer.setSingleShot(True)
        self._desktop_raise_followup_timer.setInterval(35)
        self._desktop_raise_followup_timer.timeout.connect(self._on_desktop_raise_followup)
        qt_app = QApplication.instance()
        if qt_app is not None:
            qt_app.installEventFilter(self._zoom_wheel_filter)
            qt_app.installEventFilter(self._desktop_raise_filter)
            qt_app.applicationStateChanged.connect(self._on_application_state_changed)

        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setWindowIcon(app_icon(64))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(308, 340)

        self._build_ui()
        self._setup_shortcuts()
        self._restore_geometry()
        self._geo_ready = True
        self._refresh_all()

        # Display either recovery notice or one-time Wayland notice if applicable.
        if startup_notice:
            self.show_notice(startup_notice, is_wayland=False)
        elif (
            self._window_mgr.session.is_wayland
            and not self._state.settings.wayland_notice_dismissed
        ):
            self.show_notice(self._window_mgr.session.notice, is_wayland=True)

    @property
    def state(self) -> AppState:
        return self._state

    def _build_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(0)

        self._card = _SkinnedCardFrame(self)
        self._card.setObjectName("cardContainer")
        self._card.setMouseTracking(True)
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # Top header bar (draggable): pin left | centered title + subtitle | tube/menu/close right
        self._header = QFrame(self._card)
        self._header.setObjectName("headerBar")
        self._header.setFixedHeight(50)

        h_layout = QHBoxLayout(self._header)
        h_layout.setContentsMargins(10, 6, 8, 4)
        h_layout.setSpacing(4)

        self._mode_btn = self._make_header_btn()
        self._mode_btn.clicked.connect(self._on_cycle_window_mode)
        h_layout.addWidget(self._mode_btn, 0, Qt.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(1)

        self._title_label = QLabel("", self._header)
        self._title_label.setObjectName("headerTitle")
        self._title_label.setAlignment(Qt.AlignCenter)
        self._title_label.setToolTip("双击重命名当前标签，按住此处拖动窗口")
        title_col.addWidget(self._title_label)

        self._title_edit = QLineEdit(self._header)
        self._title_edit.setObjectName("headerTitleEdit")
        self._title_edit.setAlignment(Qt.AlignCenter)
        self._title_edit.hide()
        self._title_edit.returnPressed.connect(self._commit_title_edit)
        title_col.addWidget(self._title_edit)

        self._subtitle_label = QLabel("", self._header)
        self._subtitle_label.setObjectName("headerSubtitle")
        self._subtitle_label.setAlignment(Qt.AlignCenter)
        title_col.addWidget(self._subtitle_label)

        h_layout.addLayout(title_col, 1)

        self._header.installEventFilter(self)
        self._title_label.installEventFilter(self)
        self._subtitle_label.installEventFilter(self)
        self._title_edit.installEventFilter(self)

        right_controls = QHBoxLayout()
        right_controls.setContentsMargins(0, 0, 0, 0)
        right_controls.setSpacing(2)

        self._update_btn = self._make_header_btn("")
        self._update_btn.clicked.connect(self.open_update_dialog)
        self._update_btn.hide()
        right_controls.addWidget(self._update_btn)

        from noteanchor.ui.progress_tube import HeaderGlassTubePill

        self._tube_btn = HeaderGlassTubePill(self._header)
        self._tube_btn.clicked.connect(self._on_open_progress_tube)
        right_controls.addWidget(self._tube_btn)

        self._menu_btn = self._make_header_btn("更多设置与功能（搜索 / 总结 / 配色 / 液柱管）")
        self._menu_btn.clicked.connect(self._on_open_settings_menu)
        right_controls.addWidget(self._menu_btn)

        self._close_btn = self._make_header_btn("隐藏到顶部托盘 (Ctrl+H)")
        self._close_btn.setObjectName("headerCloseBtn")
        self._close_btn.clicked.connect(self.hide_to_tray)
        right_controls.addWidget(self._close_btn)

        h_layout.addLayout(right_controls, 0)
        card_layout.addWidget(self._header)

        # Inner horizontal pill tab strip (unified inside card, zero protruding seam)
        self._tab_rail = TabRail(self._card)
        self._tab_rail.tab_selected.connect(self._on_tab_selected)
        self._tab_rail.add_tab_requested.connect(self._on_add_tab)
        self._tab_rail.rename_tab_requested.connect(self._on_rename_tab_dialog)
        self._tab_rail.change_color_requested.connect(self._on_change_tab_color)
        self._tab_rail.move_tab_requested.connect(self._on_move_tab)
        self._tab_rail.tabs_reordered.connect(self._on_reorder_tabs)
        self._tab_rail.delete_tab_requested.connect(self._on_delete_tab)
        card_layout.addWidget(self._tab_rail)

        # Collapsible info/warning banner (recovery / Wayland hint)
        self._notice_bar = QFrame(self._card)
        self._notice_bar.setObjectName("noticeBanner")
        n_layout = QHBoxLayout(self._notice_bar)
        n_layout.setContentsMargins(10, 6, 6, 6)
        n_layout.setSpacing(6)

        self._notice_label = QLabel("", self._notice_bar)
        self._notice_label.setObjectName("noticeText")
        self._notice_label.setWordWrap(True)
        n_layout.addWidget(self._notice_label, 1)

        self._notice_close_btn = QToolButton(self._notice_bar)
        self._notice_close_btn.setProperty("class", "headerBtn")
        self._notice_close_btn.setFixedSize(20, 20)
        self._notice_close_btn.setCursor(Qt.PointingHandCursor)
        self._notice_close_btn.clicked.connect(self._dismiss_notice)
        n_layout.addWidget(self._notice_close_btn, 0, Qt.AlignTop)

        self._notice_bar.hide()
        card_layout.addWidget(self._notice_bar)

        # Main content stack (TodoView / NoteView)
        self._stack = QStackedWidget(self._card)

        self._todo_view = TodoView(self._stack)
        self._todo_view.item_added.connect(self._on_add_todo)
        self._todo_view.item_toggled.connect(self._on_toggle_todo)
        self._todo_view.item_edited.connect(self._on_edit_todo)
        self._todo_view.item_note_edited.connect(self._on_edit_todo_note)
        self._todo_view.item_priority_changed.connect(self._on_change_todo_priority)
        self._todo_view.item_reminder_requested.connect(self._on_configure_reminder)
        self._todo_view.item_progress_requested.connect(self._on_configure_progress)
        self._todo_view.item_progress_stepped.connect(self._on_step_progress)
        self._todo_view.item_progress_ratio_set.connect(self._on_set_progress_ratio)
        self._todo_view.item_move_day_requested.connect(self._on_move_todo_day)
        self._todo_view.item_schedule_date_requested.connect(self._on_schedule_todo_date)
        self._todo_view.item_deleted.connect(self._on_delete_todo)
        self._todo_view.items_reordered.connect(self._on_reorder_todos)
        self._todo_view.clear_completed_requested.connect(self._on_clear_completed)
        self._stack.addWidget(self._todo_view)

        self._note_view = NoteView(self._stack)
        self._note_view.content_changed.connect(self._on_note_content_changed)
        self._stack.addWidget(self._note_view)

        self._search_view = SearchView(self._stack)
        self._search_view.hit_selected.connect(self._on_search_hit_selected)
        self._search_view.closed.connect(self.close_search)
        self._stack.addWidget(self._search_view)

        card_layout.addWidget(self._stack, 1)

        # 5-second undo deletion toast bar
        self._undo_bar = QFrame(self._card)
        self._undo_bar.setObjectName("undoBar")
        u_layout = QHBoxLayout(self._undo_bar)
        u_layout.setContentsMargins(10, 6, 6, 6)
        u_layout.setSpacing(6)

        self._undo_label = QLabel("", self._undo_bar)
        self._undo_label.setObjectName("undoText")
        self._undo_label.setWordWrap(False)
        u_layout.addWidget(self._undo_label, 1)

        self._undo_btn = QPushButton("撤销", self._undo_bar)
        self._undo_btn.setObjectName("undoActionBtn")
        self._undo_btn.setCursor(Qt.PointingHandCursor)
        self._undo_btn.clicked.connect(self._on_undo_delete)
        u_layout.addWidget(self._undo_btn, 0)

        self._undo_close_btn = QToolButton(self._undo_bar)
        self._undo_close_btn.setObjectName("undoCloseBtn")
        self._undo_close_btn.setFixedSize(20, 20)
        self._undo_close_btn.setCursor(Qt.PointingHandCursor)
        self._undo_close_btn.setIcon(svg_icon("close", "#CBD5E1", 12))
        self._undo_close_btn.setIconSize(QSize(12, 12))
        self._undo_close_btn.clicked.connect(self._hide_undo_bar)
        u_layout.addWidget(self._undo_close_btn, 0)

        self._undo_bar.hide()
        card_layout.addWidget(self._undo_bar, 0)

        self._zoom_badge = QLabel("", self._card)
        self._zoom_badge.setObjectName("zoomToastBadge")
        self._zoom_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._zoom_badge.hide()

        outer.addWidget(self._card, 1)

    def _make_header_btn(self, tooltip: str = "") -> QToolButton:
        btn = QToolButton(self._header)
        btn.setProperty("class", "headerBtn")
        btn.setFixedSize(24, 24)
        btn.setCursor(Qt.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        return btn

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+H"), self, activated=self.hide_to_tray)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.focus_quick_entry)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.open_search)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self.open_summary)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self._on_toggle_note_preview)
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.step_font_size(1))
        QShortcut(QKeySequence("Ctrl++"), self, activated=lambda: self.step_font_size(1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.step_font_size(-1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.reset_font_size)

    def _on_toggle_note_preview(self) -> None:
        if not self._search_open and self._current_tab().tab_type == "note":
            self._note_view.toggle_preview_mode()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self._search_open:
            self.close_search()
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # State helpers & rendering
    # ------------------------------------------------------------------
    def _current_tab(self) -> NoteTab:
        tab = self._state.find_tab(self._state.settings.active_tab_id)
        if tab is None:
            active = self._state.active_tabs()
            tab = active[0]
            self._state.settings.active_tab_id = tab.id
        return tab

    def _save(self, *, async_io: bool = False) -> None:
        if async_io:
            self._storage.save_async(self._state)
        else:
            self._storage.save(self._state)
        self.state_mutated.emit()

    def _refresh_all(self) -> None:
        tabs = self._state.active_tabs()
        tab = self._current_tab()
        base_palette = get_palette(tab.color)

        skin_path = self._storage.resolve_skin_path(self._state.settings.skin_image)
        has_skin, detected_tone = self._card.set_skin(
            skin_path,
            tone_mode=self._state.settings.skin_tone,
            overlay=self._state.settings.skin_overlay,
        )
        palette = (
            resolve_skin_palette(
                base_palette,
                skin_tone=self._state.settings.skin_tone,
                detected_tone=detected_tone,
            )
            if has_skin
            else base_palette
        )

        self._tab_rail.set_tabs(tabs, tab.id, palette=palette)
        self._tube_btn.setVisible(self._state.settings.show_progress_tube)
        self._tube_btn.set_snapshot(
            build_progress_tube_snapshot(self._state, mode=self._progress_tube_mode),
            is_dark=palette.is_dark,
        )
        self._title_label.setText(tab.title)
        self._subtitle_label.setText(self._build_header_subtitle(tab))

        style_key = (palette.key, palette.is_dark, self._state.settings.font_size, has_skin)
        if style_key != self._last_card_style_key:
            self._card.setStyleSheet(
                build_card_stylesheet(
                    palette,
                    self._state.settings.font_size,
                    has_custom_skin=has_skin,
                )
            )
            self._todo_view.repolish_controls()
            self._update_header_metrics(self._state.settings.font_size)
            self._last_card_style_key = style_key
        if self._last_opacity != self._state.settings.opacity:
            self._last_opacity = self._state.settings.opacity
            self.setWindowOpacity(self._state.settings.opacity)

        # Header icons tinted cleanly for current light/dark palette
        icon_color = palette.muted if not palette.is_dark else "#B6C2D9"
        active_color = palette.accent

        self._update_btn.setIcon(svg_icon("update_badge", active_color, 16))
        self._update_btn.setIconSize(QSize(16, 16))
        if self._available_update is not None:
            self._update_btn.setToolTip(
                f"发现新版本 v{self._available_update.latest_version}"
                f"（当前 v{self._available_update.current_version}），点击查看更新"
            )
            self._update_btn.show()
        else:
            self._update_btn.hide()

        mode = self._window_mgr.effective_mode(self._state.settings.window_mode)
        if not self._window_mgr.supports_desktop_anchor:
            self._mode_btn.setIcon(svg_icon("pin", active_color if mode == "pinned" else icon_color, 15))
            self._mode_btn.setProperty("active", mode == "pinned")
            self._mode_btn.setToolTip(
                "Wayland 会话下贴桌面底层不可用；点击可切换常规窗 / 置顶（受系统策略限制）"
            )
        elif mode == "desktop":
            self._mode_btn.setIcon(svg_icon("anchor", active_color, 15))
            self._mode_btn.setProperty("active", False)
            self._mode_btn.setToolTip(
                "当前：贴在桌面底层（点击窗口自动浮起浏览，点别处自动沉底；点此切换为悬浮置顶）"
            )
        elif mode == "pinned":
            self._mode_btn.setIcon(svg_icon("pin", active_color, 15))
            self._mode_btn.setProperty("active", True)
            self._mode_btn.setToolTip("当前：悬浮置顶（点击切换回贴桌面底层）")
        else:
            self._mode_btn.setIcon(svg_icon("anchor", icon_color, 15))
            self._mode_btn.setProperty("active", False)
            self._mode_btn.setToolTip("当前：常规窗口（点击贴回桌面底层）")
        self._mode_btn.setIconSize(QSize(15, 15))
        self._mode_btn.style().unpolish(self._mode_btn)
        self._mode_btn.style().polish(self._mode_btn)

        self._menu_btn.setIcon(svg_icon("menu", icon_color, 15))
        self._menu_btn.setIconSize(QSize(15, 15))

        self._close_btn.setIcon(svg_icon("close", icon_color, 14))
        self._close_btn.setIconSize(QSize(14, 14))

        self._notice_close_btn.setIcon(svg_icon("close", icon_color, 12))
        self._notice_close_btn.setIconSize(QSize(12, 12))

        if self._search_open:
            self._search_view.update_state(self._state, palette)
            self._stack.setCurrentWidget(self._search_view)
        elif tab.tab_type == "todo":
            self._todo_view.render_tab(tab, palette, font_size=self._state.settings.font_size)
            self._stack.setCurrentWidget(self._todo_view)
        else:
            self._note_view.render_tab(tab, palette, self._state.settings.font_size)
            self._stack.setCurrentWidget(self._note_view)

        if self._zoom_badge.isVisible():
            self._reposition_zoom_badge()

    def refresh_external_update(self) -> None:
        """Called by scheduler / alert manager when underlying state changes."""
        self._refresh_all()

    def show_notice(self, text: str, *, is_wayland: bool = False) -> None:
        self._startup_notice_is_wayland = is_wayland
        self._notice_label.setText(text)
        self._notice_bar.show()

    def _dismiss_notice(self) -> None:
        self._notice_bar.hide()
        if self._startup_notice_is_wayland:
            self._state.settings.wayland_notice_dismissed = True
            self._save()

    # ------------------------------------------------------------------
    # Window positioning & X11/Wayland layer control
    # ------------------------------------------------------------------
    def _restore_geometry(self) -> None:
        s = self._state.settings
        self.resize(s.width, s.height)
        if not self._window_mgr.session.is_wayland:
            screen = QApplication.primaryScreen()
            x, y = s.x, s.y
            if screen:
                avail = screen.availableGeometry()
                x = max(avail.left(), min(x, avail.right() - 120))
                y = max(avail.top(), min(y, avail.bottom() - 120))
            self.move(x, y)

    def _persist_geometry(self) -> None:
        s = self._state.settings
        geo = self.geometry()
        changed = (
            s.width != geo.width()
            or s.height != geo.height()
            or (not self._window_mgr.session.is_wayland and (s.x != geo.x() or s.y != geo.y()))
        )
        if changed:
            if not self._window_mgr.session.is_wayland:
                s.x = geo.x()
                s.y = geo.y()
            s.width = geo.width()
            s.height = geo.height()
            self._storage.save(self._state)

    def _is_desktop_anchor_active(self) -> bool:
        return (
            self._window_mgr.effective_mode(self._state.settings.window_mode) == "desktop"
            and self._window_mgr.supports_desktop_anchor
        )

    def _raise_desktop_temporarily(self, *, force: bool = False) -> None:
        self._desktop_sink_timer.stop()
        if not self._is_desktop_anchor_active():
            return
        if force or not self._desktop_temp_raised:
            self._desktop_temp_raised = True
            self._window_mgr.set_desktop_raised(self, True)
            self._desktop_raise_followup_timer.start(35)

    def _on_desktop_raise_followup(self) -> None:
        if self._desktop_temp_raised and self._is_desktop_anchor_active() and self.isVisible():
            self._window_mgr.raise_window_x11(self)

    def _schedule_desktop_sink(self) -> None:
        if self._desktop_temp_raised and self._is_desktop_anchor_active():
            self._desktop_sink_timer.start()

    def _maybe_sink_desktop_window(self) -> None:
        if not self._desktop_temp_raised or self._force_quit or not self.isVisible():
            return
        if not self._is_desktop_anchor_active():
            self._desktop_raise_followup_timer.stop()
            self._desktop_temp_raised = False
            return
        qt_app = QApplication.instance()
        if qt_app is not None and (
            qt_app.activeWindow() is not None
            or qt_app.activePopupWidget() is not None
            or qt_app.activeModalWidget() is not None
        ):
            return
        self._desktop_raise_followup_timer.stop()
        self._desktop_temp_raised = False
        self._window_mgr.set_desktop_raised(self, False)

    def _on_application_state_changed(self, app_state) -> None:
        if app_state == Qt.ApplicationInactive:
            self._schedule_desktop_sink()

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.WindowActivate:
            self._raise_desktop_temporarily()
        elif event.type() == QEvent.WindowDeactivate:
            self._schedule_desktop_sink()
        super().changeEvent(event)

    def apply_window_mode(self, mode: Optional[str] = None, *, persist: bool = True) -> None:
        self._desktop_sink_timer.stop()
        self._desktop_raise_followup_timer.stop()
        self._desktop_temp_raised = False
        requested = mode if mode is not None else self._state.settings.window_mode
        effective = self._window_mgr.effective_mode(requested)
        self._state.settings.window_mode = effective
        if self.isVisible():
            self._window_mgr.apply(self, effective)
        self._refresh_all()
        if persist:
            self._save()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(
            60,
            lambda: (
                self._window_mgr.apply(self, self._state.settings.window_mode)
                if not self._desktop_temp_raised and not self._force_quit and self.isVisible()
                else None
            ),
        )

    def show_and_focus(self) -> None:
        if not self.isVisible():
            self.show()
            self._restore_geometry()
        if self._is_desktop_anchor_active():
            self._raise_desktop_temporarily()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self) -> None:
        """Flush pending note/zoom/geometry state and hide window to system tray."""
        self._desktop_sink_timer.stop()
        self._desktop_raise_followup_timer.stop()
        self._desktop_temp_raised = False
        self._note_view.flush_pending()
        self._flush_pending_zoom_save()
        self._persist_geometry()
        self._storage.flush()
        self.hide()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            if self._is_desktop_anchor_active() and not self._desktop_temp_raised:
                self._raise_desktop_temporarily()
                self.raise_()
                self.activateWindow()
            else:
                self.hide_to_tray()
        else:
            self.show()
            self._restore_geometry()
            QTimer.singleShot(
                60,
                lambda: (
                    self._window_mgr.apply(self, self._state.settings.window_mode)
                    if not self._desktop_temp_raised and not self._force_quit and self.isVisible()
                    else None
                ),
            )
            self.raise_()
            self.activateWindow()

    def focus_quick_entry(self) -> None:
        self.show_and_focus()
        tab = self._current_tab()
        if tab.tab_type != "todo":
            todo_tab = next((t for t in self._state.active_tabs() if t.tab_type == "todo"), None)
            if todo_tab is not None:
                self._on_tab_selected(todo_tab.id)
                tab = todo_tab
        if tab.tab_type == "todo":
            self._todo_view.focus_input()
        else:
            self._note_view.focus_editor()

    # ------------------------------------------------------------------
    # Tab actions
    # ------------------------------------------------------------------
    def _on_tab_selected(self, tab_id: str) -> None:
        self._note_view.flush_pending()
        if self._state.find_tab(tab_id) is None:
            return
        self._search_open = False
        self._state.settings.active_tab_id = tab_id
        self._save()
        self._refresh_all()

    def _on_reorder_tabs(self, ordered_ids: list) -> None:
        if self._state.reorder_active_tabs(ordered_ids):
            self._save()
            self._refresh_all()

    def open_search(self, filter_mode: str = "all", *, bring_to_front: bool = False) -> None:
        self._note_view.flush_pending()
        if bring_to_front or not self.isVisible():
            self.show_and_focus()
        self._search_open = True
        palette = get_palette(self._current_tab().color)
        self._search_view.open_with(
            self._state,
            palette,
            filter_mode=filter_mode,
            clear_query=False,
        )
        self._refresh_all()

    def toggle_search(self) -> None:
        if self._search_open:
            self.close_search()
        else:
            self.open_search("all")

    def close_search(self) -> None:
        if not self._search_open:
            return
        self._search_open = False
        self._refresh_all()

    def open_summary(self) -> None:
        """Lazy-open the standalone daily/weekly summary dialog."""
        self._note_view.flush_pending()
        if self._summary_dialog is not None:
            try:
                self._summary_dialog.raise_()
                self._summary_dialog.activateWindow()
                return
            except RuntimeError:
                self._summary_dialog = None

        from noteanchor.ui.summary_dialog import SummaryDialog

        cur_tab = self._current_tab()
        cur_todo_id = cur_tab.id if cur_tab.tab_type == "todo" else None
        cur_todo_title = cur_tab.title if cur_tab.tab_type == "todo" else ""
        dlg = SummaryDialog(
            get_state=lambda: self._state,
            save_state=self._save,
            current_tab_id=cur_todo_id,
            current_tab_title=cur_todo_title,
            on_font_size_changed=self._on_summary_font_size_changed,
            parent=None,
        )
        dlg.destroyed.connect(lambda: setattr(self, "_summary_dialog", None))
        self._summary_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_escape_pressed(self) -> None:
        if self._search_open:
            self.close_search()

    def _on_search_hit_selected(self, tab_id: str, _item_id: str) -> None:
        self._search_open = False
        if self._state.find_tab(tab_id) is not None:
            self._state.settings.active_tab_id = tab_id
            self._save()
        self._refresh_all()
        tab = self._current_tab()
        if tab.tab_type == "todo":
            self._todo_view.focus_input()
        else:
            self._note_view.focus_editor()

    def _on_add_tab(self, tab_type: str) -> None:
        self._note_view.flush_pending()
        active_tabs = self._state.active_tabs()
        next_color = PALETTE_ORDER[len(active_tabs) % (len(PALETTE_ORDER) - 1)]
        default_title = "待办清单" if tab_type == "todo" else "随手便签"
        count = sum(1 for t in active_tabs if t.tab_type == tab_type) + 1
        title = f"{default_title} {count}" if count > 1 else default_title
        ts = now_iso()
        new_tab = NoteTab(
            title=title,
            tab_type=tab_type,
            color=next_color,
            created_at=ts,
            updated_at=ts,
        )
        self._state.tabs.append(new_tab)
        self._state.settings.active_tab_id = new_tab.id
        self._save()
        self._refresh_all()
        if tab_type == "todo":
            self._todo_view.focus_input()
        else:
            self._note_view.focus_editor()

    def _start_title_edit(self) -> None:
        tab = self._current_tab()
        self._title_label.hide()
        self._title_edit.setText(tab.title)
        self._title_edit.show()
        self._title_edit.setFocus()
        self._title_edit.selectAll()

    def _commit_title_edit(self) -> None:
        if not self._title_edit.isVisible():
            return
        new_title = self._title_edit.text().strip()
        self._title_edit.hide()
        self._title_label.show()
        tab = self._current_tab()
        if new_title and new_title != tab.title:
            tab.title = new_title
            tab.updated_at = now_iso()
            self._state.update_logged_tab_title(tab.id, new_title)
            self._save()
            self._refresh_all()

    def _on_rename_tab_dialog(self, tab_id: str) -> None:
        tab = self._state.find_tab(tab_id)
        if not tab:
            return
        new_title, ok = QInputDialog.getText(
            self, "重命名标签页", "请输入新的标签名称：", text=tab.title
        )
        if ok and new_title.strip():
            tab.title = new_title.strip()
            tab.updated_at = now_iso()
            self._state.update_logged_tab_title(tab.id, tab.title)
            self._save()
            self._refresh_all()

    def _on_change_tab_color(self, tab_id: str, color_key: str) -> None:
        tab = self._state.find_tab(tab_id)
        if not tab or color_key not in PALETTES:
            return
        tab.color = color_key
        tab.updated_at = now_iso()
        self._save()
        self._refresh_all()

    def _on_move_tab(self, tab_id: str, delta: int) -> None:
        active = self._state.active_tabs()
        idx = next((i for i, t in enumerate(active) if t.id == tab_id), -1)
        target = idx + delta
        if idx < 0 or not (0 <= target < len(active)):
            return
        full_a = self._state.tabs.index(active[idx])
        full_b = self._state.tabs.index(active[target])
        self._state.tabs[full_a], self._state.tabs[full_b] = (
            self._state.tabs[full_b],
            self._state.tabs[full_a],
        )
        self._save()
        self._refresh_all()

    def _on_delete_tab(self, tab_id: str) -> None:
        active = self._state.active_tabs()
        if len(active) <= 1:
            return
        tab = self._state.find_tab(tab_id)
        if not tab:
            return
        reply = QMessageBox.question(
            self,
            "确认删除标签页",
            f"确定要删除标签页「{tab.title}」及其全部内容吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        tab.deleted_at = now_iso()
        tab.updated_at = tab.deleted_at
        remaining = self._state.active_tabs()
        if self._state.settings.active_tab_id == tab_id and remaining:
            self._state.settings.active_tab_id = remaining[0].id
        self._save()
        self._refresh_all()

    # ------------------------------------------------------------------
    # Todo & Note content actions
    # ------------------------------------------------------------------
    @staticmethod
    def _tomorrow_ymd() -> str:
        return (local_now() + timedelta(days=1)).strftime("%Y-%m-%d")

    def _on_add_todo(
        self,
        text: str,
        scheduled_date: Optional[str] = None,
        priority: str = "normal",
        *,
        is_tomorrow: bool = False,
    ) -> None:
        tab = self._current_tab()
        if tab.tab_type != "todo":
            return
        ts = now_iso()
        if isinstance(scheduled_date, bool):
            scheduled = self._tomorrow_ymd() if scheduled_date else None
        elif scheduled_date:
            today = today_local_str()
            scheduled = scheduled_date if scheduled_date > today else None
        else:
            scheduled = self._tomorrow_ymd() if is_tomorrow else None
        prio = priority if priority in VALID_PRIORITIES else "normal"
        tab.items.append(
            TodoItem(
                text=text,
                priority=prio,
                scheduled_date=scheduled,
                created_at=ts,
                updated_at=ts,
            )
        )
        tab.updated_at = ts
        self._refresh_all()
        self._save(async_io=True)

    def _on_change_todo_priority(self, item_id: str, priority: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        prio = priority if priority in VALID_PRIORITIES else "normal"
        if item.priority == prio:
            return
        ts = now_iso()
        item.priority = prio
        item.updated_at = ts
        tab.updated_at = ts
        self._refresh_all()
        self._save(async_io=True)

    def _on_move_todo_day(self, item_id: str, to_tomorrow: bool) -> None:
        self._on_schedule_todo_date(item_id, self._tomorrow_ymd() if to_tomorrow else None)

    def _on_schedule_todo_date(self, item_id: str, scheduled_date: Optional[str]) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        ts = now_iso()
        today = today_local_str()
        item.scheduled_date = (
            scheduled_date if (scheduled_date and scheduled_date > today) else None
        )
        item.updated_at = ts
        tab.updated_at = ts
        self._save()
        self._refresh_all()

    def _on_reorder_todos(self, ordered_ids: list) -> None:
        tab = self._current_tab()
        if tab.tab_type != "todo":
            return
        if tab.reorder_active_items(ordered_ids):
            self._refresh_all()
            self._save(async_io=True)

    def _on_toggle_todo(self, item_id: str, completed: bool) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        ts = now_iso()
        item.completed = completed
        item.completed_at = ts if completed else None
        if completed:
            item.reminder.snooze_until = None
            item.scheduled_date = None
            if item.progress.enabled:
                item.progress.current = item.progress.normalized_target()
                item.progress.last_updated_date = today_local_str()
            self._state.record_completion(tab, item)
        else:
            self._state.unrecord_completion(item.id)
            if item.progress.enabled and item.progress.is_complete():
                item.progress.current = max(
                    0, item.progress.normalized_target() - item.progress.step_delta()
                )
                item.progress.last_updated_date = today_local_str()
                self._state.record_progress_update(tab, item)
        item.updated_at = ts
        tab.updated_at = ts
        self._refresh_all()
        self._save(async_io=True)

    def _apply_progress_update(
        self, tab: NoteTab, item: TodoItem, new_progress: ProgressConfig
    ) -> None:
        ts = now_iso()
        item.progress = new_progress
        if new_progress.enabled:
            self._state.record_progress_update(tab, item)
            if new_progress.is_complete() and not item.completed:
                item.completed = True
                item.completed_at = ts
                item.reminder.snooze_until = None
                item.scheduled_date = None
                self._state.record_completion(tab, item)
            elif not new_progress.is_complete() and item.completed:
                item.completed = False
                item.completed_at = None
                self._state.unrecord_completion(item.id)
        item.updated_at = ts
        tab.updated_at = ts
        self._refresh_all()
        self._save(async_io=True)

    def _on_configure_progress(self, item_id: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        from noteanchor.ui.progress_dialog import ProgressDialog

        dlg = ProgressDialog(item.text, item.progress, self)
        if dlg.exec_() == dlg.Accepted and dlg.result_config() is not None:
            self._apply_progress_update(tab, item, dlg.result_config())

    def _on_step_progress(self, item_id: str, direction: int) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item or not item.progress.enabled:
            return
        p = item.progress
        target = p.normalized_target()
        next_val = max(0, min(target, p.normalized_current() + direction * p.step_delta()))
        if next_val == p.normalized_current():
            return
        updated = ProgressConfig(
            enabled=True,
            mode=p.mode,
            current=next_val,
            target=target,
            unit=p.unit,
            last_updated_date=today_local_str(),
        )
        self._apply_progress_update(tab, item, updated)

    def _on_set_progress_ratio(self, item_id: str, ratio: float) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item or not item.progress.enabled:
            return
        p = item.progress
        target = p.normalized_target()
        if p.mode == "percent":
            next_val = max(0, min(100, int(round(ratio * 20)) * 5))
        else:
            next_val = max(0, min(target, int(round(ratio * target))))
        if next_val == p.normalized_current():
            return
        updated = ProgressConfig(
            enabled=True,
            mode=p.mode,
            current=next_val,
            target=target,
            unit=p.unit,
            last_updated_date=today_local_str(),
        )
        self._apply_progress_update(tab, item, updated)

    def _on_edit_todo(self, item_id: str, new_text: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        ts = now_iso()
        item.text = new_text
        item.updated_at = ts
        tab.updated_at = ts
        self._state.update_logged_item_text(item.id, new_text)
        self._refresh_all()
        self._save(async_io=True)

    def _on_edit_todo_note(self, item_id: str, new_note: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        cleaned = new_note.strip()
        if cleaned == item.note.strip():
            return
        ts = now_iso()
        item.note = cleaned
        item.updated_at = ts
        tab.updated_at = ts
        self._state.update_logged_item_note(item.id, cleaned)
        self._refresh_all()
        self._save(async_io=True)

    def _on_configure_reminder(self, item_id: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        dlg = ReminderDialog(
            item.text, item.reminder, self, default_date_ymd=item.scheduled_date
        )
        if dlg.exec_() == dlg.Accepted and dlg.result_config() is not None:
            item.reminder = dlg.result_config()
            ts = now_iso()
            item.updated_at = ts
            tab.updated_at = ts
            self._save()
            self._refresh_all()

    def _on_delete_todo(self, item_id: str) -> None:
        tab = self._current_tab()
        item = self._state.find_item(tab.id, item_id)
        if not item:
            return
        deleted_text = item.text.strip()
        ts = now_iso()
        item.deleted_at = ts
        item.updated_at = ts
        tab.updated_at = ts
        self._refresh_all()
        self._save(async_io=True)
        short = (deleted_text[:12] + "…") if len(deleted_text) > 13 else deleted_text
        label = f"已删除「{short}」" if short else "已删除 1 条任务"
        self._show_undo_bar(tab.id, [item.id], label)

    def _on_clear_completed(self) -> None:
        tab = self._current_tab()
        ts = now_iso()
        deleted_ids: List[str] = []
        for item in tab.active_items():
            if item.completed and not item.reminder.is_recurring():
                item.deleted_at = ts
                item.updated_at = ts
                deleted_ids.append(item.id)
        if deleted_ids:
            tab.updated_at = ts
            self._refresh_all()
            self._save(async_io=True)
            self._show_undo_bar(tab.id, deleted_ids, f"已清理 {len(deleted_ids)} 项已完成任务")

    def _show_undo_bar(self, tab_id: str, item_ids: List[str], message: str) -> None:
        self._pending_undo_tab_id = tab_id
        self._pending_undo_item_ids = list(item_ids)
        self._undo_label.setText(message)
        self._undo_bar.show()
        self._undo_timer.start(5000)

    def _hide_undo_bar(self) -> None:
        self._undo_timer.stop()
        self._pending_undo_tab_id = None
        self._pending_undo_item_ids = []
        self._undo_bar.hide()

    def _on_undo_delete(self) -> None:
        tab_id = self._pending_undo_tab_id
        item_ids = list(self._pending_undo_item_ids)
        self._hide_undo_bar()
        if not tab_id or not item_ids:
            return
        tab = self._state.find_tab(tab_id)
        if tab is None:
            return
        if tab.restore_items(item_ids) > 0:
            self._state.settings.active_tab_id = tab.id
            self._refresh_all()
            self._save(async_io=True)

    def _on_note_content_changed(self, content: str) -> None:
        tab = self._current_tab()
        if tab.tab_type != "note":
            return
        tab.content = content
        tab.updated_at = now_iso()
        self._save()

    # ------------------------------------------------------------------
    # Toolbar & settings controls
    # ------------------------------------------------------------------
    def _on_cycle_window_mode(self) -> None:
        current = self._window_mgr.effective_mode(self._state.settings.window_mode)
        if not self._window_mgr.supports_desktop_anchor:
            self.show_notice(self._window_mgr.session.notice, is_wayland=True)
            next_mode = "pinned" if current != "pinned" else "normal"
            self.apply_window_mode(next_mode)
            return
        next_mode = "pinned" if current == "desktop" else "desktop"
        self.apply_window_mode(next_mode)

    def _on_toggle_lock(self) -> None:
        self._state.settings.locked = not self._state.settings.locked
        self._save()
        self._refresh_all()

    def _build_header_subtitle(self, tab: NoteTab) -> str:
        if tab.tab_type != "todo":
            return "Markdown 笔记 · Ctrl+E 预览"
        today_str = today_local_str()
        items = tab.active_items()
        today_items = [it for it in items if not it.is_scheduled_future(today_str)]
        done = sum(1 for it in today_items if it.completed)
        total = len(today_items)
        if total == 0:
            return "暂无待办，回车快速添加"
        parts = [f"{done}/{total} 已完成"]
        urgent = sum(1 for it in today_items if not it.completed and it.priority == "urgent")
        important = sum(
            1 for it in today_items if not it.completed and it.priority == "important"
        )
        if urgent:
            parts.append(f"{urgent} 项紧急")
        if important:
            parts.append(f"{important} 项重要")
        return " · ".join(parts)

    def progress_tube_widget(self):
        return self._tube_btn

    def set_show_progress_tube(self, enabled: bool) -> None:
        self._state.settings.show_progress_tube = bool(enabled)
        self._tube_btn.setVisible(self._state.settings.show_progress_tube)
        if self._state.settings.show_progress_tube:
            palette = self._active_palette()
            self._tube_btn.set_snapshot(
                build_progress_tube_snapshot(self._state, mode=self._progress_tube_mode),
                is_dark=palette.is_dark,
            )
        self._save(async_io=True)

    def _on_progress_tube_mode_changed(self, mode: str) -> None:
        self._progress_tube_mode = "7d" if mode == "7d" else "today"
        palette = self._active_palette()
        self._tube_btn.set_snapshot(
            build_progress_tube_snapshot(self._state, mode=self._progress_tube_mode),
            is_dark=palette.is_dark,
        )

    def _active_palette(self):
        tab = self._current_tab()
        base_palette = get_palette(tab.color)
        skin_path = self._storage.resolve_skin_path(self._state.settings.skin_image)
        if not skin_path:
            return base_palette
        has_skin, detected_tone = self._card.set_skin(
            skin_path,
            tone_mode=self._state.settings.skin_tone,
            overlay=self._state.settings.skin_overlay,
        )
        return (
            resolve_skin_palette(
                base_palette,
                skin_tone=self._state.settings.skin_tone,
                detected_tone=detected_tone,
            )
            if has_skin
            else base_palette
        )

    def _on_open_progress_tube(self) -> None:
        from noteanchor.ui.progress_tube import GlassTubePopup

        popup = GlassTubePopup(
            lambda mode: build_progress_tube_snapshot(self._state, mode=mode),
            initial_mode=self._progress_tube_mode,
            palette=self._active_palette(),
            parent=self,
        )
        popup.mode_changed.connect(self._on_progress_tube_mode_changed)
        popup.tab_jump_requested.connect(self._on_tab_selected)
        anchor = self._tube_btn if self._tube_btn.isVisible() else self._menu_btn
        popup.popup_near(anchor)

    def _on_open_color_picker(self) -> None:
        tab = self._current_tab()
        has_skin = self._storage.resolve_skin_path(self._state.settings.skin_image) is not None
        popup = ColorSwatchPopup(
            tab.color,
            self,
            has_skin=has_skin,
            skin_tone=self._state.settings.skin_tone,
            skin_overlay=self._state.settings.skin_overlay,
        )
        popup.color_picked.connect(lambda c: self._on_change_tab_color(tab.id, c))
        popup.apply_color_all_requested.connect(self._on_apply_color_all_tabs)
        popup.pick_skin_requested.connect(lambda: QTimer.singleShot(0, self.pick_skin_dialog))
        popup.clear_skin_requested.connect(self.clear_skin_image)
        popup.skin_tone_changed.connect(self._on_skin_tone_changed)
        popup.skin_overlay_changed.connect(self._on_skin_overlay_preview)
        popup.skin_overlay_committed.connect(self._on_skin_overlay_commit)
        popup.adjustSize()
        pos = self._menu_btn.mapToGlobal(
            QPoint(self._menu_btn.width() - popup.width(), self._menu_btn.height() + 4)
        )
        screen = QApplication.screenAt(self._menu_btn.mapToGlobal(QPoint(0, 0)))
        if screen is not None:
            avail = screen.availableGeometry()
            pos.setX(max(avail.left() + 8, min(pos.x(), avail.right() - popup.width() - 8)))
            pos.setY(max(avail.top() + 8, min(pos.y(), avail.bottom() - popup.height() - 8)))
        popup.move(pos)
        popup.show()

    def _on_apply_color_all_tabs(self, color_key: str) -> None:
        if color_key not in PALETTES:
            return
        ts = now_iso()
        changed = False
        for t in self._state.active_tabs():
            if t.color != color_key:
                t.color = color_key
                t.updated_at = ts
                changed = True
        if changed:
            self._save()
            self._refresh_all()

    def pick_skin_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择自定义背景图片",
            str(Path.home()),
            "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not path:
            return
        self.apply_skin_from_file(Path(path))

    def apply_skin_from_file(self, src_path: Path) -> bool:
        try:
            filename, _detected = import_skin_image(src_path, self._storage.ensure_skins_dir())
        except Exception as exc:
            QMessageBox.warning(self, "无法应用图片皮肤", str(exc))
            return False
        self._state.settings.skin_image = filename
        self._storage.prune_unused_skins(filename)
        self._save()
        self._refresh_all()
        self.show_notice("已应用自定义图片皮肤（点击顶栏调色板可调节文字明暗与遮罩浓度）。")
        return True

    def clear_skin_image(self) -> None:
        self._state.settings.skin_image = None
        self._storage.prune_unused_skins(None)
        self._save()
        self._refresh_all()

    def _on_skin_tone_changed(self, tone: str) -> None:
        if tone not in VALID_SKIN_TONES:
            return
        self._state.settings.skin_tone = tone
        self._save()
        self._refresh_all()

    def _on_skin_overlay_preview(self, overlay: float) -> None:
        self._state.settings.skin_overlay = max(MIN_SKIN_OVERLAY, min(MAX_SKIN_OVERLAY, overlay))
        self._refresh_all()

    def _on_skin_overlay_commit(self, overlay: float) -> None:
        self._state.settings.skin_overlay = max(MIN_SKIN_OVERLAY, min(MAX_SKIN_OVERLAY, overlay))
        self._save()
        self._refresh_all()

    def _on_open_settings_menu(self) -> None:
        menu = QMenu(self)

        act_search = menu.addAction(svg_icon("search", "#4F7DF3", 15), "快速搜索 / 提醒汇总 (Ctrl+F)")
        act_search.triggered.connect(self.toggle_search)
        act_summary = menu.addAction(svg_icon("summary", "#4F7DF3", 15), "每日 / 每周总结 (Ctrl+D)")
        act_summary.triggered.connect(self.open_summary)
        act_palette = menu.addAction(svg_icon("palette", "#4F7DF3", 15), "更换配色与图片皮肤...")
        act_palette.triggered.connect(lambda: QTimer.singleShot(0, self._on_open_color_picker))
        menu.addSeparator()

        tube_act = QAction("显示玻璃液柱管", menu, checkable=True)
        tube_act.setChecked(self._state.settings.show_progress_tube)
        tube_act.toggled.connect(self.set_show_progress_tube)
        menu.addAction(tube_act)

        lock_act = QAction("锁定窗口位置", menu, checkable=True)
        lock_act.setChecked(self._state.settings.locked)
        lock_act.toggled.connect(lambda _c: self._on_toggle_lock())
        menu.addAction(lock_act)
        menu.addSeparator()

        # Opacity slider embedded in menu
        op_widget = QWidget(menu)
        op_layout = QHBoxLayout(op_widget)
        op_layout.setContentsMargins(12, 6, 12, 6)
        op_layout.setSpacing(8)
        op_layout.addWidget(QLabel("透明度", op_widget))
        slider = QSlider(Qt.Horizontal, op_widget)
        slider.setRange(55, 100)
        slider.setValue(int(round(self._state.settings.opacity * 100)))
        slider.setFixedWidth(110)
        val_lbl = QLabel(f"{slider.value()}%", op_widget)
        val_lbl.setFixedWidth(34)

        def _on_opacity_change(v: int) -> None:
            val_lbl.setText(f"{v}%")
            self._state.settings.opacity = round(v / 100.0, 2)
            self.setWindowOpacity(self._state.settings.opacity)

        slider.valueChanged.connect(_on_opacity_change)
        slider.sliderReleased.connect(self._save)
        op_layout.addWidget(slider)
        op_layout.addWidget(val_lbl)

        op_action = QWidgetAction(menu)
        op_action.setDefaultWidget(op_widget)
        menu.addAction(op_action)

        # Font size submenu
        cur_font = self._state.settings.font_size
        font_menu = menu.addMenu(f"字体大小（{cur_font}px）")
        preset_sizes = sorted(
            {10, 11, 12, DEFAULT_FONT_SIZE, 14, 15, 16, 18, 20, 22, MAX_FONT_SIZE, cur_font}
        )
        for sz in preset_sizes:
            label = f"{sz}px（默认）" if sz == DEFAULT_FONT_SIZE else f"{sz}px"
            act = QAction(label, font_menu, checkable=True)
            act.setChecked(cur_font == sz)
            act.triggered.connect(lambda _c=False, s=sz: self._set_font_size(s))
            font_menu.addAction(act)
        font_menu.addSeparator()
        act_zoom_in = font_menu.addAction("放大字号 (Ctrl+滚轮 / Ctrl++)")
        act_zoom_in.triggered.connect(lambda: self.step_font_size(1))
        act_zoom_out = font_menu.addAction("缩小字号 (Ctrl+滚轮 / Ctrl+-)")
        act_zoom_out.triggered.connect(lambda: self.step_font_size(-1))
        act_zoom_reset = font_menu.addAction(f"恢复默认 {DEFAULT_FONT_SIZE}px (Ctrl+0)")
        act_zoom_reset.triggered.connect(self.reset_font_size)

        menu.addSeparator()

        desktop_act = QAction(
            "贴在桌面底层"
            if self._window_mgr.supports_desktop_anchor
            else "贴在桌面底层（Wayland 不可用）",
            menu,
            checkable=True,
        )
        desktop_act.setEnabled(self._window_mgr.supports_desktop_anchor)
        desktop_act.setChecked(
            self._state.settings.window_mode == "desktop"
            and self._window_mgr.supports_desktop_anchor
        )
        desktop_act.triggered.connect(lambda: self.apply_window_mode("desktop"))
        menu.addAction(desktop_act)

        pinned_act = QAction("悬浮置顶", menu, checkable=True)
        pinned_act.setChecked(self._state.settings.window_mode == "pinned")
        pinned_act.triggered.connect(lambda: self.apply_window_mode("pinned"))
        menu.addAction(pinned_act)

        normal_act = QAction("常规窗口", menu, checkable=True)
        normal_act.setChecked(
            self._window_mgr.effective_mode(self._state.settings.window_mode) == "normal"
        )
        normal_act.triggered.connect(lambda: self.apply_window_mode("normal"))
        menu.addAction(normal_act)

        menu.addSeparator()

        autostart_act = QAction("开机自动启动", menu, checkable=True)
        autostart_act.setChecked(is_autostart_enabled())
        autostart_act.toggled.connect(self.set_autostart)
        menu.addAction(autostart_act)

        sound_act = QAction("提醒轻提示音", menu, checkable=True)
        sound_act.setChecked(self._state.settings.sound_enabled)
        sound_act.toggled.connect(self.set_sound_enabled)
        menu.addAction(sound_act)

        menu.addSeparator()

        act_skin = menu.addAction(svg_icon("palette", "#4F7DF3", 15), "自定义图片皮肤...")
        act_skin.triggered.connect(lambda: QTimer.singleShot(0, self.pick_skin_dialog))
        if self._storage.resolve_skin_path(self._state.settings.skin_image) is not None:
            act_clear_skin = menu.addAction("恢复纯色皮肤")
            act_clear_skin.triggered.connect(self.clear_skin_image)

        menu.addSeparator()

        if self._available_update is not None:
            act_update = menu.addAction(
                svg_icon("update_badge", "#4F7DF3", 15),
                f"发现新版本 v{self._available_update.latest_version}...",
            )
            act_update.triggered.connect(self.open_update_dialog)
        else:
            act_update = menu.addAction(
                svg_icon("update", "#475569", 15),
                f"检查更新（当前 v{__version__}）...",
            )
            act_update.triggered.connect(lambda: self.check_for_updates(manual=True))

        auto_upd_act = QAction("自动检查更新（每 24 小时）", menu, checkable=True)
        auto_upd_act.setChecked(self._state.settings.auto_check_updates)
        auto_upd_act.toggled.connect(self.set_auto_check_updates)
        menu.addAction(auto_upd_act)

        menu.addSeparator()

        act_export = menu.addAction("导出 JSON 备份...")
        act_export.triggered.connect(self.export_backup_dialog)
        act_import = menu.addAction("导入 JSON 备份...")
        act_import.triggered.connect(self.import_backup_dialog)

        menu.addSeparator()

        act_hide = menu.addAction("隐藏到顶部托盘 (Ctrl+H)")
        act_hide.triggered.connect(self.hide_to_tray)
        act_quit = menu.addAction(f"退出 {APP_DISPLAY_NAME}")
        act_quit.triggered.connect(self.quit_requested.emit)

        menu.exec_(self._menu_btn.mapToGlobal(QPoint(0, self._menu_btn.height() + 4)))
        # Ensure opacity changes made via keyboard/click are persisted
        self._storage.save(self._state)

    def _update_header_metrics(self, font_size: int) -> None:
        header_font = min(18, font_size + 1)
        self._header.setFixedHeight(max(50, header_font + 34))

    def _reposition_zoom_badge(self) -> None:
        if not self._zoom_badge.isVisible():
            return
        self._zoom_badge.adjustSize()
        x = max(8, self._card.width() - self._zoom_badge.width() - 10)
        y = self._header.height() + 8
        self._zoom_badge.move(x, y)
        self._zoom_badge.raise_()

    def _show_zoom_badge(self, font_size: int) -> None:
        self._zoom_badge.setText(format_zoom_label(font_size))
        self._zoom_badge.adjustSize()
        self._zoom_badge.show()
        self._reposition_zoom_badge()
        self._zoom_badge_timer.start()

    def _apply_font_size_ui(self) -> None:
        font_size = self._state.settings.font_size
        base_palette = get_palette(self._current_tab().color)
        skin_path = self._storage.resolve_skin_path(self._state.settings.skin_image)
        has_skin, detected_tone = self._card.set_skin(
            skin_path,
            tone_mode=self._state.settings.skin_tone,
            overlay=self._state.settings.skin_overlay,
        )
        palette = (
            resolve_skin_palette(
                base_palette,
                skin_tone=self._state.settings.skin_tone,
                detected_tone=detected_tone,
            )
            if has_skin
            else base_palette
        )
        self._card.setStyleSheet(
            build_card_stylesheet(palette, font_size, has_custom_skin=has_skin)
        )
        self._todo_view.repolish_controls()
        self._update_header_metrics(font_size)
        self._last_card_style_key = (palette.key, palette.is_dark, font_size, has_skin)
        self._todo_view.set_font_size(font_size)
        self._note_view.set_font_size(font_size)
        if self._zoom_badge.isVisible():
            self._reposition_zoom_badge()
        if self._summary_dialog is not None:
            try:
                self._summary_dialog.set_font_size(font_size, notify=False)
            except RuntimeError:
                self._summary_dialog = None

    def _flush_pending_zoom_save(self) -> None:
        self._zoom_save_timer.stop()
        if self._zoom_dirty:
            self._zoom_dirty = False
            self._save()

    def set_font_size(
        self,
        size: int,
        *,
        show_indicator: bool = False,
        immediate_save: bool = True,
    ) -> bool:
        clamped = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(size)))
        changed = clamped != self._state.settings.font_size
        if changed:
            self._state.settings.font_size = clamped
            self._apply_font_size_ui()
            if immediate_save:
                self._zoom_save_timer.stop()
                self._zoom_dirty = False
                self._save()
            else:
                self._zoom_dirty = True
                self._zoom_save_timer.start()
        elif immediate_save and self._zoom_dirty:
            self._flush_pending_zoom_save()
        if show_indicator:
            self._show_zoom_badge(clamped)
        return changed

    def step_font_size(self, delta: int) -> bool:
        return self.set_font_size(
            self._state.settings.font_size + int(delta),
            show_indicator=True,
            immediate_save=False,
        )

    def reset_font_size(self) -> bool:
        return self.set_font_size(
            DEFAULT_FONT_SIZE,
            show_indicator=True,
            immediate_save=True,
        )

    def _on_summary_font_size_changed(self, size: int) -> None:
        self.set_font_size(size, show_indicator=False, immediate_save=False)

    def _handle_ctrl_wheel(self, event) -> bool:
        if not (event.modifiers() & Qt.ControlModifier):
            return False
        steps = self._wheel_zoom_accum.feed(event)
        if steps != 0:
            self.step_font_size(steps)
        else:
            raw_delta = event.angleDelta().y() or event.pixelDelta().y()
            cur = self._state.settings.font_size
            if (raw_delta > 0 and cur >= MAX_FONT_SIZE) or (raw_delta < 0 and cur <= MIN_FONT_SIZE):
                self._show_zoom_badge(cur)
        event.accept()
        return True

    def _set_font_size(self, size: int) -> None:
        self.set_font_size(size, show_indicator=True, immediate_save=True)

    def set_autostart(self, enabled: bool) -> None:
        set_autostart_enabled(enabled)
        self.state_mutated.emit()

    def set_sound_enabled(self, enabled: bool) -> None:
        self._state.settings.sound_enabled = enabled
        self._save()

    def set_auto_check_updates(self, enabled: bool) -> None:
        self._state.settings.auto_check_updates = enabled
        self._save()

    # ------------------------------------------------------------------
    # Lightweight GitHub Releases update notification (zero polling)
    # ------------------------------------------------------------------
    def schedule_auto_update_check(self, delay_ms: int = 15_000) -> None:
        """Schedule a single deferred background check after startup (if throttle elapsed)."""
        QTimer.singleShot(max(0, int(delay_ms)), self._maybe_auto_check_updates)

    def _maybe_auto_check_updates(self) -> None:
        if self._force_quit:
            return
        from noteanchor.updater import should_auto_check

        if should_auto_check(
            self._state.settings.auto_check_updates,
            self._state.settings.last_update_check_at,
        ):
            self.check_for_updates(manual=False)

    def check_for_updates(self, *, manual: bool = True) -> None:
        if self._update_check_in_flight:
            return
        self._update_check_in_flight = True

        def _worker() -> None:
            from noteanchor.updater import fetch_latest_release

            info, err = fetch_latest_release(__version__, timeout=5.0)
            self._update_bridge.finished.emit(info, err, manual)

        threading.Thread(target=_worker, name="noteanchor-update-check", daemon=True).start()

    def _on_update_check_finished(
        self,
        info: Optional[UpdateInfo],
        error: Optional[str],
        manual: bool,
    ) -> None:
        self._update_check_in_flight = False
        if self._force_quit:
            return

        if info is not None:
            self._state.settings.last_update_check_at = now_iso()
            self._storage.save(self._state, create_backup=False)
            if info.has_update:
                if (
                    not manual
                    and self._state.settings.ignored_update_version == info.latest_version
                ):
                    return
                self.set_available_update(info)
                if self._notice_bar.isVisible() and "当前已是最新版本" in self._notice_label.text():
                    self._notice_bar.hide()
                if manual:
                    self.open_update_dialog()
                return

            self.set_available_update(None)
            if manual:
                msg = f"当前已是最新版本（v{__version__}）。"
                if self.isVisible():
                    self.show_notice(msg)
                else:
                    QMessageBox.information(self, "检查更新", msg)
            return

        if manual and error:
            msg = f"检查更新失败：{error}"
            if self.isVisible():
                self.show_notice(msg)
            else:
                QMessageBox.warning(self, "检查更新失败", error)

    def set_available_update(self, info: Optional[UpdateInfo]) -> None:
        self._available_update = info
        if info is not None:
            self._update_btn.setToolTip(
                f"发现新版本 v{info.latest_version}（当前 v{info.current_version}），点击查看更新"
            )
            self._update_btn.show()
        else:
            self._update_btn.hide()
        self.update_available_changed.emit(info)

    def open_update_dialog(self) -> None:
        if self._available_update is None:
            self.check_for_updates(manual=True)
            return
        if self._update_dialog is not None:
            try:
                self._update_dialog.raise_()
                self._update_dialog.activateWindow()
                return
            except RuntimeError:
                self._update_dialog = None

        from noteanchor.ui.update_dialog import UpdateDialog

        dlg = UpdateDialog(self._available_update, parent=None)
        dlg.ignore_version_requested.connect(self._on_ignore_update_version)
        dlg.destroyed.connect(lambda: setattr(self, "_update_dialog", None))
        self._update_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_ignore_update_version(self, version: str) -> None:
        self._state.settings.ignored_update_version = version
        self._save()
        self.set_available_update(None)

    def export_backup_dialog(self) -> None:
        self._note_view.flush_pending()
        default_name = str(Path.home() / "noteanchor-backup.json")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 NoteAnchor 备份", default_name, "JSON 文件 (*.json)"
        )
        if not path:
            return
        try:
            self._storage.export_json(self._state, Path(path))
            self.show_notice(f"已导出备份至：{Path(path).name}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", f"无法写入备份文件：\n{exc}")

    def import_backup_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入 NoteAnchor 备份", str(Path.home()), "JSON 文件 (*.json)"
        )
        if not path:
            return
        reply = QMessageBox.question(
            self,
            "确认导入备份",
            "导入备份将替换当前本地便签数据（导入前会自动为你保留一份当前数据的快照备份），是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            new_state = self._storage.import_json(Path(path))
            self._state = new_state
            self._refresh_all()
            self.state_mutated.emit()
            self.show_notice("已成功导入备份数据。")
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"备份文件格式无效或已损坏：\n{exc}")

    # ------------------------------------------------------------------
    # Frameless drag & 8-direction resize
    # ------------------------------------------------------------------
    def _hit_test_edges(self, pos: QPoint) -> int:
        if self._state.settings.locked:
            return 0
        m = self.RESIZE_MARGIN
        edges = 0
        if pos.x() <= m + self._tab_rail.width():
            if pos.x() <= m:
                edges |= 1  # left
        if pos.x() >= self.width() - m - 4:
            edges |= 2  # right
        if pos.y() <= m:
            edges |= 4  # top
        if pos.y() >= self.height() - m - 4:
            edges |= 8  # bottom
        return edges

    def _cursor_for_edges(self, edges: int):
        if edges in (1 | 4, 2 | 8):
            return Qt.SizeFDiagCursor
        if edges in (2 | 4, 1 | 8):
            return Qt.SizeBDiagCursor
        if edges in (1, 2):
            return Qt.SizeHorCursor
        if edges in (4, 8):
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def eventFilter(self, obj, event) -> bool:
        if obj is self._title_label and event.type() == QEvent.MouseButtonDblClick:
            self._start_title_edit()
            return True
        if obj is self._title_edit:
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self._title_edit.hide()
                self._title_label.show()
                return True
            if event.type() == QEvent.FocusOut:
                self._commit_title_edit()
                return False
        if obj in (self._header, self._title_label, self._subtitle_label):
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                if not self._state.settings.locked:
                    if (
                        obj is self._header
                        and self._window_mgr.prefers_system_move_resize
                        and try_start_system_move(self)
                    ):
                        return True
                    self._dragging = True
                    self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
                    self._drag_press_local = obj.mapTo(self, event.pos())
                    return True
            elif event.type() == QEvent.MouseMove and self._dragging:
                if not (event.buttons() & Qt.LeftButton):
                    self._dragging = False
                    self._drag_press_local = None
                    return False
                if self._window_mgr.prefers_system_move_resize:
                    cur_local = obj.mapTo(self, event.pos())
                    origin = self._drag_press_local if self._drag_press_local is not None else cur_local
                    if (cur_local - origin).manhattanLength() >= 4:
                        if try_start_system_move(self):
                            self._dragging = False
                            self._drag_press_local = None
                            return True
                        self.move(event.globalPos() - self._drag_offset)
                    return True
                self.move(event.globalPos() - self._drag_offset)
                return True
            elif event.type() == QEvent.MouseButtonRelease and self._dragging:
                self._dragging = False
                self._drag_press_local = None
                self._geo_timer.start()
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._state.settings.locked:
            edges = self._hit_test_edges(event.pos())
            if edges:
                if (
                    self._window_mgr.prefers_system_move_resize
                    and try_start_system_resize(self, edges)
                ):
                    event.accept()
                    return
                self._resize_edges = edges
                self._resize_start_global = event.globalPos()
                self._resize_start_geo = self.geometry()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resize_edges and event.buttons() & Qt.LeftButton:
            delta = event.globalPos() - self._resize_start_global
            geo = QRect(self._resize_start_geo)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if self._resize_edges & 2:
                geo.setWidth(max(min_w, geo.width() + delta.x()))
            if self._resize_edges & 8:
                geo.setHeight(max(min_h, geo.height() + delta.y()))
            if self._resize_edges & 1:
                new_left = min(geo.right() - min_w, geo.left() + delta.x())
                geo.setLeft(new_left)
            if self._resize_edges & 4:
                new_top = min(geo.bottom() - min_h, geo.top() + delta.y())
                geo.setTop(new_top)
            self.setGeometry(geo)
            event.accept()
            return
        edges = self._hit_test_edges(event.pos())
        self.setCursor(self._cursor_for_edges(edges))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._resize_edges:
            self._resize_edges = 0
            self._geo_timer.start()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if self._geo_ready and self.isVisible() and not self._dragging and not self._resize_edges:
            self._geo_timer.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._zoom_badge.isVisible():
            self._reposition_zoom_badge()
        if self._geo_ready and self.isVisible() and not self._dragging and not self._resize_edges:
            self._geo_timer.start()

    def wheelEvent(self, event) -> None:
        if (event.modifiers() & Qt.ControlModifier) and self._handle_ctrl_wheel(event):
            return
        super().wheelEvent(event)

    def leaveEvent(self, event) -> None:
        if not self._resize_edges:
            self.setCursor(Qt.ArrowCursor)
        super().leaveEvent(event)

    def prepare_quit(self) -> None:
        self._force_quit = True
        self._desktop_sink_timer.stop()
        self._desktop_raise_followup_timer.stop()
        qt_app = QApplication.instance()
        if qt_app is not None:
            if self._zoom_wheel_filter is not None:
                qt_app.removeEventFilter(self._zoom_wheel_filter)
            if self._desktop_raise_filter is not None:
                qt_app.removeEventFilter(self._desktop_raise_filter)
            try:
                qt_app.applicationStateChanged.disconnect(self._on_application_state_changed)
            except TypeError:
                pass
        if self._update_dialog is not None:
            try:
                self._update_dialog.close()
            except RuntimeError:
                pass
            self._update_dialog = None
        if self._summary_dialog is not None:
            try:
                self._summary_dialog.close()
            except RuntimeError:
                pass
            self._summary_dialog = None
        self._note_view.flush_pending()
        self._flush_pending_zoom_save()
        self._persist_geometry()
        self._storage.save(self._state)

    def closeEvent(self, event) -> None:
        if self._force_quit:
            event.accept()
            return
        # Closing window hides to system tray so daily reminders stay alive.
        event.ignore()
        self.hide_to_tray()
