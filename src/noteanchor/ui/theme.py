"""Color palettes (6 macaron pastels + 1 dark eye-care theme) and QSS builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ThemePalette:
    key: str
    label: str
    header_bg: str
    body_bg: str
    tab_bg: str
    tab_active_bg: str
    accent: str
    text: str
    muted: str
    border: str
    input_bg: str
    hover_bg: str
    badge_bg: str
    badge_text: str
    danger: str
    is_dark: bool = False


PALETTES: Dict[str, ThemePalette] = {
    "pure": ThemePalette(
        key="pure",
        label="原生纯白",
        header_bg="#FFFFFF",
        body_bg="#FFFFFF",
        tab_bg="#E2E8F0",
        tab_active_bg="#FFFFFF",
        accent="#2563EB",
        text="#18181B",
        muted="#64748B",
        border="#E4E4E7",
        input_bg="#F8FAFC",
        hover_bg="rgba(24, 24, 27, 0.05)",
        badge_bg="rgba(37, 99, 235, 0.10)",
        badge_text="#1D4ED8",
        danger="#DC2626",
    ),
    "sky": ThemePalette(
        key="sky",
        label="晴空蓝",
        header_bg="#C3E6FA",
        body_bg="#E7F5FE",
        tab_bg="#64B9F2",
        tab_active_bg="#C3E6FA",
        accent="#2484D6",
        text="#1E293B",
        muted="#5B738C",
        border="#A5D8F6",
        input_bg="#F4FAFF",
        hover_bg="rgba(36, 132, 214, 0.10)",
        badge_bg="rgba(36, 132, 214, 0.13)",
        badge_text="#1A6BB2",
        danger="#D9485F",
    ),
    "lavender": ThemePalette(
        key="lavender",
        label="丁香紫",
        header_bg="#DDD2FA",
        body_bg="#F1ECFE",
        tab_bg="#9E82F0",
        tab_active_bg="#DDD2FA",
        accent="#6B4CE0",
        text="#211D38",
        muted="#6C648F",
        border="#C8B9F6",
        input_bg="#F9F7FF",
        hover_bg="rgba(107, 76, 224, 0.10)",
        badge_bg="rgba(107, 76, 224, 0.13)",
        badge_text="#5739C7",
        danger="#D9485F",
    ),
    "butter": ThemePalette(
        key="butter",
        label="暖鹅黄",
        header_bg="#FCE9AC",
        body_bg="#FFF8DD",
        tab_bg="#F2C94C",
        tab_active_bg="#FCE9AC",
        accent="#B87E00",
        text="#33290F",
        muted="#7D6C3E",
        border="#F0D786",
        input_bg="#FFFDF2",
        hover_bg="rgba(184, 126, 0, 0.10)",
        badge_bg="rgba(184, 126, 0, 0.13)",
        badge_text="#966600",
        danger="#D9485F",
    ),
    "mint": ThemePalette(
        key="mint",
        label="薄荷绿",
        header_bg="#C3F0D8",
        body_bg="#E8FBF0",
        tab_bg="#5FD095",
        tab_active_bg="#C3F0D8",
        accent="#188A52",
        text="#183326",
        muted="#507A65",
        border="#A4E3C2",
        input_bg="#F4FDF8",
        hover_bg="rgba(24, 138, 82, 0.10)",
        badge_bg="rgba(24, 138, 82, 0.13)",
        badge_text="#137042",
        danger="#D9485F",
    ),
    "rose": ThemePalette(
        key="rose",
        label="樱花粉",
        header_bg="#FAD3DF",
        body_bg="#FEEEF3",
        tab_bg="#F086AB",
        tab_active_bg="#FAD3DF",
        accent="#C93D70",
        text="#361C27",
        muted="#855A6C",
        border="#F5B9CC",
        input_bg="#FFF7FA",
        hover_bg="rgba(201, 61, 112, 0.10)",
        badge_bg="rgba(201, 61, 112, 0.13)",
        badge_text="#A82D5B",
        danger="#C9324A",
    ),
    "mist": ThemePalette(
        key="mist",
        label="素雅灰",
        header_bg="#DFE5EC",
        body_bg="#F5F7FA",
        tab_bg="#94A3B8",
        tab_active_bg="#DFE5EC",
        accent="#475569",
        text="#1E293B",
        muted="#64748B",
        border="#CBD5E1",
        input_bg="#FFFFFF",
        hover_bg="rgba(71, 85, 105, 0.10)",
        badge_bg="rgba(71, 85, 105, 0.12)",
        badge_text="#334155",
        danger="#D9485F",
    ),
    "charcoal": ThemePalette(
        key="charcoal",
        label="护眼深灰",
        header_bg="#262C37",
        body_bg="#1E232D",
        tab_bg="#495468",
        tab_active_bg="#262C37",
        accent="#7AA2F7",
        text="#E6ECF5",
        muted="#8E9AB0",
        border="#353E4F",
        input_bg="#282F3C",
        hover_bg="rgba(122, 162, 247, 0.16)",
        badge_bg="rgba(122, 162, 247, 0.18)",
        badge_text="#A6C1FA",
        danger="#F7768E",
        is_dark=True,
    ),
}

PALETTE_ORDER = ("pure", "sky", "lavender", "butter", "mint", "rose", "mist", "charcoal")


def get_palette(color_key: str) -> ThemePalette:
    return PALETTES.get(color_key, PALETTES["sky"])


def build_card_stylesheet(
    p: ThemePalette,
    font_size: int = 13,
    *,
    has_custom_skin: bool = False,
) -> str:
    small_font = max(9, font_size - 2)
    tiny_font = max(9, small_font - 1)
    header_font = min(18, font_size + 1)
    zoom_badge_bg = "rgba(51, 65, 85, 0.94)" if p.is_dark else "rgba(30, 41, 59, 0.88)"
    zoom_badge_border = f"1px solid {p.border}" if p.is_dark else "none"
    if has_custom_skin:
        card_bg_css = "background-color: transparent;\n        border: none;"
        header_bg_css = "background: transparent;"
        footer_bg_css = "background: transparent;"
    else:
        card_bg_css = f"background-color: {p.body_bg};\n        border: 1px solid {p.border};"
        header_bg_css = f"background-color: {p.header_bg};"
        footer_bg_css = "background: transparent;"

    urgent_fg = "#FECDD3" if p.is_dark else "#E11D48"
    urgent_bar = "#FB7185" if p.is_dark else "#E11D48"
    urgent_bg = "#3A2230" if (p.is_dark and has_custom_skin) else (
        "rgba(251, 113, 133, 0.14)" if p.is_dark else "rgba(225, 29, 72, 0.06)"
    )
    urgent_pill_bg = "#522536" if p.is_dark else "#FEE2E2"
    urgent_bar_done = "#7F3B52" if p.is_dark else "rgba(225, 29, 72, 0.34)"

    important_fg = "#FDE68A" if p.is_dark else "#B45309"
    important_bar = "#FBBF24" if p.is_dark else "#D97706"
    important_bg = "#332B21" if (p.is_dark and has_custom_skin) else (
        "rgba(251, 191, 36, 0.13)" if p.is_dark else "rgba(217, 119, 6, 0.06)"
    )
    important_pill_bg = "#4A3A1B" if p.is_dark else "#FEF3C7"
    important_bar_done = "#785D2A" if p.is_dark else "rgba(217, 119, 6, 0.34)"

    return f"""
    QFrame#cardContainer {{
        {card_bg_css}
        border-radius: 14px;
    }}
    QFrame#headerBar {{
        {header_bg_css}
        border-top-left-radius: 13px;
        border-top-right-radius: 13px;
        border-bottom: none;
    }}
    QLabel#headerTitle {{
        color: {p.text};
        font-size: {header_font}px;
        font-weight: 600;
        padding: 0px 4px;
        background: transparent;
    }}
    QLabel#headerSubtitle {{
        color: {p.muted};
        font-size: {tiny_font}px;
        background: transparent;
        padding: 0px 4px;
    }}
    QFrame#tabStripBar {{
        background: transparent;
        border-bottom: 1px solid {p.border};
    }}
    QLineEdit#headerTitleEdit {{
        color: {p.text};
        background-color: {p.input_bg};
        border: 1px solid {p.accent};
        border-radius: 5px;
        font-size: {header_font}px;
        font-weight: 600;
        padding: 1px 6px;
    }}
    QToolButton.headerBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        padding: 3px;
    }}
    QToolButton.headerBtn:hover {{
        background-color: {p.hover_bg};
    }}
    QToolButton.headerBtn[active="true"] {{
        background-color: {p.badge_bg};
    }}
    QToolButton.headerBtn:disabled {{
        opacity: 0.45;
    }}
    QFrame#noticeBanner {{
        background-color: {p.badge_bg};
        border-bottom: 1px solid {p.border};
    }}
    QLabel#noticeText {{
        color: {p.text};
        font-size: {small_font}px;
        background: transparent;
    }}
    QFrame#quickAddCard {{
        background-color: {p.input_bg};
        border: 1px solid {p.border};
        border-radius: 11px;
    }}
    QLineEdit#quickAddInput {{
        background: transparent;
        color: {p.text};
        border: none;
        padding: 4px 6px;
        font-size: {font_size}px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit#quickAddInput:focus {{
        border: none;
    }}
    QToolButton#quickAddBtn {{
        background-color: {p.accent};
        border: none;
        border-radius: 7px;
        padding: 3px;
    }}
    QToolButton#quickAddBtn:hover {{
        background-color: {p.tab_bg};
    }}
    QPushButton#priorityTargetBtn {{
        background-color: transparent;
        color: {p.muted};
        border: none;
        border-radius: 7px;
        padding: 2px 6px;
        font-size: {small_font}px;
        font-weight: 500;
    }}
    QPushButton#priorityTargetBtn:hover {{
        background-color: {p.hover_bg};
        color: {p.text};
    }}
    QPushButton#priorityTargetBtn[priority="important"] {{
        background-color: {important_pill_bg};
        color: {important_fg};
        border: none;
        font-weight: 700;
    }}
    QPushButton#priorityTargetBtn[priority="urgent"] {{
        background-color: {urgent_pill_bg};
        color: {urgent_fg};
        border: none;
        font-weight: 700;
    }}
    QPushButton#dayTargetToggle {{
        background-color: transparent;
        color: {p.muted};
        border: none;
        border-radius: 7px;
        padding: 2px 6px;
        font-size: {small_font}px;
        font-weight: 500;
    }}
    QPushButton#dayTargetToggle:hover {{
        background-color: {p.hover_bg};
        color: {p.text};
    }}
    QPushButton#dayTargetToggle:checked {{
        background-color: {p.badge_bg};
        color: {p.badge_text};
        font-weight: 600;
    }}
    QToolButton#calendarPickBtn {{
        background-color: transparent;
        border: none;
        border-radius: 7px;
        padding: 3px;
    }}
    QToolButton#calendarPickBtn:hover {{
        background-color: {p.hover_bg};
    }}
    QToolButton#calendarPickBtn[active="true"] {{
        background-color: {p.badge_bg};
    }}
    QPushButton#tomorrowHeaderBtn {{
        background: transparent;
        color: {p.badge_text};
        border: none;
        border-radius: 6px;
        padding: 5px 6px 3px 6px;
        font-size: {small_font}px;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#tomorrowHeaderBtn:hover {{
        background-color: {p.hover_bg};
    }}
    QPushButton.tomorrowPill {{
        background-color: {p.badge_bg};
        color: {p.badge_text};
        border: none;
        border-radius: 8px;
        padding: 1px 7px;
        font-size: {small_font}px;
        text-align: left;
    }}
    QPushButton.tomorrowPill:hover {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    QLabel.progressLabel {{
        color: {p.badge_text};
        font-size: {small_font}px;
        font-weight: 600;
        background: transparent;
    }}
    QToolButton.progressStepBtn {{
        background-color: {p.badge_bg};
        color: {p.badge_text};
        border: none;
        border-radius: 5px;
        font-size: {small_font}px;
        font-weight: 700;
        padding: 0px;
    }}
    QToolButton.progressStepBtn:hover {{
        background-color: {p.accent};
        color: #FFFFFF;
    }}
    QPlainTextEdit#noteEditor {{
        background-color: transparent;
        color: {p.text};
        border: none;
        font-size: {font_size}px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
        padding: 8px 10px;
    }}
    QTextBrowser#notePreview {{
        background-color: transparent;
        color: {p.text};
        border: none;
        font-size: {font_size}px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
        padding: 8px 10px;
    }}
    QPushButton#noteModeToggleBtn {{
        background-color: {p.input_bg};
        color: {p.muted};
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 2px 8px;
        font-size: {small_font}px;
        font-weight: 500;
    }}
    QPushButton#noteModeToggleBtn:hover {{
        border-color: {p.accent};
        color: {p.accent};
    }}
    QPushButton#noteModeToggleBtn:checked {{
        background-color: {p.badge_bg};
        border-color: {p.accent};
        color: {p.badge_text};
        font-weight: 600;
    }}
    QScrollArea#todoScroll {{
        background: transparent;
        border: none;
    }}
    QWidget#todoListContent {{
        background: transparent;
    }}
    QFrame.todoRow {{
        background: transparent;
        border-left: 3px solid transparent;
        border-radius: 10px;
    }}
    QFrame.todoRow:hover {{
        background-color: {p.hover_bg};
    }}
    QFrame.todoRow[priority="urgent"] {{
        background-color: {urgent_bg};
        border-left: 3px solid {urgent_bar};
        border-top-left-radius: 4px;
        border-bottom-left-radius: 4px;
    }}
    QFrame.todoRow[priority="important"] {{
        background-color: {important_bg};
        border-left: 3px solid {important_bar};
        border-top-left-radius: 4px;
        border-bottom-left-radius: 4px;
    }}
    QFrame.todoRow[priority="urgent"]:hover {{
        background-color: {p.hover_bg};
    }}
    QFrame.todoRow[priority="important"]:hover {{
        background-color: {p.hover_bg};
    }}
    QFrame.todoRow[priority="urgent"][completed="true"] {{
        background: transparent;
        border-left: 3px solid {urgent_bar_done};
    }}
    QFrame.todoRow[priority="important"][completed="true"] {{
        background: transparent;
        border-left: 3px solid {important_bar_done};
    }}
    QPushButton.priorityBadgeUrgent {{
        background-color: {urgent_pill_bg};
        color: {urgent_fg};
        border: none;
        border-radius: 5px;
        padding: 1px 6px;
        font-size: {tiny_font}px;
        font-weight: 700;
    }}
    QPushButton.priorityBadgeUrgent:hover {{
        background-color: {urgent_bar};
        color: #FFFFFF;
    }}
    QPushButton.priorityBadgeUrgent[completed="true"] {{
        background-color: transparent;
        color: {p.muted};
        border: 1px solid {urgent_bar_done};
        font-weight: 500;
    }}
    QPushButton.priorityBadgeImportant {{
        background-color: {important_pill_bg};
        color: {important_fg};
        border: none;
        border-radius: 5px;
        padding: 1px 6px;
        font-size: {tiny_font}px;
        font-weight: 700;
    }}
    QPushButton.priorityBadgeImportant:hover {{
        background-color: {important_bar};
        color: #FFFFFF;
    }}
    QPushButton.priorityBadgeImportant[completed="true"] {{
        background-color: transparent;
        color: {p.muted};
        border: 1px solid {important_bar_done};
        font-weight: 500;
    }}
    QLabel.todoText {{
        color: {p.text};
        font-size: {font_size}px;
        background: transparent;
    }}
    QLabel.todoTextCompleted {{
        color: {p.muted};
        font-size: {font_size}px;
        text-decoration: line-through;
        background: transparent;
    }}
    QLineEdit.todoInlineEdit {{
        background-color: {p.input_bg};
        color: {p.text};
        border: 1px solid {p.accent};
        border-radius: 5px;
        padding: 2px 6px;
        font-size: {font_size}px;
    }}
    QPushButton.inlineNoteJumpBtn {{
        background-color: {p.badge_bg};
        color: {p.badge_text};
        border: 1px solid {p.border};
        border-radius: 5px;
        padding: 2px 6px;
        font-size: {small_font}px;
        font-weight: 500;
    }}
    QPushButton.inlineNoteJumpBtn:hover {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
    }}
    QLabel.todoNote {{
        color: {p.muted};
        font-size: {small_font}px;
        background: transparent;
        border-left: 2px solid {p.border};
        padding: 1px 4px 1px 6px;
        border-radius: 2px;
    }}
    QLabel.todoNote:hover {{
        background-color: {p.hover_bg};
        border-left: 2px solid {p.accent};
        color: {p.text};
    }}
    QLabel.todoNoteCompleted {{
        color: {p.muted};
        font-size: {small_font}px;
        background: transparent;
        border-left: 2px solid {p.border};
        padding: 1px 4px 1px 6px;
        border-radius: 2px;
    }}
    QLabel.todoNoteCompleted:hover {{
        background-color: {p.hover_bg};
        border-left: 2px solid {p.accent};
    }}
    QPushButton.noteExpandBtn {{
        background: transparent;
        color: {p.accent};
        border: none;
        padding: 0px 4px;
        font-size: {tiny_font}px;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton.noteExpandBtn:hover {{
        text-decoration: underline;
    }}
    QPlainTextEdit.todoNoteEdit {{
        background-color: {p.input_bg};
        color: {p.text};
        border: 1px solid {p.accent};
        border-radius: 6px;
        padding: 4px 6px;
        font-size: {small_font}px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    QLabel.noteEditHint {{
        color: {p.muted};
        font-size: {tiny_font}px;
        background: transparent;
    }}
    QPushButton.noteEditCancelBtn {{
        background: transparent;
        color: {p.muted};
        border: 1px solid {p.border};
        border-radius: 5px;
        padding: 2px 7px;
        font-size: {tiny_font}px;
    }}
    QPushButton.noteEditCancelBtn:hover {{
        border-color: {p.accent};
        color: {p.text};
    }}
    QPushButton.noteEditSaveBtn {{
        background-color: {p.accent};
        color: #FFFFFF;
        border: none;
        border-radius: 5px;
        padding: 2px 8px;
        font-size: {tiny_font}px;
        font-weight: 600;
    }}
    QPushButton.noteEditSaveBtn:hover {{
        background-color: {p.tab_bg};
    }}
    QPushButton.reminderBadge {{
        background-color: {p.badge_bg};
        color: {p.badge_text};
        border: none;
        border-radius: 9px;
        padding: 1px 7px;
        font-size: {small_font}px;
        text-align: left;
    }}
    QPushButton.reminderBadge:hover {{
        background-color: {p.hover_bg};
    }}
    QPushButton.reminderBadgeOverdue {{
        background-color: rgba(217, 72, 95, 0.16);
        color: {p.danger};
        border: none;
        border-radius: 9px;
        padding: 1px 7px;
        font-size: {small_font}px;
        font-weight: 600;
        text-align: left;
    }}
    QToolButton.rowActionBtn {{
        background: transparent;
        border: none;
        border-radius: 5px;
        padding: 3px;
    }}
    QToolButton.rowActionBtn:hover {{
        background-color: {p.hover_bg};
    }}
    QLabel#completedDivider {{
        color: {p.muted};
        font-size: {small_font}px;
        padding: 6px 6px 2px 6px;
        background: transparent;
    }}
    QLabel#emptyHint {{
        color: {p.muted};
        font-size: {font_size}px;
        background: transparent;
    }}
    QFrame#footerBar {{
        {footer_bg_css}
        border-top: 1px solid {p.border};
        border-bottom-right-radius: 11px;
        border-bottom-left-radius: 9px;
    }}
    QLabel#footerStatus {{
        color: {p.muted};
        font-size: {small_font}px;
        background: transparent;
    }}
    QPushButton#clearCompletedBtn {{
        background: transparent;
        color: {p.accent};
        border: none;
        font-size: {small_font}px;
        padding: 2px 6px;
        border-radius: 5px;
    }}
    QPushButton#clearCompletedBtn:hover {{
        background-color: {p.hover_bg};
    }}
    QFrame#undoBar {{
        background-color: {"#2F3747" if p.is_dark else "#1E293B"};
        border-radius: 8px;
        margin: 0px 10px 8px 10px;
    }}
    QLabel#undoText {{
        color: #F8FAFC;
        font-size: {small_font}px;
        background: transparent;
    }}
    QPushButton#undoActionBtn {{
        background-color: {p.accent};
        color: #FFFFFF;
        border: none;
        border-radius: 6px;
        padding: 3px 10px;
        font-size: {small_font}px;
        font-weight: 600;
    }}
    QPushButton#undoActionBtn:hover {{
        background-color: {p.tab_bg};
    }}
    QToolButton#undoCloseBtn {{
        background: transparent;
        border: none;
        border-radius: 4px;
        padding: 2px;
    }}
    QToolButton#undoCloseBtn:hover {{
        background-color: rgba(255, 255, 255, 0.14);
    }}
    QLabel#zoomToastBadge {{
        background-color: {zoom_badge_bg};
        color: #F8FAFC;
        border: {zoom_badge_border};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton.filterChip {{
        background-color: {p.input_bg};
        color: {p.muted};
        border: 1px solid {p.border};
        border-radius: 11px;
        padding: 3px 10px;
        font-size: {small_font}px;
    }}
    QPushButton.filterChip:hover {{
        border-color: {p.accent};
        color: {p.text};
    }}
    QPushButton.filterChip:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
        color: #FFFFFF;
        font-weight: 600;
    }}
    QFrame.searchHitRow {{
        background-color: {p.input_bg};
        border: 1px solid {p.border};
        border-radius: 8px;
    }}
    QFrame.searchHitRow:hover {{
        border-color: {p.accent};
        background-color: {p.hover_bg};
    }}
    QLabel.searchMeta {{
        color: {p.muted};
        font-size: {small_font}px;
        background: transparent;
    }}
    QLabel.searchMetaOverdue {{
        color: {p.danger};
        font-size: {small_font}px;
        font-weight: 600;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 2px 1px 2px 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
    """
