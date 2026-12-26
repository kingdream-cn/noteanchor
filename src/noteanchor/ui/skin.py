"""Custom image skin loading, luminance detection, caching, and card clipping helpers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple
import uuid

from PyQt5.QtCore import QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QImage, QPainterPath, QPixmap

from noteanchor.ui.theme import ThemePalette

_DARK_LUMINANCE_THRESHOLD = 132.0


def detect_image_tone(image: QImage) -> str:
    """Estimate whether an image reads best with 'dark' or 'light' foreground UI."""
    if image.isNull():
        return "light"
    sample = image.scaled(32, 32, Qt.IgnoreAspectRatio, Qt.FastTransformation).convertToFormat(
        QImage.Format_ARGB32
    )
    total = 0.0
    count = 0
    w, h = sample.width(), sample.height()
    for y in range(h):
        for x in range(w):
            c = sample.pixelColor(x, y)
            a = c.alphaF()
            # Composite transparent pixels over white so PNG stickers do not read as dark.
            r = c.red() * a + 255.0 * (1.0 - a)
            g = c.green() * a + 255.0 * (1.0 - a)
            b = c.blue() * a + 255.0 * (1.0 - a)
            total += 0.299 * r + 0.587 * g + 0.114 * b
            count += 1
    if count == 0:
        return "light"
    return "dark" if (total / count) < _DARK_LUMINANCE_THRESHOLD else "light"


def import_skin_image(
    src_path: Path,
    skins_dir: Path,
    *,
    max_dim: int = 1280,
) -> Tuple[str, str]:
    """Validate, downscale if huge, atomically copy skin image into skins_dir.

    Returns (stored_filename, detected_tone).
    """
    img = QImage(str(src_path))
    if img.isNull():
        raise ValueError("无法读取图片文件，请选择有效的 PNG / JPG / WebP 图片")

    if max(img.width(), img.height()) > max_dim:
        img = img.scaled(max_dim, max_dim, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    detected_tone = detect_image_tone(img)
    skins_dir.mkdir(parents=True, exist_ok=True)

    has_alpha = img.hasAlphaChannel()
    ext = ".png" if has_alpha else ".jpg"
    fmt = "PNG" if has_alpha else "JPG"
    quality = -1 if has_alpha else 90
    filename = f"skin_{uuid.uuid4().hex[:10]}{ext}"
    dest = skins_dir / filename
    tmp = skins_dir / f".{filename}.tmp"

    try:
        if not img.save(str(tmp), fmt, quality):
            raise ValueError("保存图片皮肤失败，请检查磁盘空间或文件权限")
        os.replace(tmp, dest)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise

    return filename, detected_tone


def resolve_skin_palette(
    base: ThemePalette,
    *,
    skin_tone: str,
    detected_tone: str,
) -> ThemePalette:
    """Build a crisp high-contrast overlay palette suited for the active image skin."""
    effective = detected_tone if skin_tone == "auto" else skin_tone
    if effective == "dark":
        return ThemePalette(
            key=base.key,
            label=base.label,
            header_bg="#1E232D",
            body_bg="#141821",
            tab_bg=base.tab_bg,
            tab_active_bg=base.tab_active_bg,
            accent=base.accent if base.is_dark else "#7AA2F7",
            text="#F8FAFC",
            muted="#CBD5E1",
            border="#465066",
            input_bg="#23293A",
            hover_bg="rgba(255, 255, 255, 0.14)",
            badge_bg="#2D3D63",
            badge_text="#BFDBFE",
            danger="#FB7185",
            is_dark=True,
        )
    return ThemePalette(
        key=base.key,
        label=base.label,
        header_bg="#FFFFFF",
        body_bg="#FFFFFF",
        tab_bg=base.tab_bg,
        tab_active_bg=base.tab_active_bg,
        accent=base.accent if not base.is_dark else "#2563EB",
        text="#0F172A",
        muted="#475569",
        border="#CBD5E1",
        input_bg="#F1F5F9",
        hover_bg="rgba(15, 23, 42, 0.08)",
        badge_bg="#DBEAFE" if base.is_dark else base.badge_bg,
        badge_text="#1D4ED8" if base.is_dark else base.badge_text,
        danger="#DC2626",
        is_dark=False,
    )


def build_cover_pixmap(source_image: QImage, target_size: QSize) -> QPixmap:
    """Scale and center-crop source_image to cover target_size cleanly."""
    tw = max(1, target_size.width())
    th = max(1, target_size.height())
    scaled = source_image.scaled(tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    sx = max(0, (scaled.width() - tw) // 2)
    sy = max(0, (scaled.height() - th) // 2)
    cropped = scaled.copy(sx, sy, tw, th)
    return QPixmap.fromImage(cropped)


def build_card_clip_path(rect: QRectF) -> QPainterPath:
    """Asymmetric rounded rectangle matching QFrame#cardContainer QSS corners."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    r_tl, r_tr, r_br, r_bl = 2.0, 12.0, 12.0, 10.0

    path = QPainterPath()
    path.moveTo(x + r_tl, y)
    path.lineTo(x + w - r_tr, y)
    path.quadTo(x + w, y, x + w, y + r_tr)
    path.lineTo(x + w, y + h - r_br)
    path.quadTo(x + w, y + h, x + w - r_br, y + h)
    path.lineTo(x + r_bl, y + h)
    path.quadTo(x, y + h, x, y + h - r_bl)
    path.lineTo(x, y + r_tl)
    path.quadTo(x, y, x + r_tl, y)
    path.closeSubpath()
    return path


def skin_veil_color(effective_dark: bool, overlay: float) -> QColor:
    alpha = max(0, min(255, int(round(overlay * 255))))
    if effective_dark:
        return QColor(18, 22, 31, alpha)
    return QColor(255, 255, 255, alpha)
