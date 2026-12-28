"""Crisp embedded SVG vector icons for NoteAnchor."""

from __future__ import annotations

from typing import Dict, Tuple

from PyQt5.QtCore import QByteArray, QRectF, Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

APP_LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4F7DF3"/>
      <stop offset="100%" stop-color="#6C5CE7"/>
    </linearGradient>
    <linearGradient id="fold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#A8C5FF"/>
      <stop offset="100%" stop-color="#DCE8FF"/>
    </linearGradient>
  </defs>
  <path d="M12 6 H52 Q58 6 58 12 V44 L44 58 H12 Q6 58 6 52 V12 Q6 6 12 6 Z" fill="url(#bg)"/>
  <path d="M44 58 V47 Q44 44 47 44 H58 Z" fill="url(#fold)"/>
  <g fill="none" stroke="#FFFFFF" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="31" cy="19.5" r="4"/>
    <line x1="31" y1="23.5" x2="31" y2="45"/>
    <line x1="23.5" y1="29.5" x2="38.5" y2="29.5"/>
    <path d="M19 37 C19 43.5 24.4 47 31 47 C37.6 47 43 43.5 43 37"/>
    <polyline points="16.5,39.5 19,36.5 22,39"/>
    <polyline points="40,39 43,36.5 45.5,39.5"/>
  </g>
</svg>
"""

_ICON_TEMPLATES = {
    "anchor": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="12" cy="5" r="2.2"/>
      <line x1="12" y1="7.2" x2="12" y2="20"/>
      <line x1="8" y1="11" x2="16" y2="11"/>
      <path d="M5 14a7 7 0 0 0 14 0"/>
    </svg>""",
    "pin": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 17v5"/>
      <path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16h14v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>
    </svg>""",
    "lock": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="4" y="11" width="16" height="10" rx="2"/>
      <path d="M8 11V7a4 4 0 0 1 8 0v4"/>
    </svg>""",
    "unlock": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="4" y="11" width="16" height="10" rx="2"/>
      <path d="M8 11V7a4 4 0 0 1 7.6-1.6"/>
    </svg>""",
    "palette": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="13.5" cy="6.5" r="1" fill="{color}"/>
      <circle cx="17.5" cy="10.5" r="1" fill="{color}"/>
      <circle cx="8.5" cy="7.5" r="1" fill="{color}"/>
      <circle cx="6.5" cy="12.5" r="1" fill="{color}"/>
      <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c1.1 0 2-.9 2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.4 0-1.1.9-2 2-2h2.4c3 0 5.6-2.5 5.6-5.6C22 5.4 17.5 2 12 2z"/>
    </svg>""",
    "menu": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <line x1="4" y1="6" x2="20" y2="6"/>
      <line x1="4" y1="12" x2="20" y2="12"/>
      <line x1="4" y1="18" x2="20" y2="18"/>
    </svg>""",
    "plus": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round">
      <line x1="12" y1="5" x2="12" y2="19"/>
      <line x1="5" y1="12" x2="19" y2="12"/>
    </svg>""",
    "bell": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/>
      <path d="M13.73 21a2 2 0 0 1-3.46 0"/>
    </svg>""",
    "bell_filled": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/>
      <path d="M13.73 21a2 2 0 0 1-3.46 0" fill="none"/>
    </svg>""",
    "checklist": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="4 7 6.5 9.5 10.5 5"/>
      <line x1="13" y1="7" x2="20" y2="7"/>
      <polyline points="4 16.5 6.5 19 10.5 14.5"/>
      <line x1="13" y1="17" x2="20" y2="17"/>
    </svg>""",
    "note": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
      <line x1="5" y1="7" x2="19" y2="7"/>
      <line x1="5" y1="12" x2="19" y2="12"/>
      <line x1="5" y1="17" x2="14" y2="17"/>
    </svg>""",
    "close": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round">
      <line x1="6" y1="6" x2="18" y2="18"/>
      <line x1="18" y1="6" x2="6" y2="18"/>
    </svg>""",
    "trash": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="3 6 5 6 21 6"/>
      <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
      <path d="M10 11v6"/>
      <path d="M14 11v6"/>
    </svg>""",
    "check": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="4 12.5 9.5 18 20 6.5"/>
    </svg>""",
    "grip": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{color}">
      <circle cx="9" cy="6" r="1.6"/>
      <circle cx="15" cy="6" r="1.6"/>
      <circle cx="9" cy="12" r="1.6"/>
      <circle cx="15" cy="12" r="1.6"/>
      <circle cx="9" cy="18" r="1.6"/>
      <circle cx="15" cy="18" r="1.6"/>
    </svg>""",
    "search": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="11" cy="11" r="7"/>
      <line x1="20" y1="20" x2="16.2" y2="16.2"/>
    </svg>""",
    "undo": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="9 14 4 9 9 4"/>
      <path d="M20 20v-7a4 4 0 0 0-4-4H4"/>
    </svg>""",
    "summary": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <line x1="8" y1="13" x2="16" y2="13"/>
      <line x1="8" y1="17" x2="13" y2="17"/>
    </svg>""",
    "copy": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="9" y="9" width="13" height="13" rx="2"/>
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
    </svg>""",
    "refresh": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <polyline points="23 4 23 10 17 10"/>
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
    </svg>""",
    "progress": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <line x1="4" y1="7" x2="20" y2="7"/>
      <circle cx="14" cy="7" r="2.2" fill="{color}"/>
      <line x1="4" y1="17" x2="20" y2="17"/>
      <circle cx="9" cy="17" r="2.2" fill="{color}"/>
    </svg>""",
    "progress_active": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="3" y="6" width="18" height="12" rx="3"/>
      <rect x="5.5" y="8.5" width="9" height="7" rx="1.5" fill="{color}" stroke="none"/>
    </svg>""",
    "calendar": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="3" y="5" width="18" height="16" rx="2"/>
      <line x1="16" y1="3" x2="16" y2="7"/>
      <line x1="8" y1="3" x2="8" y2="7"/>
      <line x1="3" y1="10" x2="21" y2="10"/>
    </svg>""",
    "eye": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/>
      <circle cx="12" cy="12" r="3"/>
    </svg>""",
    "edit": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 20h9"/>
      <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>
    </svg>""",
    "update": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="12" cy="12" r="9"/>
      <polyline points="8.5 12 12 8.5 15.5 12"/>
      <line x1="12" y1="15.5" x2="12" y2="8.5"/>
    </svg>""",
    "update_badge": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="11.5" cy="12.5" r="8.5"/>
      <polyline points="8.2 12.5 11.5 9.2 14.8 12.5"/>
      <line x1="11.5" y1="15.8" x2="11.5" y2="9.2"/>
      <circle cx="19" cy="5.5" r="3.4" fill="#EF4444" stroke="#FFFFFF" stroke-width="1.2"/>
    </svg>""",
}


def render_svg_pixmap(svg_xml: str, size: int = 24) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def app_icon(size: int = 64) -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, size):
        icon.addPixmap(render_svg_pixmap(APP_LOGO_SVG, s))
    return icon


_ICON_PIXMAP_CACHE: Dict[Tuple[str, str, int], QPixmap] = {}
_MAX_ICON_CACHE = 128


def clear_icon_cache() -> None:
    _ICON_PIXMAP_CACHE.clear()


def svg_icon(name: str, color: str = "#475569", size: int = 18) -> QIcon:
    sz = int(size)
    key = (name, color, sz)
    cached = _ICON_PIXMAP_CACHE.get(key)
    if cached is not None:
        return QIcon(cached)
    template = _ICON_TEMPLATES[name]
    svg_xml = template.format(color=color)
    pixmap = render_svg_pixmap(svg_xml, sz)
    if len(_ICON_PIXMAP_CACHE) >= _MAX_ICON_CACHE:
        _ICON_PIXMAP_CACHE.clear()
    _ICON_PIXMAP_CACHE[key] = pixmap
    return QIcon(pixmap)
