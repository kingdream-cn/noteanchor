"""Ubuntu top-bar system tray icon with live task summary tooltip and context menu."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtWidgets import QAction, QActionGroup, QMenu, QSystemTrayIcon

from noteanchor import APP_DISPLAY_NAME
from noteanchor.icons import app_icon, svg_icon


class TrayController(QObject):
    toggle_requested = pyqtSignal()
    quick_todo_requested = pyqtSignal()
    search_requested = pyqtSignal()
    summary_requested = pyqtSignal()
    update_requested = pyqtSignal()
    mode_selected = pyqtSignal(str)  # "desktop", "pinned", "normal"
    autostart_toggled = pyqtSignal(bool)
    sound_toggled = pyqtSignal(bool)
    export_requested = pyqtSignal()
    import_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(
        self,
        supports_desktop_anchor: bool,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._supports_desktop = supports_desktop_anchor
        self._tray = QSystemTrayIcon(app_icon(64), self)
        self._tray.setToolTip(f"{APP_DISPLAY_NAME} - 桌面便签与每日任务提醒")
        self._tray.activated.connect(self._on_activated)

        menu = QMenu()

        # Live status summary header (also reflected in tray hover tooltip)
        self._act_status = QAction(f"{APP_DISPLAY_NAME} · 就绪", menu)
        self._act_status.setEnabled(False)
        menu.addAction(self._act_status)

        self._act_update = QAction("", menu)
        self._act_update.triggered.connect(self.update_requested.emit)
        self._act_update.setVisible(False)
        menu.addAction(self._act_update)

        menu.addSeparator()

        self._act_toggle = menu.addAction("显示 / 隐藏便签")
        self._act_toggle.triggered.connect(self.toggle_requested.emit)

        act_quick = menu.addAction("快速记录待办...")
        act_quick.triggered.connect(self.quick_todo_requested.emit)

        act_search = menu.addAction("搜索便签与提醒 (Ctrl+F)")
        act_search.triggered.connect(self.search_requested.emit)

        act_summary = menu.addAction("每日 / 每周总结 (Ctrl+D)")
        act_summary.triggered.connect(self.summary_requested.emit)

        menu.addSeparator()

        mode_group = QActionGroup(menu)
        mode_group.setExclusive(True)

        desktop_label = (
            "贴在桌面底层"
            if supports_desktop_anchor
            else "贴在桌面底层（Wayland 不可用）"
        )
        self._act_desktop = QAction(desktop_label, menu, checkable=True)
        self._act_desktop.setEnabled(supports_desktop_anchor)
        self._act_desktop.triggered.connect(lambda: self.mode_selected.emit("desktop"))
        mode_group.addAction(self._act_desktop)
        menu.addAction(self._act_desktop)

        self._act_pinned = QAction("悬浮置顶", menu, checkable=True)
        self._act_pinned.triggered.connect(lambda: self.mode_selected.emit("pinned"))
        mode_group.addAction(self._act_pinned)
        menu.addAction(self._act_pinned)

        self._act_normal = QAction("常规窗口", menu, checkable=True)
        self._act_normal.triggered.connect(lambda: self.mode_selected.emit("normal"))
        mode_group.addAction(self._act_normal)
        menu.addAction(self._act_normal)

        menu.addSeparator()

        self._act_autostart = QAction("开机自动启动", menu, checkable=True)
        self._act_autostart.toggled.connect(self.autostart_toggled.emit)
        menu.addAction(self._act_autostart)

        self._act_sound = QAction("提醒提示音", menu, checkable=True)
        self._act_sound.toggled.connect(self.sound_toggled.emit)
        menu.addAction(self._act_sound)

        menu.addSeparator()

        act_export = menu.addAction("导出 JSON 备份...")
        act_export.triggered.connect(self.export_requested.emit)
        act_import = menu.addAction("导入 JSON 备份...")
        act_import.triggered.connect(self.import_requested.emit)

        menu.addSeparator()

        act_quit = menu.addAction(f"退出 {APP_DISPLAY_NAME}")
        act_quit.triggered.connect(self.quit_requested.emit)

        self._menu = menu
        self._tray.setContextMenu(menu)

    def show(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def show_message(self, title: str, body: str) -> None:
        if self._tray.isVisible():
            self._tray.showMessage(title, body, app_icon(48), 6000)

    def update_summary(self, tooltip_text: str, menu_label: str) -> None:
        self._tray.setToolTip(tooltip_text)
        self._act_status.setText(f"● {menu_label}")

    def set_update_available(self, version: Optional[str]) -> None:
        if version:
            self._act_update.setIcon(svg_icon("update_badge", "#4F7DF3", 15))
            self._act_update.setText(f"发现新版本 v{version}（点击查看）")
            self._act_update.setVisible(True)
        else:
            self._act_update.setVisible(False)

    def sync_state(
        self,
        *,
        window_mode: str,
        autostart_enabled: bool,
        sound_enabled: bool,
    ) -> None:
        self._act_desktop.blockSignals(True)
        self._act_pinned.blockSignals(True)
        self._act_normal.blockSignals(True)
        self._act_desktop.setChecked(window_mode == "desktop" and self._supports_desktop)
        self._act_pinned.setChecked(window_mode == "pinned")
        self._act_normal.setChecked(
            window_mode == "normal" or (window_mode == "desktop" and not self._supports_desktop)
        )
        self._act_desktop.blockSignals(False)
        self._act_pinned.blockSignals(False)
        self._act_normal.blockSignals(False)

        self._act_autostart.blockSignals(True)
        self._act_autostart.setChecked(autostart_enabled)
        self._act_autostart.blockSignals(False)

        self._act_sound.blockSignals(True)
        self._act_sound.setChecked(sound_enabled)
        self._act_sound.blockSignals(False)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle_requested.emit()
