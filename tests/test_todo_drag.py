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

    rows = view._list_widget._rows_for_group(False)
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
