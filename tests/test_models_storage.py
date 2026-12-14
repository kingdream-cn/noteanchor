"""Tests for data models, schema validation, atomic storage, backups, and auto-recovery."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from noteanchor.models import AppState, NoteTab, ReminderConfig, TodoItem, create_default_state
from noteanchor.storage import StateStorage


def test_default_state_roundtrip() -> None:
    state = create_default_state()
    payload = state.to_dict()
    parsed = AppState.from_dict(payload)
    assert parsed.schema_version == state.schema_version
    assert len(parsed.active_tabs()) == 2
    assert parsed.active_tabs()[0].tab_type == "todo"
    assert parsed.active_tabs()[1].tab_type == "note"


def test_schema_validation_rejects_bad_payloads() -> None:
    with pytest.raises(ValueError):
        AppState.from_dict(["not", "a", "dict"])

    with pytest.raises(ValueError):
        AppState.from_dict({"schema_version": 0, "tabs": []})

    with pytest.raises(ValueError):
        AppState.from_dict({"schema_version": 1, "tabs": "invalid"})

    with pytest.raises(ValueError):
        ReminderConfig.from_dict({"enabled": True, "repeat": "daily", "time_hm": "25:99"})


def test_atomic_save_and_corrupted_json_auto_recovery(tmp_path: Path) -> None:
    storage = StateStorage(data_dir=tmp_path)

    # First load creates fresh state
    first = storage.load()
    assert first.created_fresh is True
    assert storage.data_file.is_file()

    # Mutate and force backup snapshot
    state = first.state
    todo_tab = state.active_tabs()[0]
    todo_tab.items.append(TodoItem(text="重要每日例会"))
    storage.save(state, force_backup=True)

    # Save one more update so backup captures the "重要每日例会" snapshot
    todo_tab.items.append(TodoItem(text="最新一条"))
    storage.save(state, force_backup=True)

    backups = list(storage.backup_dir.glob("data_*.json"))
    assert len(backups) >= 2

    # Simulate truncated/corrupted primary data.json
    storage.data_file.write_text('{"schema_version": 1, "tabs": [BROKEN', encoding="utf-8")

    recovered = storage.load()
    assert recovered.recovered_from is not None
    assert recovered.corrupted_backup is not None
    assert recovered.corrupted_backup.is_file()

    # Recovered state must contain the backed-up item and primary file must now be valid JSON
    recovered_texts = [it.text for it in recovered.state.active_tabs()[0].active_items()]
    assert "重要每日例会" in recovered_texts
    assert json.loads(storage.data_file.read_text(encoding="utf-8"))["schema_version"] == 1


def test_corrupted_schema_falls_back_to_older_valid_backup(tmp_path: Path) -> None:
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    state.active_tabs()[0].title = "安全快照"
    storage.save(state, create_backup=False)

    # Trigger backup of "安全快照"
    state.active_tabs()[0].title = "新标题"
    storage.save(state, force_backup=True)

    # Corrupt primary with valid JSON syntax but invalid schema
    storage.data_file.write_text(json.dumps({"schema_version": 1, "tabs": 12345}), encoding="utf-8")

    res = storage.load()
    assert res.recovered_from is not None
    assert res.state.active_tabs()[0].title == "安全快照"


def test_export_and_import_backup(tmp_path: Path) -> None:
    storage = StateStorage(data_dir=tmp_path / "data")
    state = storage.load().state
    state.tabs.append(NoteTab(title="导入测试页", tab_type="note", content="hello anchor"))

    exported = tmp_path / "export.json"
    storage.export_json(state, exported)
    assert exported.is_file()

    # Wipe current tabs in storage, then import back
    fresh_storage = StateStorage(data_dir=tmp_path / "other")
    fresh_storage.load()
    imported = fresh_storage.import_json(exported)
    titles = [t.title for t in imported.active_tabs()]
    assert "导入测试页" in titles
    # Importing must snapshot previous state first
    assert len(list(fresh_storage.backup_dir.glob("data_*.json"))) >= 1


def test_reorder_active_items_preserves_order_and_tombstones(tmp_path: Path) -> None:
    a = TodoItem(text="1.第一项")
    b = TodoItem(text="2.第二项")
    c = TodoItem(text="3.第三项")
    deleted = TodoItem(text="已删除", deleted_at="2026-12-14T10:00:00+08:00")
    tab = NoteTab(title="今日任务", tab_type="todo", items=[a, b, c, deleted])

    changed = tab.reorder_active_items([c.id, a.id, b.id])
    assert changed is True
    assert [it.id for it in tab.active_items()] == [c.id, a.id, b.id]
    assert len(tab.items) == 4 and tab.items[-1].id == deleted.id

    # Reordering to the exact same sequence is a no-op
    assert tab.reorder_active_items([c.id, a.id, b.id]) is False

    # Persists cleanly through storage roundtrip
    storage = StateStorage(data_dir=tmp_path)
    state = AppState(tabs=[tab])
    storage.save(state, create_backup=False)
    loaded = storage.load().state
    assert [it.text for it in loaded.active_tabs()[0].active_items()] == [
        "3.第三项",
        "1.第一项",
        "2.第二项",
    ]


def test_restore_deleted_items_and_reorder_tabs() -> None:
    a = TodoItem(text="任务A")
    b = TodoItem(text="任务B", deleted_at="2026-12-14T13:00:00+08:00")
    t1 = NoteTab(title="页1", tab_type="todo", items=[a, b])
    t2 = NoteTab(title="页2", tab_type="note")
    t3 = NoteTab(title="页3", tab_type="todo")
    t_del = NoteTab(title="已删页", tab_type="note", deleted_at="2026-12-14T12:00:00+08:00")

    assert len(t1.active_items()) == 1
    restored = t1.restore_items([b.id])
    assert restored == 1
    assert [it.id for it in t1.active_items()] == [a.id, b.id]

    state = AppState(tabs=[t1, t2, t3, t_del])
    assert state.reorder_active_tabs([t3.id, t1.id, t2.id]) is True
    assert [t.id for t in state.active_tabs()] == [t3.id, t1.id, t2.id]
    assert state.tabs[-1].id == t_del.id
    assert state.reorder_active_tabs([t3.id, t1.id, t2.id]) is False
