"""Tests for v0.5.5 native pure-white theme, custom image skin, and task priorities."""

from datetime import datetime
from pathlib import Path

from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    AppSettings,
    AppState,
    DEFAULT_SKIN_OVERLAY,
    MAX_SKIN_OVERLAY,
    MIN_SKIN_OVERLAY,
    NoteTab,
    ReminderConfig,
    TodoItem,
    VALID_COLORS,
    create_default_state,
)
from noteanchor.recurrence import apply_daily_reset
from noteanchor.search import search_workspace
from noteanchor.storage import StateStorage
from noteanchor.summary import build_daily_summary
from noteanchor.ui.main_window import ColorSwatchPopup, MainWindow
from noteanchor.ui.skin import detect_image_tone, import_skin_image, resolve_skin_palette
from noteanchor.ui.theme import PALETTE_ORDER, PALETTES, get_palette
from noteanchor.window_manager import WindowLayerManager, detect_session


def _local_dt(y: int, m: int, d: int, hh: int = 9, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm).astimezone()


def test_pure_palette_and_backward_compatible_settings_and_priority() -> None:
    assert "pure" in VALID_COLORS
    assert "pure" in PALETTES
    assert "pure" in PALETTE_ORDER
    assert get_palette("pure").label == "原生纯白"

    # Old v0.5.4 JSON without skin_* or priority fields loads cleanly with defaults
    raw_settings = {"x": 10, "y": 20, "width": 360, "height": 480}
    s = AppSettings.from_dict(raw_settings)
    assert s.skin_image is None
    assert s.skin_tone == "auto"
    assert s.skin_overlay == DEFAULT_SKIN_OVERLAY

    # Invalid values clamp/fallback safely
    bad = AppSettings.from_dict(
        {"skin_image": "   ", "skin_tone": "neon", "skin_overlay": 9.9}
    )
    assert bad.skin_image is None
    assert bad.skin_tone == "auto"
    assert bad.skin_overlay == MAX_SKIN_OVERLAY

    low = AppSettings.from_dict({"skin_overlay": 0.05})
    assert low.skin_overlay == MIN_SKIN_OVERLAY

    # TodoItem priority backward compat & fallback
    old_item = TodoItem.from_dict({"id": "abc", "text": "旧任务"})
    assert old_item.priority == "normal"

    bad_prio = TodoItem.from_dict({"id": "def", "text": "异常优先级", "priority": "critical"})
    assert bad_prio.priority == "normal"

    urgent = TodoItem(id="u1", text="编译原理复习", priority="urgent")
    reloaded = TodoItem.from_dict(urgent.to_dict())
    assert reloaded.priority == "urgent"


def test_skin_tone_detection_import_downscale_traversal_and_prune(tmp_path: Path) -> None:
    _app = QApplication.instance() or QApplication([])

    dark_img = QImage(2000, 1200, QImage.Format_RGB32)
    dark_img.fill(QColor("#1A2233"))
    assert detect_image_tone(dark_img) == "dark"

    light_img = QImage(400, 300, QImage.Format_RGB32)
    light_img.fill(QColor("#F4F7FB"))
    assert detect_image_tone(light_img) == "light"

    src_dark = tmp_path / "dark_big.png"
    assert dark_img.save(str(src_dark), "PNG")

    storage = StateStorage(data_dir=tmp_path / "appdata")
    filename1, tone1 = import_skin_image(src_dark, storage.ensure_skins_dir(), max_dim=1280)
    assert tone1 == "dark"
    stored_path = storage.resolve_skin_path(filename1)
    assert stored_path is not None and stored_path.is_file()
    loaded = QImage(str(stored_path))
    assert max(loaded.width(), loaded.height()) <= 1280

    # Traversal attempts must be rejected
    assert storage.resolve_skin_path("../secret.png") is None
    assert storage.resolve_skin_path("sub/skin.png") is None
    assert storage.resolve_skin_path("nonexistent.png") is None

    # Importing a second skin & pruning removes the first unused file
    src_light = tmp_path / "light.png"
    assert light_img.save(str(src_light), "PNG")
    filename2, tone2 = import_skin_image(src_light, storage.ensure_skins_dir())
    assert tone2 == "light"
    storage.prune_unused_skins(filename2)
    assert not stored_path.exists()
    assert storage.resolve_skin_path(filename2) is not None

    # Palette resolution honors auto / light / dark
    base = get_palette("pure")
    assert resolve_skin_palette(base, skin_tone="auto", detected_tone="dark").is_dark is True
    assert resolve_skin_palette(base, skin_tone="light", detected_tone="dark").is_dark is False
    assert resolve_skin_palette(base, skin_tone="dark", detected_tone="light").is_dark is True


def test_priority_rollover_search_and_summary_integration() -> None:
    now = _local_dt(2026, 12, 26, 10, 0)
    urgent = TodoItem(
        text="实验考试复习",
        priority="urgent",
        completed=True,
        completed_at=now.isoformat(),
        reminder=ReminderConfig(enabled=True, repeat="daily", time_hm="09:00"),
    )
    important = TodoItem(text="周报", priority="important", scheduled_date="2026-12-27")
    normal = TodoItem(text="整理桌面", priority="normal")
    tab = NoteTab(title="待办", tab_type="todo", items=[urgent, important, normal])
    state = AppState(last_reset_date="2026-12-25", tabs=[tab])

    # Midnight rollover preserves priority while resetting completed flag
    assert len(apply_daily_reset(state, now=now)) == 1
    assert urgent.completed is False
    assert urgent.priority == "urgent"

    # Search matches priority keywords and prefixes snippet
    urgent_hits = search_workspace(state, "紧急", now=now)
    assert len(urgent_hits) == 1
    assert urgent_hits[0].title_text == "实验考试复习"
    assert "[紧急]" in urgent_hits[0].snippet

    imp_hits = search_workspace(state, "重要", now=now)
    assert len(imp_hits) == 1
    assert "[重要]" in imp_hits[0].snippet

    # Daily summary tags urgent/important pending items without altering normal ones
    draft = build_daily_summary(state, "2026-12-26", format_mode="markdown", now=now)
    assert "- [重要] 周报" in draft.text
    assert "- [紧急] 实验考试复习" in draft.text
    assert "- 整理桌面" in draft.text
    assert "[普通]" not in draft.text


def test_mainwindow_pure_theme_skin_lifecycle_and_priority_ui(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path / "data")
    state = create_default_state()
    state.tabs[0].items = []
    state.tabs.append(NoteTab(title="随手记", tab_type="note", color="butter"))
    storage.save(state, create_backup=False)

    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))
    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    win.show()
    app.processEvents()

    # Apply pure palette to all tabs
    win._on_apply_color_all_tabs("pure")
    app.processEvents()
    assert all(t.color == "pure" for t in win.state.active_tabs())

    # Quick-add priority cycle: normal -> important -> urgent, resets to normal after adding
    tv = win._todo_view
    assert tv._target_priority == "normal"
    tv._on_cycle_target_priority()
    assert tv._target_priority == "important"
    tv._input.setText("周测评")
    tv._on_add()
    app.processEvents()
    assert tv._target_priority == "normal"

    tv._on_cycle_target_priority()
    tv._on_cycle_target_priority()
    assert tv._target_priority == "urgent"
    tv._input.setText("编译原理考试")
    tv._on_add()
    app.processEvents()

    tv._input.setText("普通任务")
    tv._on_add()
    app.processEvents()

    rows = tv._list_widget._rows_for_group("today")
    assert len(rows) == 3
    assert rows[0].property("priority") == "important"
    assert rows[1].property("priority") == "urgent"
    assert rows[2].property("priority") == "normal"
    assert rows[2]._sub_body.isHidden() is True
    assert "1 紧急" in tv._status_label.text()
    assert "1 重要" in tv._status_label.text()

    # Clicking urgent badge cycles -> important -> normal
    win._on_change_todo_priority(rows[1].item_id, "important")
    app.processEvents()
    assert state.tabs[0].items[1].priority == "important"
    assert "2 重要" in tv._status_label.text()

    # Apply dark custom skin image -> card activates skin, tone auto-detects dark
    dark_src = tmp_path / "wall.png"
    dark_img = QImage(320, 480, QImage.Format_RGB32)
    dark_img.fill(QColor("#111827"))
    assert dark_img.save(str(dark_src), "PNG")

    assert win.apply_skin_from_file(dark_src) is True
    app.processEvents()
    assert win._card.has_skin() is True
    assert win._card._detected_tone == "dark"
    assert win._card._effective_dark is True

    # Popover exposes skin controls cleanly when skin is active
    pop = ColorSwatchPopup("pure", win, has_skin=True, skin_tone="auto", skin_overlay=0.72)
    assert hasattr(pop, "_tone_buttons")
    assert set(pop._tone_buttons.keys()) == {"auto", "light", "dark"}
    pop.close()

    # Switch tone override and overlay, then clear skin back to solid mode
    win._on_skin_tone_changed("light")
    win._on_skin_overlay_commit(0.60)
    app.processEvents()
    assert win._card._effective_dark is False
    assert state.settings.skin_overlay == 0.60

    win.clear_skin_image()
    app.processEvents()
    assert win._card.has_skin() is False
    assert state.settings.skin_image is None

    win.prepare_quit()
    win.close()
