"""End-to-end pointer drag-and-drop reordering tests for TodoView."""

from __future__ import annotations

from PyQt5.QtCore import QEvent, QPoint, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication

from noteanchor.models import NoteTab, TodoItem
from noteanchor.ui.theme import get_palette
from noteanchor.ui.todo_view import TodoView


def test_pointer_drag_reorders_pending_items() -> None:
    app = QApplication.instance() or QApplication([])
    view = TodoView()
    a = TodoItem(text="1.两道算法题")
    b = TodoItem(text="2.整理第七周测试题")
    c = TodoItem(text="3.了解元创兴的比赛")
    tab = NoteTab(title="今日任务", tab_type="todo", items=[a, b, c])

    view.resize(340, 420)
    view.render_tab(tab, get_palette("lavender"))
    view.show()
    app.processEvents()

    emitted: list[list[str]] = []
    view.items_reordered.connect(emitted.append)

    rows = view._list_widget._rows_for_group("today")
    assert [r.item_id for r in rows] == [a.id, b.id, c.id]

    # Drag row 3 (c) by its text label up to the top of row 1 (a)
    row_c = rows[2]
    row_a = rows[0]
    start_local = QPoint(8, 8)
    start_global = row_c._label.mapToGlobal(start_local)
    mid_global = start_global - QPoint(0, 20)
    end_global = row_a.mapToGlobal(QPoint(10, 2))

    press = QMouseEvent(
        QEvent.MouseButtonPress,
        start_local,
        start_global,
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(row_c._label, press)

    move_trigger = QMouseEvent(
        QEvent.MouseMove,
        row_c._label.mapFromGlobal(mid_global),
        mid_global,
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    app.sendEvent(row_c._label, move_trigger)
    assert view._list_widget._dragging_row is row_c

    move_top = QMouseEvent(
        QEvent.MouseMove,
        view._list_widget.mapFromGlobal(end_global),
        end_global,
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    view._list_widget.mouseMoveEvent(move_top)

    release = QMouseEvent(
        QEvent.MouseButtonRelease,
        view._list_widget.mapFromGlobal(end_global),
        end_global,
        Qt.LeftButton,
        Qt.NoButton,
        Qt.NoModifier,
    )
    view._list_widget.mouseReleaseEvent(release)
    app.processEvents()

    assert emitted == [[c.id, a.id, b.id]]
    view.close()


def test_tab_rail_pointer_drag_and_wheel_switch() -> None:
    from noteanchor.ui.tab_rail import TabRail

    app = QApplication.instance() or QApplication([])
    t1 = NoteTab(title="标签1", tab_type="todo", color="sky")
    t2 = NoteTab(title="标签2", tab_type="note", color="lavender")
    t3 = NoteTab(title="标签3", tab_type="todo", color="butter")

    rail = TabRail()
    rail.resize(320, 36)
    rail.set_tabs([t1, t2, t3], t1.id)
    rail.show()
    app.processEvents()

    # Wheel down switches from t1 -> t2
    selected: list[str] = []
    rail.tab_selected.connect(selected.append)
    assert rail._switch_by_wheel(-120) is True
    assert selected == [t2.id]

    # Horizontal pointer drag t3 left before t1
    reordered: list[list[str]] = []
    rail.tabs_reordered.connect(reordered.append)

    buttons = rail._container._tab_buttons()
    assert [b.tab_id for b in buttons] == [t1.id, t2.id, t3.id]
    btn3, btn1 = buttons[2], buttons[0]

    start_local = QPoint(10, 10)
    start_global = btn3.mapToGlobal(start_local)
    mid_global = start_global - QPoint(20, 0)
    end_global = btn1.mapToGlobal(QPoint(2, 10))

    app.sendEvent(
        btn3,
        QMouseEvent(
            QEvent.MouseButtonPress,
            start_local,
            start_global,
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
    )
    app.sendEvent(
        btn3,
        QMouseEvent(
            QEvent.MouseMove,
            btn3.mapFromGlobal(mid_global),
            mid_global,
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
    )
    assert rail._container._dragging_btn is btn3

    rail._container.mouseMoveEvent(
        QMouseEvent(
            QEvent.MouseMove,
            rail._container.mapFromGlobal(end_global),
            end_global,
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
    )
    rail._container.mouseReleaseEvent(
        QMouseEvent(
            QEvent.MouseButtonRelease,
            rail._container.mapFromGlobal(end_global),
            end_global,
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
    )
    app.processEvents()

    assert reordered == [[t3.id, t1.id, t2.id]]
    rail.close()


def test_undo_toast_bar_restores_deleted_todo(tmp_path) -> None:
    from noteanchor.models import create_default_state
    from noteanchor.storage import StateStorage
    from noteanchor.ui.main_window import MainWindow
    from noteanchor.window_manager import WindowLayerManager, detect_session

    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    storage.save(state, create_backup=False)
    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))

    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    tab = state.active_tabs()[0]
    initial_ids = [it.id for it in tab.active_items()]
    target_id = initial_ids[0]

    # Delete first item -> undo bar becomes visible
    win._on_delete_todo(target_id)
    assert target_id not in [it.id for it in tab.active_items()]
    assert not win._undo_bar.isHidden()

    # Click Undo -> item restored!
    win._on_undo_delete()
    assert target_id in [it.id for it in tab.active_items()]
    assert win._undo_bar.isHidden()
    win.prepare_quit()
    win.close()
