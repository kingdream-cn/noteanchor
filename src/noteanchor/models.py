"""Core data models, validation, and default workspace state for NoteAnchor."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from noteanchor import SCHEMA_VERSION

VALID_TAB_TYPES = ("todo", "note")
VALID_REPEATS = ("once", "daily", "workdays", "weekly")
VALID_WINDOW_MODES = ("desktop", "pinned", "normal")
VALID_COLORS = (
    "sky",
    "lavender",
    "butter",
    "mint",
    "rose",
    "mist",
    "charcoal",
)

WEEKDAY_LABELS = ("一", "二", "三", "四", "五", "六", "日")


def new_id() -> str:
    return uuid.uuid4().hex


def local_now() -> datetime:
    return datetime.now().astimezone()


def now_iso(dt: Optional[datetime] = None) -> str:
    target = dt if dt is not None else local_now()
    if target.tzinfo is None:
        target = target.astimezone()
    return target.isoformat(timespec="seconds")


def today_local_str(dt: Optional[datetime] = None) -> str:
    target = dt if dt is not None else local_now()
    return target.strftime("%Y-%m-%d")


def _validate_hm(value: str) -> str:
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ValueError(f"Invalid HH:MM time: {value!r}")
    hour = int(value[:2])
    minute = int(value[3:])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Out of range HH:MM time: {value!r}")
    return f"{hour:02d}:{minute:02d}"


def _validate_ymd(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"Invalid date string: {value!r}")
    datetime.strptime(value, "%Y-%m-%d")
    return value


@dataclass
class ReminderConfig:
    enabled: bool = False
    repeat: str = "once"
    time_hm: str = "09:00"
    date_ymd: Optional[str] = None
    weekdays: List[int] = field(default_factory=list)
    strong: bool = False
    sound: bool = True
    last_triggered_slot: Optional[str] = None
    snooze_until: Optional[str] = None

    def is_recurring(self) -> bool:
        return self.enabled and self.repeat in ("daily", "workdays", "weekly")

    def summary_text(self) -> str:
        if not self.enabled:
            return ""
        if self.repeat == "daily":
            prefix = "每天"
        elif self.repeat == "workdays":
            prefix = "工作日"
        elif self.repeat == "weekly":
            days = sorted({d for d in self.weekdays if 0 <= d <= 6})
            if not days:
                prefix = "每周"
            else:
                prefix = "周" + "、".join(WEEKDAY_LABELS[d] for d in days)
        else:
            if self.date_ymd:
                parts = self.date_ymd.split("-")
                prefix = f"{parts[1]}-{parts[2]}" if len(parts) == 3 else self.date_ymd
            else:
                prefix = "单次"
        suffix = " · 强" if self.strong else ""
        return f"{prefix} {self.time_hm}{suffix}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": bool(self.enabled),
            "repeat": self.repeat,
            "time_hm": self.time_hm,
            "date_ymd": self.date_ymd,
            "weekdays": list(self.weekdays),
            "strong": bool(self.strong),
            "sound": bool(self.sound),
            "last_triggered_slot": self.last_triggered_slot,
            "snooze_until": self.snooze_until,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "ReminderConfig":
        if raw is None:
            return cls()
        if not isinstance(raw, dict):
            raise ValueError("ReminderConfig must be a dict")
        repeat = raw.get("repeat", "once")
        if repeat not in VALID_REPEATS:
            raise ValueError(f"Invalid repeat mode: {repeat!r}")
        time_hm = _validate_hm(raw.get("time_hm", "09:00"))
        date_ymd = _validate_ymd(raw.get("date_ymd"))
        raw_days = raw.get("weekdays", [])
        if not isinstance(raw_days, list) or any(
            not isinstance(d, int) or not (0 <= d <= 6) for d in raw_days
        ):
            raise ValueError(f"Invalid weekdays list: {raw_days!r}")
        snooze = raw.get("snooze_until")
        if snooze is not None and not isinstance(snooze, str):
            raise ValueError("snooze_until must be string or None")
        last_slot = raw.get("last_triggered_slot")
        if last_slot is not None and not isinstance(last_slot, str):
            raise ValueError("last_triggered_slot must be string or None")
        return cls(
            enabled=bool(raw.get("enabled", False)),
            repeat=repeat,
            time_hm=time_hm,
            date_ymd=date_ymd,
            weekdays=sorted(set(raw_days)),
            strong=bool(raw.get("strong", False)),
            sound=bool(raw.get("sound", True)),
            last_triggered_slot=last_slot,
            snooze_until=snooze,
        )


@dataclass
class TodoItem:
    id: str = field(default_factory=new_id)
    text: str = ""
    completed: bool = False
    completed_at: Optional[str] = None
    reminder: ReminderConfig = field(default_factory=ReminderConfig)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    deleted_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "completed": bool(self.completed),
            "completed_at": self.completed_at,
            "reminder": self.reminder.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deleted_at": self.deleted_at,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "TodoItem":
        if not isinstance(raw, dict):
            raise ValueError("TodoItem must be a dict")
        item_id = raw.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("TodoItem.id must be a non-empty string")
        text = raw.get("text")
        if not isinstance(text, str):
            raise ValueError("TodoItem.text must be a string")
        created_at = raw.get("created_at") or now_iso()
        updated_at = raw.get("updated_at") or created_at
        if not isinstance(created_at, str) or not isinstance(updated_at, str):
            raise ValueError("TodoItem timestamps must be strings")
        return cls(
            id=item_id,
            text=text,
            completed=bool(raw.get("completed", False)),
            completed_at=raw.get("completed_at") if isinstance(raw.get("completed_at"), str) else None,
            reminder=ReminderConfig.from_dict(raw.get("reminder")),
            created_at=created_at,
            updated_at=updated_at,
            deleted_at=raw.get("deleted_at") if isinstance(raw.get("deleted_at"), str) else None,
        )


@dataclass
class NoteTab:
    id: str = field(default_factory=new_id)
    title: str = "未命名便签"
    tab_type: str = "todo"
    color: str = "sky"
    content: str = ""
    items: List[TodoItem] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    deleted_at: Optional[str] = None

    def active_items(self) -> List[TodoItem]:
        return [it for it in self.items if it.deleted_at is None]

    def reorder_active_items(self, ordered_ids: List[str]) -> bool:
        """Reorder active items by the given ID list while preserving deleted tombstones."""
        active = self.active_items()
        if not active:
            return False
        by_id = {it.id: it for it in active}
        seen: set[str] = set()
        reordered_active: List[TodoItem] = []
        for item_id in ordered_ids:
            if item_id in by_id and item_id not in seen:
                reordered_active.append(by_id[item_id])
                seen.add(item_id)
        for it in active:
            if it.id not in seen:
                reordered_active.append(it)
        if [it.id for it in reordered_active] == [it.id for it in active]:
            return False
        tombstones = [it for it in self.items if it.deleted_at is not None]
        self.items = reordered_active + tombstones
        self.updated_at = now_iso()
        return True

    def restore_items(self, item_ids: List[str]) -> int:
        """Restore soft-deleted todo items by ID. Returns number of restored items."""
        if not item_ids:
            return 0
        target = set(item_ids)
        restored = 0
        ts = now_iso()
        for it in self.items:
            if it.id in target and it.deleted_at is not None:
                it.deleted_at = None
                it.updated_at = ts
                restored += 1
        if restored:
            self.updated_at = ts
        return restored

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "tab_type": self.tab_type,
            "color": self.color,
            "content": self.content,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deleted_at": self.deleted_at,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NoteTab":
        if not isinstance(raw, dict):
            raise ValueError("NoteTab must be a dict")
        tab_id = raw.get("id")
        if not isinstance(tab_id, str) or not tab_id.strip():
            raise ValueError("NoteTab.id must be a non-empty string")
        title = raw.get("title")
        if not isinstance(title, str):
            raise ValueError("NoteTab.title must be a string")
        tab_type = raw.get("tab_type", "todo")
        if tab_type not in VALID_TAB_TYPES:
            raise ValueError(f"Invalid tab_type: {tab_type!r}")
        color = raw.get("color", "sky")
        if color not in VALID_COLORS:
            color = "sky"
        content = raw.get("content", "")
        if not isinstance(content, str):
            raise ValueError("NoteTab.content must be a string")
        raw_items = raw.get("items", [])
        if not isinstance(raw_items, list):
            raise ValueError("NoteTab.items must be a list")
        items = [TodoItem.from_dict(x) for x in raw_items]
        created_at = raw.get("created_at") or now_iso()
        updated_at = raw.get("updated_at") or created_at
        if not isinstance(created_at, str) or not isinstance(updated_at, str):
            raise ValueError("NoteTab timestamps must be strings")
        return cls(
            id=tab_id,
            title=title,
            tab_type=tab_type,
            color=color,
            content=content,
            items=items,
            created_at=created_at,
            updated_at=updated_at,
            deleted_at=raw.get("deleted_at") if isinstance(raw.get("deleted_at"), str) else None,
        )


@dataclass
class AppSettings:
    x: int = 90
    y: int = 90
    width: int = 356
    height: int = 480
    window_mode: str = "desktop"
    locked: bool = False
    opacity: float = 0.96
    font_size: int = 13
    sound_enabled: bool = True
    active_tab_id: Optional[str] = None
    wayland_notice_dismissed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "x": int(self.x),
            "y": int(self.y),
            "width": int(self.width),
            "height": int(self.height),
            "window_mode": self.window_mode,
            "locked": bool(self.locked),
            "opacity": round(float(self.opacity), 2),
            "font_size": int(self.font_size),
            "sound_enabled": bool(self.sound_enabled),
            "active_tab_id": self.active_tab_id,
            "wayland_notice_dismissed": bool(self.wayland_notice_dismissed),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "AppSettings":
        if raw is None:
            return cls()
        if not isinstance(raw, dict):
            raise ValueError("AppSettings must be a dict")
        window_mode = raw.get("window_mode", "desktop")
        if window_mode not in VALID_WINDOW_MODES:
            window_mode = "desktop"
        opacity = float(raw.get("opacity", 0.96))
        opacity = max(0.55, min(1.0, opacity))
        font_size = int(raw.get("font_size", 13))
        font_size = max(11, min(18, font_size))
        width = max(280, min(900, int(raw.get("width", 356))))
        height = max(300, min(1200, int(raw.get("height", 480))))
        x = int(raw.get("x", 90))
        y = int(raw.get("y", 90))
        active_tab_id = raw.get("active_tab_id")
        if active_tab_id is not None and not isinstance(active_tab_id, str):
            active_tab_id = None
        return cls(
            x=x,
            y=y,
            width=width,
            height=height,
            window_mode=window_mode,
            locked=bool(raw.get("locked", False)),
            opacity=opacity,
            font_size=font_size,
            sound_enabled=bool(raw.get("sound_enabled", True)),
            active_tab_id=active_tab_id,
            wayland_notice_dismissed=bool(raw.get("wayland_notice_dismissed", False)),
        )


@dataclass
class AppState:
    schema_version: int = SCHEMA_VERSION
    last_reset_date: str = field(default_factory=today_local_str)
    settings: AppSettings = field(default_factory=AppSettings)
    tabs: List[NoteTab] = field(default_factory=list)
    updated_at: str = field(default_factory=now_iso)

    def active_tabs(self) -> List[NoteTab]:
        return [t for t in self.tabs if t.deleted_at is None]

    def reorder_active_tabs(self, ordered_ids: List[str]) -> bool:
        """Reorder active tabs by ID while preserving deleted tab tombstones."""
        active = self.active_tabs()
        if not active:
            return False
        by_id = {t.id: t for t in active}
        seen: set[str] = set()
        reordered: List[NoteTab] = []
        for tab_id in ordered_ids:
            if tab_id in by_id and tab_id not in seen:
                reordered.append(by_id[tab_id])
                seen.add(tab_id)
        for tab in active:
            if tab.id not in seen:
                reordered.append(tab)
        if [t.id for t in reordered] == [t.id for t in active]:
            return False
        tombstones = [t for t in self.tabs if t.deleted_at is not None]
        self.tabs = reordered + tombstones
        self.updated_at = now_iso()
        return True

    def find_tab(self, tab_id: Optional[str]) -> Optional[NoteTab]:
        if not tab_id:
            return None
        for tab in self.active_tabs():
            if tab.id == tab_id:
                return tab
        return None

    def find_item(self, tab_id: str, item_id: str) -> Optional[TodoItem]:
        tab = self.find_tab(tab_id)
        if not tab:
            return None
        for item in tab.active_items():
            if item.id == item_id:
                return item
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": int(self.schema_version),
            "last_reset_date": self.last_reset_date,
            "settings": self.settings.to_dict(),
            "tabs": [tab.to_dict() for tab in self.tabs],
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "AppState":
        if not isinstance(raw, dict):
            raise ValueError("Root JSON payload must be an object")
        schema_version = raw.get("schema_version")
        if not isinstance(schema_version, int) or schema_version < 1:
            raise ValueError(f"Invalid schema_version: {schema_version!r}")
        last_reset_date = raw.get("last_reset_date")
        if last_reset_date is None:
            last_reset_date = today_local_str()
        else:
            _validate_ymd(last_reset_date)
        raw_tabs = raw.get("tabs")
        if not isinstance(raw_tabs, list):
            raise ValueError("tabs must be a list")
        tabs = [NoteTab.from_dict(t) for t in raw_tabs]
        settings = AppSettings.from_dict(raw.get("settings"))
        updated_at = raw.get("updated_at") or now_iso()
        if not isinstance(updated_at, str):
            raise ValueError("updated_at must be a string")
        state = cls(
            schema_version=schema_version,
            last_reset_date=last_reset_date,
            settings=settings,
            tabs=tabs,
            updated_at=updated_at,
        )
        active = state.active_tabs()
        if not active:
            default_tab = NoteTab(title="今日任务", tab_type="todo", color="sky")
            state.tabs.append(default_tab)
            state.settings.active_tab_id = default_tab.id
        elif state.find_tab(state.settings.active_tab_id) is None:
            state.settings.active_tab_id = active[0].id
        return state


def create_default_state() -> AppState:
    ts = now_iso()
    todo_tab = NoteTab(
        title="今日任务",
        tab_type="todo",
        color="sky",
        items=[
            TodoItem(
                text="整理今日核心工作计划（点击右侧铃铛可设每日提醒）",
                reminder=ReminderConfig(
                    enabled=True,
                    repeat="workdays",
                    time_hm="09:30",
                    strong=False,
                    sound=True,
                ),
                created_at=ts,
                updated_at=ts,
            ),
            TodoItem(
                text="双击任务文字即可直接编辑，回车快速新增下一条",
                created_at=ts,
                updated_at=ts,
            ),
        ],
        created_at=ts,
        updated_at=ts,
    )
    note_tab = NoteTab(
        title="随手记",
        tab_type="note",
        color="lavender",
        content=(
            "欢迎使用 NoteAnchor 锚记！\n\n"
            "• 点击顶部图钉可在「贴桌面底层 / 悬浮置顶」之间切换\n"
            "• 点击锁图标可锁定窗口位置，防止误拖拽\n"
            "• 点击左侧 + 可随时新建「待办清单」或「普通便签」\n"
            "• 顶部系统托盘可随时呼出/隐藏，并支持开关开机自启"
        ),
        created_at=ts,
        updated_at=ts,
    )
    settings = AppSettings(active_tab_id=todo_tab.id)
    return AppState(
        schema_version=SCHEMA_VERSION,
        last_reset_date=today_local_str(),
        settings=settings,
        tabs=[todo_tab, note_tab],
        updated_at=ts,
    )
