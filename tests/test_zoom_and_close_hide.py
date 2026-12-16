"""Unit and widget tests for Ctrl+Wheel zoom and direct close-to-tray hide button."""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtWidgets import QApplication

from noteanchor.models import (
    DEFAULT_FONT_SIZE,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    AppSettings,
    NoteTab,
    TodoItem,
    create_default_state,
)
from noteanchor.storage import StateStorage
from noteanchor.ui.main_window import MainWindow
from noteanchor.window_manager import WindowLayerManager, detect_session


def _make_wheel_event(
    widget,
    *,
    angle_y: int = 0,
    pixel_y: int = 0,
    ctrl: bool = True,
) -> QWheelEvent:
    local_pos = QPointF(10.0, 10.0)
    global_pos = QPointF(widget.mapToGlobal(QPoint(10, 10)))
    mods = Qt.ControlModifier if ctrl else Qt.NoModifier
    return QWheelEvent(
        local_pos,
        global_pos,
        QPoint(0, pixel_y),
        QPoint(0, angle_y),
        angle_y,
        Qt.Vertical,
        Qt.NoButton,
        mods,
    )


def _create_window(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    todo_tab = state.active_tabs()[0]
    todo_tab.items = [
        TodoItem(text=f"待办事项 {i}", note="行内备注第一行\n行内备注第二行" if i == 0 else "")
        for i in range(18)
    ]
    note_tab = state.active_tabs()[1]
    note_tab.content = "\n".join([f"# 标题 {i}\n正文段落 {i}" for i in range(30)])
    storage.save(state, create_backup=False)

    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))
    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    win.show()
    app.processEvents()
    return app, storage, state, win


def test_app_settings_font_size_bounds_and_roundtrip(tmp_path: Path) -> None:
    assert AppSettings().font_size == DEFAULT_FONT_SIZE
    assert AppSettings.from_dict({"font_size": 4}).font_size == MIN_FONT_SIZE
    assert AppSettings.from_dict({"font_size": 40}).font_size == MAX_FONT_SIZE
    assert AppSettings.from_dict({"font_size": 19}).font_size == 19

    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    state.settings.font_size = 22
    storage.save(state, create_backup=False)

    reloaded = storage.load().state
    assert reloaded.settings.font_size == 22


def test_header_close_button_hides_to_tray_and_flushes_pending(tmp_path: Path) -> None:
    app, storage, state, win = _create_window(tmp_path)
    quit_signals: list[bool] = []
    win.quit_requested.connect(lambda: quit_signals.append(True))

    # Switch to note tab and make a pending debounced note edit + debounced zoom change
    note_tab = state.active_tabs()[1]
    win._on_tab_selected(note_tab.id)
    app.processEvents()

    win._note_view._editor.setPlainText("未防抖完成就点叉号隐藏的新内容")
    assert win._note_view._debounce.isActive() is True

    win.step_font_size(2)
    assert win._zoom_save_timer.isActive() is True
    assert state.settings.font_size == DEFAULT_FONT_SIZE + 2

    # Click header close (×) button -> hides without quitting and flushes pending edits
    assert win.isVisible() is True
    win._close_btn.click()
    app.processEvents()

    assert win.isVisible() is False
    assert win._force_quit is False
    assert quit_signals == []
    assert win._note_view._debounce.isActive() is False
    assert win._zoom_save_timer.isActive() is False

    reloaded = storage.load().state
    assert reloaded.find_tab(note_tab.id).content == "未防抖完成就点叉号隐藏的新内容"
    assert reloaded.settings.font_size == DEFAULT_FONT_SIZE + 2

    # closeEvent while _force_quit is False also hides instead of quitting
    win.show()
    app.processEvents()
    win.close()
    app.processEvents()
    assert win.isVisible() is False
    assert quit_signals == []

    win.prepare_quit()
    win.close()


def test_ctrl_wheel_zoom_on_todo_note_tabrail_and_search_without_scroll_or_rebuild(
    tmp_path: Path,
) -> None:
    app, _storage, state, win = _create_window(tmp_path)
    todo_tab = state.active_tabs()[0]
    note_tab = state.active_tabs()[1]

    # 1. TodoView: inline note editor stays open & scroll position stays untouched on Ctrl+Wheel
    rows_before = win._todo_view._list_widget._rows_for_group("today")
    first_row = rows_before[0]
    first_row.start_note_editing()
    app.processEvents()
    assert first_row._note_edit_box.isVisible() is True

    todo_vbar = win._todo_view._scroll.verticalScrollBar()
    todo_vbar.setValue(40)
    app.processEvents()
    prev_scroll = todo_vbar.value()
    assert prev_scroll > 0

    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 14
    assert win._zoom_badge.isVisible() is True
    assert "14px" in win._zoom_badge.text()
    assert todo_vbar.value() == prev_scroll

    rows_after = win._todo_view._list_widget._rows_for_group("today")
    assert rows_after[0] is first_row
    assert first_row._note_edit_box.isVisible() is True

    # Zooming from inside the active inline note editor also works without losing edit state
    app.sendEvent(
        first_row._note_editor.viewport(),
        _make_wheel_event(first_row._note_editor.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 15
    assert first_row._note_edit_box.isVisible() is True

    # 2. TabRail: Ctrl+Wheel zooms instead of switching tab; plain wheel still switches tab
    app.sendEvent(
        win._tab_rail._scroll.viewport(),
        _make_wheel_event(win._tab_rail._scroll.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 16
    assert state.settings.active_tab_id == todo_tab.id

    app.sendEvent(
        win._tab_rail._scroll.viewport(),
        _make_wheel_event(win._tab_rail._scroll.viewport(), angle_y=-120, ctrl=False),
    )
    app.processEvents()
    assert state.settings.active_tab_id == note_tab.id

    # 3. NoteView edit & preview modes: Ctrl+Wheel updates editor font and preview HTML
    app.sendEvent(
        win._note_view._editor.viewport(),
        _make_wheel_event(win._note_view._editor.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 17
    assert win._note_view._editor.font().pixelSize() == 17

    win._note_view.set_preview_mode(True)
    app.processEvents()
    preview_vbar = win._note_view._preview.verticalScrollBar()
    preview_vbar.setValue(30)
    prev_preview_scroll = preview_vbar.value()

    app.sendEvent(
        win._note_view._preview.viewport(),
        _make_wheel_event(win._note_view._preview.viewport(), angle_y=-120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 16
    assert "font-size:16px" in win._note_view._preview.toHtml() or win._note_view._font_size == 16
    assert preview_vbar.value() == prev_preview_scroll

    # 4. SearchView: Ctrl+Wheel zooms font size cleanly
    win.open_search("all")
    app.processEvents()
    app.sendEvent(
        win._search_view._scroll.viewport(),
        _make_wheel_event(win._search_view._scroll.viewport(), angle_y=-120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 15

    win.prepare_quit()
    win.close()


def test_touchpad_accumulator_clamping_reset_and_summary_sync(tmp_path: Path) -> None:
    app, storage, state, win = _create_window(tmp_path)

    # Touchpad incremental pixel/angle deltas: +40, +40, +40 -> steps once on 3rd tick
    for expected in (13, 13, 14):
        app.sendEvent(
            win._todo_view._scroll.viewport(),
            _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=40, ctrl=True),
        )
        app.processEvents()
        assert state.settings.font_size == expected

    # Direction reversal resets partial accumulator
    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=60, ctrl=True),
    )
    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=-60, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == 14

    # Clamp at MAX_FONT_SIZE and MIN_FONT_SIZE
    win.set_font_size(MAX_FONT_SIZE, show_indicator=True)
    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == MAX_FONT_SIZE
    assert "最大" in win._zoom_badge.text()

    win.set_font_size(MIN_FONT_SIZE, show_indicator=True)
    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=-120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == MIN_FONT_SIZE
    assert "最小" in win._zoom_badge.text()

    # Reset back to default 13px
    win.reset_font_size()
    app.processEvents()
    assert state.settings.font_size == DEFAULT_FONT_SIZE
    assert "默认" in win._zoom_badge.text()

    # Open SummaryDialog and verify bidirectional zoom sync
    win.open_summary()
    app.processEvents()
    dlg = win._summary_dialog
    assert dlg is not None
    assert dlg._font_size == DEFAULT_FONT_SIZE

    app.sendEvent(
        dlg._editor.viewport(),
        _make_wheel_event(dlg._editor.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert dlg._font_size == 14
    assert state.settings.font_size == 14

    win.step_font_size(2)
    app.processEvents()
    assert dlg._font_size == 16

    dlg.close()
    app.processEvents()

    # After prepare_quit(), app-level wheel filter is removed and Ctrl+Wheel is a no-op
    win.prepare_quit()
    win.close()
    prev = state.settings.font_size
    app.sendEvent(
        win._todo_view._scroll.viewport(),
        _make_wheel_event(win._todo_view._scroll.viewport(), angle_y=120, ctrl=True),
    )
    app.processEvents()
    assert state.settings.font_size == prev
    assert storage.load().state.settings.font_size == prev
