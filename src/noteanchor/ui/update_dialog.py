"""Lazy-loaded update notification dialog for NoteAnchor (WA_DeleteOnClose)."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from noteanchor.icons import app_icon, svg_icon
from noteanchor.markdown_render import MarkdownThemeColors
from noteanchor.ui.markdown_widgets import MarkdownPreviewBrowser
from noteanchor.updater import UpdateInfo, build_upgrade_command


class UpdateDialog(QDialog):
    """Lightweight dialog showing new release notes, download link, and 1-click upgrade command."""

    ignore_version_requested = pyqtSignal(str)

    def __init__(
        self,
        info: UpdateInfo,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._info = info
        self._upgrade_cmd = build_upgrade_command(info)

        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(2000)
        self._copy_reset_timer.timeout.connect(self._reset_copy_label)

        self.setWindowTitle(f"NoteAnchor 锚记 · 发现新版本 v{info.latest_version}")
        self.setWindowIcon(app_icon(64))
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.resize(510, 470)
        self.setMinimumSize(440, 380)

        self._build_ui()
        self._apply_styles()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header row: logo + version transition
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(12)

        logo_lbl = QLabel(self)
        logo_lbl.setPixmap(app_icon(48).pixmap(QSize(40, 40)))
        logo_lbl.setFixedSize(40, 40)
        hdr_row.addWidget(logo_lbl, 0, Qt.AlignTop)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(3)

        title = QLabel(f"发现新版本 v{self._info.latest_version}", self)
        title.setObjectName("updateTitle")
        title_col.addWidget(title)

        date_part = ""
        if self._info.published_at and len(self._info.published_at) >= 10:
            date_part = f" · 发布于 {self._info.published_at[:10]}"
        subtitle = QLabel(
            f"当前版本 v{self._info.current_version} → 最新版本 v{self._info.latest_version}{date_part}",
            self,
        )
        subtitle.setObjectName("updateSubtitle")
        title_col.addWidget(subtitle)

        hdr_row.addLayout(title_col, 1)
        root.addLayout(hdr_row)

        # Rendered Markdown release notes card
        notes_title = QLabel("更新说明", self)
        notes_title.setObjectName("updateSectionLabel")
        root.addWidget(notes_title)

        self._notes_browser = MarkdownPreviewBrowser(self)
        self._notes_browser.setObjectName("updateNotesBrowser")
        md_colors = MarkdownThemeColors(
            text="#1E293B",
            muted="#64748B",
            accent="#3B6AE0",
            border="#CBD5E1",
            code_bg="#F1F5F9",
            code_fg="#0F172A",
            quote_bg="#F8FAFC",
            table_header_bg="#EEF2F7",
            is_dark=False,
        )
        notes_text = self._info.release_notes or (
            f"GitHub 已发布 **NoteAnchor v{self._info.latest_version}**，点击下方按钮下载最新 `.deb` 安装包。"
        )
        self._notes_browser.render_markdown(notes_text, md_colors, font_size=13)
        root.addWidget(self._notes_browser, 1)

        # Copyable 1-line terminal upgrade command box
        cmd_box = QFrame(self)
        cmd_box.setObjectName("upgradeCmdBox")
        cmd_layout = QVBoxLayout(cmd_box)
        cmd_layout.setContentsMargins(10, 8, 10, 8)
        cmd_layout.setSpacing(5)

        cmd_hdr = QLabel("Ubuntu 终端一键平滑升级命令（自动保留本地全部便签数据）：", cmd_box)
        cmd_hdr.setObjectName("upgradeCmdHint")
        cmd_layout.addWidget(cmd_hdr)

        self._cmd_edit = QLineEdit(self._upgrade_cmd, cmd_box)
        self._cmd_edit.setObjectName("upgradeCmdEdit")
        self._cmd_edit.setReadOnly(True)
        self._cmd_edit.setCursorPosition(0)
        cmd_layout.addWidget(self._cmd_edit)

        root.addWidget(cmd_box)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._ignore_btn = QPushButton("忽略此版本", self)
        self._ignore_btn.setProperty("class", "mutedBtn")
        self._ignore_btn.setCursor(Qt.PointingHandCursor)
        self._ignore_btn.setToolTip("隐藏当前版本的更新提醒，直到发布更高版本时再提示")
        self._ignore_btn.clicked.connect(self._on_ignore)
        btn_row.addWidget(self._ignore_btn)

        btn_row.addStretch(1)

        self._copy_btn = QPushButton("复制升级命令", self)
        self._copy_btn.setProperty("class", "ghostBtn")
        self._copy_btn.setIcon(svg_icon("copy", "#334155", 14))
        self._copy_btn.setIconSize(QSize(14, 14))
        self._copy_btn.setCursor(Qt.PointingHandCursor)
        self._copy_btn.clicked.connect(self._on_copy_cmd)
        btn_row.addWidget(self._copy_btn)

        self._open_btn = QPushButton("打开下载页", self)
        self._open_btn.setObjectName("openReleaseBtn")
        self._open_btn.setCursor(Qt.PointingHandCursor)
        self._open_btn.clicked.connect(self._on_open_release)
        btn_row.addWidget(self._open_btn)

        root.addLayout(btn_row)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog {
                background-color: #F8FAFC;
                color: #1E293B;
            }
            QLabel#updateTitle {
                font-size: 16px;
                font-weight: 700;
                color: #0F172A;
            }
            QLabel#updateSubtitle {
                font-size: 12px;
                color: #475569;
            }
            QLabel#updateSectionLabel {
                font-size: 12px;
                font-weight: 600;
                color: #475569;
            }
            QTextBrowser#updateNotesBrowser {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
                padding: 10px;
            }
            QFrame#upgradeCmdBox {
                background-color: #EFF6FF;
                border: 1px solid #BFDBFE;
                border-radius: 9px;
            }
            QLabel#upgradeCmdHint {
                font-size: 11px;
                font-weight: 600;
                color: #1D4ED8;
            }
            QLineEdit#upgradeCmdEdit {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 5px 8px;
                font-family: monospace;
                font-size: 11px;
            }
            QPushButton.mutedBtn {
                background: transparent;
                border: none;
                color: #64748B;
                font-size: 12px;
                padding: 5px 8px;
                border-radius: 6px;
            }
            QPushButton.mutedBtn:hover {
                background-color: #E2E8F0;
                color: #334155;
            }
            QPushButton.ghostBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 6px 12px;
                font-size: 12px;
                color: #334155;
            }
            QPushButton.ghostBtn:hover {
                border-color: #4F7DF3;
                color: #4F7DF3;
            }
            QPushButton#openReleaseBtn {
                background-color: #4F7DF3;
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 6px 14px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#openReleaseBtn:hover {
                background-color: #3B6AE0;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 4px 2px 4px 0px;
            }
            QScrollBar::handle:vertical {
                background: #CBD5E1;
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #94A3B8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: transparent;
            }
            """
        )

    def _on_copy_cmd(self) -> None:
        QApplication.clipboard().setText(self._upgrade_cmd)
        self._copy_btn.setText("✓ 已复制")
        self._copy_reset_timer.start()

    def _reset_copy_label(self) -> None:
        self._copy_btn.setText("复制升级命令")

    def _on_open_release(self) -> None:
        QDesktopServices.openUrl(QUrl(self._info.release_url))

    def _on_ignore(self) -> None:
        self.ignore_version_requested.emit(self._info.latest_version)
        self.close()
