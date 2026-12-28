"""Tests for non-blocking async saves, SVG icon caching, and skipped redundant UI rebuilds."""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtWidgets import QApplication

from noteanchor import icons
from noteanchor.models import NoteTab, TodoItem, create_default_state
from noteanchor.storage import StateStorage
from noteanchor.ui.main_window import MainWindow
from noteanchor.window_manager import WindowLayerManager, detect_session


_APP = None


def _ensure_qapp() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        _APP = QApplication([])
        app = _APP
    return app


def test_storage_save_async_coalesces_and_load_flushes(tmp_path: Path) -> None:
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = state.tabs[0]
    tab.items = []

    for i in range(10):
        tab.items.append(TodoItem(text=f"Task {i}"))
        storage.save_async(state, create_backup=False)

    reloaded = storage.load().state
    assert [it.text for it in reloaded.tabs[0].items] == [f"Task {i}" for i in range(10)]


def test_svg_icon_cache_reuses_pixmaps() -> None:
    _ensure_qapp()
    icons.clear_icon_cache()
    icon1 = icons.svg_icon("check", "#2563EB", 14)
    key = ("check", "#2563EB", 14)
    assert key in icons._ICON_PIXMAP_CACHE
    first_pix = icons._ICON_PIXMAP_CACHE[key]

    icon2 = icons.svg_icon("check", "#2563EB", 14)
    assert not icon1.isNull()
    assert not icon2.isNull()
    assert icons._ICON_PIXMAP_CACHE[key] is first_pix


def test_toggle_todo_skips_stylesheet_reparse_and_tab_rebuild(tmp_path: Path, monkeypatch) -> None:
    _ensure_qapp()
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    tab = NoteTab(
        title="今日任务",
        tab_type="todo",
        color="pure",
        items=[TodoItem(text="Alpha"), TodoItem(text="Beta")],
    )
    state.tabs = [tab]
    state.active_tab_id = tab.id
    storage.save(state, create_backup=False)

    win = MainWindow(storage, state, WindowLayerManager(detect_session()))
    try:
        tab_buttons_before = win._tab_rail._container._tab_buttons()
        stylesheet_calls = 0
        orig_set_ss = win._card.setStyleSheet

        def _counting_set_ss(css: str) -> None:
            nonlocal stylesheet_calls
            stylesheet_calls += 1
            orig_set_ss(css)

        monkeypatch.setattr(win._card, "setStyleSheet", _counting_set_ss)

        win._on_toggle_todo(tab.items[0].id, True)
        assert stylesheet_calls == 0
        assert win._tab_rail._container._tab_buttons() == tab_buttons_before
        assert "1/2 已完成" in win._subtitle_label.text()
        assert storage.load().state.tabs[0].items[0].completed is True
    finally:
        win.prepare_quit()
        win.close()
