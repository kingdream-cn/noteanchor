"""Pure-Python lightweight Markdown-to-HTML renderer for NoteAnchor Qt Rich Text views.

Zero external dependencies and zero PyQt5 imports so core rendering stays fast,
deterministic, and unit-testable. Supports headings, bold/italic/strikethrough,
inline & fenced code blocks, lists, task checklists, tables, blockquotes, links,
and Obsidian/GitHub-style callout cards (e.g. ``> [!note] Title``).
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import re
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class MarkdownThemeColors:
    text: str = "#1E293B"
    muted: str = "#64748B"
    accent: str = "#2484D6"
    border: str = "#CBD5E1"
    code_bg: str = "#EEF2F7"
    code_fg: str = "#0F172A"
    quote_bg: str = "#F1F5F9"
    table_header_bg: str = "#E2E8F0"
    is_dark: bool = False


_CALLOUT_STYLES = {
    "note": ("✎", "#3B82F6", "#EFF6FF", "#16243A", "#2563EB", "#60A5FA"),
    "info": ("ℹ", "#0EA5E9", "#F0F9FF", "#142738", "#0284C7", "#38BDF8"),
    "tip": ("✦", "#10B981", "#ECFDF5", "#132A24", "#059669", "#34D399"),
    "todo": ("☑", "#6366F1", "#EEF2FF", "#1C213B", "#4F46E5", "#818CF8"),
    "important": ("★", "#8B5CF6", "#F5F3FF", "#231D3A", "#7C3AED", "#A78BFA"),
    "warning": ("▲", "#F59E0B", "#FFFBEB", "#2E2515", "#D97706", "#FBBF24"),
    "caution": ("!", "#EF4444", "#FEF2F2", "#331B1F", "#DC2626", "#F87171"),
}

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)(?:\s+#+)?\s*$")
_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_FENCE_RE = re.compile(r"^\s*```([A-Za-z0-9_+-]*)\s*$")
_UL_RE = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)(\d+)\.\s+(.*)$")
_CALLOUT_HEADER_RE = re.compile(
    r"^\[!([A-Za-z]+)\](?:\s+(.*))?$"
)
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")

_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_STRIKE_RE = re.compile(r"~~(.+?)~~")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)")
_BARE_URL_RE = re.compile(r"(?<!['\"=])(https?://[^\s<>&\"']+)")


def _is_safe_url(url: str) -> bool:
    low = url.strip().lower()
    return low.startswith(("http://", "https://", "mailto:"))


def _render_inline(raw: str, theme: MarkdownThemeColors) -> str:
    """Escape HTML and apply safe Markdown inline formatting."""
    placeholders: List[str] = []

    def _stash(fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(fragment)
        return f"\x00PH{idx}\x00"

    # 1. Protect inline code first so markers inside backticks stay literal.
    def _code_sub(m: re.Match) -> str:
        code_txt = html.escape(m.group(1))
        return _stash(
            f'<code style="background-color:{theme.code_bg}; color:{theme.code_fg}; '
            f'font-family:monospace; padding:1px 4px;">{code_txt}</code>'
        )

    work = _INLINE_CODE_RE.sub(_code_sub, raw)

    # 2. Protect explicit Markdown links [label](url).
    def _link_sub(m: re.Match) -> str:
        label = html.escape(m.group(1))
        url = m.group(2).strip()
        if not _is_safe_url(url):
            return _stash(html.escape(m.group(0)))
        safe_url = html.escape(url, quote=True)
        return _stash(
            f'<a href="{safe_url}" style="color:{theme.accent}; text-decoration:none;">{label}</a>'
        )

    work = _LINK_RE.sub(_link_sub, work)

    # 3. Escape remaining raw HTML characters.
    work = html.escape(work)

    # 4. Auto-link bare URLs.
    def _bare_url_sub(m: re.Match) -> str:
        url = m.group(1)
        return _stash(
            f'<a href="{url}" style="color:{theme.accent}; text-decoration:none;">{url}</a>'
        )

    work = _BARE_URL_RE.sub(_bare_url_sub, work)

    # 5. Bold, strikethrough, italic.
    work = _BOLD_RE.sub(
        lambda m: f"<b>{m.group(1) if m.group(1) is not None else m.group(2)}</b>",
        work,
    )
    work = _STRIKE_RE.sub(
        lambda m: f'<span style="text-decoration:line-through; color:{theme.muted};">{m.group(1)}</span>',
        work,
    )
    work = _ITALIC_RE.sub(r"<i>\1</i>", work)

    # 6. Restore protected placeholders.
    for idx, frag in enumerate(placeholders):
        work = work.replace(f"\x00PH{idx}\x00", frag)
    return work


def _split_table_row(line: str) -> List[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _render_quote_block(quote_lines: List[str], theme: MarkdownThemeColors) -> str:
    if not quote_lines:
        return ""
    first = quote_lines[0].strip()
    m = _CALLOUT_HEADER_RE.match(first)
    if m:
        kind = m.group(1).lower()
        custom_title = (m.group(2) or "").strip()
        icon, accent_bar, light_bg, dark_bg, light_title, dark_title = _CALLOUT_STYLES.get(
            kind,
            _CALLOUT_STYLES["note"],
        )
        bg = dark_bg if theme.is_dark else light_bg
        title_color = dark_title if theme.is_dark else light_title
        title_text = _render_inline(custom_title or kind.upper(), theme)
        body_lines = quote_lines[1:]
        body_html = "<br/>".join(
            _render_inline(ln, theme) if ln.strip() else ""
            for ln in body_lines
        )
        body_block = (
            f'<div style="margin-top:5px; line-height:150%; color:{theme.text};">{body_html}</div>'
            if body_html
            else ""
        )
        return (
            f'<table width="100%" cellspacing="0" cellpadding="8" '
            f'style="margin:8px 0; background-color:{bg}; border:1px solid {theme.border}; '
            f'border-left:3px solid {accent_bar};">'
            f'<tr><td>'
            f'<div style="font-weight:700; color:{title_color};">{icon} {title_text}</div>'
            f"{body_block}"
            f"</td></tr></table>"
        )

    body_html = "<br/>".join(_render_inline(ln, theme) for ln in quote_lines)
    return (
        f'<table width="100%" cellspacing="0" cellpadding="7" '
        f'style="margin:6px 0; background-color:{theme.quote_bg}; '
        f'border-left:3px solid {theme.accent};">'
        f'<tr><td style="color:{theme.muted}; line-height:145%;">{body_html}</td></tr></table>'
    )


def _is_block_boundary(line: str, next_line: Optional[str]) -> bool:
    s = line.strip()
    if not s:
        return True
    if _FENCE_RE.match(line) or _HEADING_RE.match(line) or _HR_RE.match(line):
        return True
    if line.lstrip().startswith(">"):
        return True
    if _UL_RE.match(line) or _OL_RE.match(line):
        return True
    if "|" in line and next_line is not None and _TABLE_SEP_RE.match(next_line):
        return True
    return False


def markdown_to_html(
    markdown_text: str,
    theme: Optional[MarkdownThemeColors] = None,
    *,
    font_size: int = 13,
    empty_hint: str = "暂无内容，双击此处或点击「编辑」开始书写…",
) -> str:
    """Convert Markdown text into styled Qt Rich Text HTML."""
    colors = theme or MarkdownThemeColors()
    text = (markdown_text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return (
            f'<div style="color:{colors.muted}; font-size:{font_size}px; '
            f'padding:20px 6px; text-align:center;">{html.escape(empty_hint)}</div>'
        )

    lines = text.split("\n")
    n = len(lines)
    i = 0
    blocks: List[str] = []

    h_sizes = {
        1: font_size + 6,
        2: font_size + 4,
        3: font_size + 2,
        4: font_size + 1,
        5: font_size,
        6: font_size,
    }

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 1. Fenced code block
        fence_m = _FENCE_RE.match(line)
        if fence_m:
            lang = fence_m.group(1).strip()
            code_lines: List[str] = []
            i += 1
            while i < n and not _FENCE_RE.match(lines[i]):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            escaped_code = html.escape("\n".join(code_lines))
            lang_hdr = (
                f'<div style="color:{colors.muted}; font-size:{max(10, font_size - 2)}px; '
                f'margin-bottom:4px;">{html.escape(lang)}</div>'
                if lang
                else ""
            )
            blocks.append(
                f'<table width="100%" cellspacing="0" cellpadding="8" '
                f'style="margin:6px 0; background-color:{colors.code_bg}; '
                f'border:1px solid {colors.border};">'
                f"<tr><td>{lang_hdr}"
                f'<pre style="margin:0; font-family:monospace; color:{colors.code_fg}; '
                f'font-size:{max(11, font_size - 1)}px; white-space:pre-wrap;">{escaped_code}</pre>'
                f"</td></tr></table>"
            )
            continue

        # 2. Headings (# .. ######)
        h_m = _HEADING_RE.match(line)
        if h_m:
            level = len(h_m.group(1))
            content = _render_inline(h_m.group(2), colors)
            size = h_sizes[level]
            h_color = colors.accent if level >= 3 else colors.text
            border_btm = (
                f"border-bottom:1px solid {colors.border}; padding-bottom:3px;"
                if level <= 2
                else ""
            )
            blocks.append(
                f'<div style="font-size:{size}px; font-weight:700; color:{h_color}; '
                f'margin:10px 0 5px 0; {border_btm}">{content}</div>'
            )
            i += 1
            continue

        # 3. Horizontal rule
        if _HR_RE.match(line):
            blocks.append(
                f'<hr style="border:none; border-top:1px solid {colors.border}; margin:10px 0;"/>'
            )
            i += 1
            continue

        # 4. Blockquote / Callout card
        if line.lstrip().startswith(">"):
            q_lines: List[str] = []
            while i < n and lines[i].lstrip().startswith(">"):
                q_body = lines[i].lstrip()[1:]
                if q_body.startswith(" "):
                    q_body = q_body[1:]
                q_lines.append(q_body)
                i += 1
            blocks.append(_render_quote_block(q_lines, colors))
            continue

        # 5. Pipe table
        if "|" in line and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            rows: List[List[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            ths = "".join(
                f'<th align="left" style="background-color:{colors.table_header_bg}; '
                f'color:{colors.text}; border:1px solid {colors.border}; padding:5px 7px;">'
                f"{_render_inline(h, colors)}</th>"
                for h in headers
            )
            trs: List[str] = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(
                    f'<td style="border:1px solid {colors.border}; padding:4px 7px;">'
                    f"{_render_inline(cell, colors)}</td>"
                    for cell in padded[: len(headers)]
                )
                trs.append(f"<tr>{tds}</tr>")
            blocks.append(
                f'<table width="100%" cellspacing="0" cellpadding="0" '
                f'style="margin:6px 0; border-collapse:collapse; border:1px solid {colors.border};">'
                f"<tr>{ths}</tr>{''.join(trs)}</table>"
            )
            continue

        # 6. Unordered / Task list
        if _UL_RE.match(line):
            items_html: List[str] = []
            while i < n:
                ul_m = _UL_RE.match(lines[i])
                if not ul_m:
                    break
                indent_spaces = len(ul_m.group(1))
                item_raw = ul_m.group(2)
                pad_left = 14 if indent_spaces >= 2 else 0
                task_m = _TASK_RE.match(item_raw)
                if task_m:
                    done = task_m.group(1).lower() == "x"
                    body = _render_inline(task_m.group(2), colors)
                    if done:
                        items_html.append(
                            f'<div style="margin:3px 0 3px {pad_left}px; color:{colors.muted};">'
                            f'<span style="color:{colors.accent}; font-weight:700;">☑</span> '
                            f'<span style="text-decoration:line-through;">{body}</span></div>'
                        )
                    else:
                        items_html.append(
                            f'<div style="margin:3px 0 3px {pad_left}px;">'
                            f'<span style="color:{colors.accent};">☐</span> {body}</div>'
                        )
                else:
                    body = _render_inline(item_raw, colors)
                    items_html.append(
                        f'<div style="margin:3px 0 3px {pad_left}px;">'
                        f'<span style="color:{colors.accent}; font-weight:700;">•</span> {body}</div>'
                    )
                i += 1
            blocks.append(f'<div style="margin:4px 0 6px 2px; line-height:150%;">{"".join(items_html)}</div>')
            continue

        # 7. Ordered list
        if _OL_RE.match(line):
            ol_items: List[str] = []
            while i < n:
                ol_m = _OL_RE.match(lines[i])
                if not ol_m:
                    break
                indent_spaces = len(ol_m.group(1))
                num = ol_m.group(2)
                body = _render_inline(ol_m.group(3), colors)
                pad_left = 14 if indent_spaces >= 2 else 0
                ol_items.append(
                    f'<div style="margin:3px 0 3px {pad_left}px;">'
                    f'<span style="color:{colors.accent}; font-weight:600;">{num}.</span> {body}</div>'
                )
                i += 1
            blocks.append(f'<div style="margin:4px 0 6px 2px; line-height:150%;">{"".join(ol_items)}</div>')
            continue

        # 8. Paragraph (coalesce consecutive plain lines)
        para_lines: List[str] = []
        while i < n:
            nxt = lines[i + 1] if i + 1 < n else None
            if para_lines and _is_block_boundary(lines[i], nxt):
                break
            para_lines.append(_render_inline(lines[i], colors))
            i += 1
        blocks.append(
            f'<p style="margin:4px 0 7px 0; line-height:155%; color:{colors.text};">'
            f'{"<br/>".join(para_lines)}</p>'
        )

    return (
        f'<div style="color:{colors.text}; font-size:{font_size}px; line-height:150%;">'
        f"{''.join(blocks)}</div>"
    )
