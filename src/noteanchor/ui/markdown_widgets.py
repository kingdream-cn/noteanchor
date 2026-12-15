"""Lightweight native PyQt5 Markdown syntax highlighter and preview browser."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument
from PyQt5.QtWidgets import QFrame, QTextBrowser, QWidget

from noteanchor.markdown_render import MarkdownThemeColors, markdown_to_html
from noteanchor.ui.theme import ThemePalette


def palette_to_markdown_colors(palette: ThemePalette) -> MarkdownThemeColors:
    if palette.is_dark:
        return MarkdownThemeColors(
            text=palette.text,
            muted=palette.muted,
            accent=palette.accent,
            border=palette.border,
            code_bg="#2A3242",
            code_fg="#E2E8F0",
            quote_bg="#242B38",
            table_header_bg="#2B3345",
            is_dark=True,
        )
    return MarkdownThemeColors(
        text=palette.text,
        muted=palette.muted,
        accent=palette.accent,
        border=palette.border,
        code_bg=palette.input_bg,
        code_fg=palette.text,
        quote_bg=palette.input_bg,
        table_header_bg=palette.header_bg,
        is_dark=False,
    )


class MarkdownSyntaxHighlighter(QSyntaxHighlighter):
    """Non-intrusive Markdown syntax highlighter compatible with Chinese IME input."""

    _STATE_NORMAL = 0
    _STATE_CODE_BLOCK = 1

    def __init__(
        self,
        document: QTextDocument,
        colors: Optional[MarkdownThemeColors] = None,
    ) -> None:
        super().__init__(document)
        self._colors = colors or MarkdownThemeColors()
        self._rules: List[Tuple[re.Pattern, QTextCharFormat]] = []
        self._code_block_fmt = QTextCharFormat()
        self._fence_fmt = QTextCharFormat()
        self._rebuild_formats()

    def set_colors(self, colors: MarkdownThemeColors) -> None:
        if colors == self._colors:
            return
        self._colors = colors
        self._rebuild_formats()
        self.rehighlight()

    def set_palette(self, palette: ThemePalette) -> None:
        self.set_colors(palette_to_markdown_colors(palette))

    def _rebuild_formats(self) -> None:
        c = self._colors
        rules: List[Tuple[re.Pattern, QTextCharFormat]] = []

        # Headings (# .. ######)
        h_fmt = QTextCharFormat()
        h_fmt.setForeground(QColor(c.accent))
        h_fmt.setFontWeight(QFont.Bold)
        rules.append((re.compile(r"^#{1,6}\s+.*$"), h_fmt))

        # Callout header (> [!note] ...)
        callout_fmt = QTextCharFormat()
        callout_fmt.setForeground(QColor(c.accent))
        callout_fmt.setFontWeight(QFont.Bold)
        rules.append((re.compile(r"^>\s*\[![A-Za-z]+\].*$"), callout_fmt))

        # Regular blockquote (> ...)
        quote_fmt = QTextCharFormat()
        quote_fmt.setForeground(QColor(c.muted))
        rules.append((re.compile(r"^>(?!\s*\[![A-Za-z]+\]).*$"), quote_fmt))

        # List bullets, numbered prefixes & checkboxes
        bullet_fmt = QTextCharFormat()
        bullet_fmt.setForeground(QColor(c.accent))
        bullet_fmt.setFontWeight(QFont.Bold)
        rules.append((re.compile(r"^\s*(?:[-*+•]|\d+\.)\s+(?:\[[ xX]\]\s+)?"), bullet_fmt))

        # Bold (**text**)
        bold_fmt = QTextCharFormat()
        bold_fmt.setFontWeight(QFont.Bold)
        rules.append((re.compile(r"\*\*[^*\n]+\*\*"), bold_fmt))

        # Strikethrough (~~text~~)
        strike_fmt = QTextCharFormat()
        strike_fmt.setForeground(QColor(c.muted))
        strike_fmt.setFontStrikeOut(True)
        rules.append((re.compile(r"~~[^~\n]+~~"), strike_fmt))

        # Italic (*text*)
        italic_fmt = QTextCharFormat()
        italic_fmt.setFontItalic(True)
        rules.append((re.compile(r"(?<!\*)\*(?!\*)[^*\n]+(?<!\*)\*(?!\*)"), italic_fmt))

        # Links ([label](url))
        link_fmt = QTextCharFormat()
        link_fmt.setForeground(QColor(c.accent))
        link_fmt.setFontUnderline(True)
        rules.append((re.compile(r"\[[^\]]+\]\([^)\s]+\)"), link_fmt))

        # Inline code (`code`)
        code_fmt = QTextCharFormat()
        code_fmt.setForeground(QColor(c.code_fg))
        code_fmt.setBackground(QColor(c.code_bg))
        code_fmt.setFontFamily("monospace")
        rules.append((re.compile(r"`[^`\n]+`"), code_fmt))

        self._rules = rules

        self._code_block_fmt = QTextCharFormat()
        self._code_block_fmt.setForeground(QColor(c.code_fg))
        self._code_block_fmt.setBackground(QColor(c.code_bg))
        self._code_block_fmt.setFontFamily("monospace")

        self._fence_fmt = QTextCharFormat()
        self._fence_fmt.setForeground(QColor(c.muted))
        self._fence_fmt.setFontFamily("monospace")

    def highlightBlock(self, text: str) -> None:
        in_code = self.previousBlockState() == self._STATE_CODE_BLOCK
        stripped = text.strip()

        if stripped.startswith("```"):
            self.setFormat(0, len(text), self._fence_fmt)
            self.setCurrentBlockState(
                self._STATE_NORMAL if in_code else self._STATE_CODE_BLOCK
            )
            return

        if in_code:
            self.setFormat(0, len(text), self._code_block_fmt)
            self.setCurrentBlockState(self._STATE_CODE_BLOCK)
            return

        self.setCurrentBlockState(self._STATE_NORMAL)
        for pattern, fmt in self._rules:
            for match in pattern.finditer(text):
                start, end = match.span()
                if end > start:
                    self.setFormat(start, end - start, fmt)


class MarkdownPreviewBrowser(QTextBrowser):
    """Lightweight read-only Markdown preview browser; double-click returns to editing."""

    double_clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setOpenExternalLinks(True)
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse
        )

    def render_markdown(
        self,
        text: str,
        colors: Optional[MarkdownThemeColors] = None,
        *,
        font_size: int = 13,
        empty_hint: str = "暂无内容，双击此处或点击「编辑」开始书写…",
    ) -> None:
        html_doc = markdown_to_html(
            text,
            colors,
            font_size=font_size,
            empty_hint=empty_hint,
        )
        self.setHtml(html_doc)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            # Do not hijack double-click on a hyperlink.
            if not self.anchorAt(event.pos()):
                self.double_clicked.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)
