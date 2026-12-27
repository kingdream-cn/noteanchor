"""Core data models, validation, and default workspace state for NoteAnchor."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import uuid

from noteanchor import SCHEMA_VERSION

VALID_TAB_TYPES = ("todo", "note")
VALID_REPEATS = ("once", "daily", "workdays", "weekly")
VALID_PROGRESS_MODES = ("percent", "steps")
VALID_WINDOW_MODES = ("desktop", "pinned", "normal")
MIN_FONT_SIZE = 10
MAX_FONT_SIZE = 24
DEFAULT_FONT_SIZE = 13
VALID_COLORS = (
    "pure",
    "sky",
    "lavender",
    "butter",
    "mint",
    "rose",
    "mist",
    "charcoal",
)
VALID_PRIORITIES = ("normal", "important", "urgent")
PRIORITY_LABELS = {
    "normal": "普通",
    "important": "重要",
    "urgent": "紧急",
}
VALID_SKIN_TONES = ("auto", "light", "dark")
MIN_SKIN_OVERLAY = 0.35
MAX_SKIN_OVERLAY = 0.92
DEFAULT_SKIN_OVERLAY = 0.72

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


def format_scheduled_short(
    date_ymd: Optional[str],
    today_ymd: Optional[str] = None,
) -> str:
    """Compact label for the quick-add date toggle button (今日 / 明日 / 后天 / MM-DD)."""
    if not date_ymd:
        return "今日"
    ref_str = today_ymd or today_local_str()
    if date_ymd <= ref_str:
        return "今日"
    try:
        target_d = datetime.strptime(date_ymd, "%Y-%m-%d").date()
        ref_d = datetime.strptime(ref_str, "%Y-%m-%d").date()
    except ValueError:
        return date_ymd[-5:]
    delta = (target_d - ref_d).days
    if delta == 1:
        return "明日"
    if delta == 2:
        return "后天"
    return target_d.strftime("%m-%d")


def format_scheduled_badge(
    date_ymd: str,
    today_ymd: Optional[str] = None,
) -> str:
    """Readable badge for future scheduled tasks (明日 12-16 / 后天 12-17 / 12-18 周五)."""
    ref_str = today_ymd or today_local_str()
    try:
        target_d = datetime.strptime(date_ymd, "%Y-%m-%d").date()
        ref_d = datetime.strptime(ref_str, "%Y-%m-%d").date()
    except ValueError:
        return date_ymd
    delta = (target_d - ref_d).days
    md = target_d.strftime("%m-%d")
    wd = WEEKDAY_LABELS[target_d.weekday()]
    if delta == 1:
        return f"明日 {md}"
    if delta == 2:
        return f"后天 {md}"
    if target_d.year == ref_d.year:
        return f"{md} 周{wd}"
    return f"{date_ymd} 周{wd}"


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
class ProgressConfig:
    enabled: bool = False
    mode: str = "percent"  # "percent" (0..100) or "steps" (current / target)
    current: int = 0
    target: int = 100
    unit: str = ""
    last_updated_date: Optional[str] = None

    def normalized_target(self) -> int:
        if self.mode == "percent":
            return 100
        return max(1, min(9999, int(self.target)))

    def normalized_current(self) -> int:
        t = self.normalized_target()
        return max(0, min(t, int(self.current)))

    def percent(self) -> int:
        if not self.enabled:
            return 0
        t = self.normalized_target()
        c = self.normalized_current()
        if c <= 0:
            return 0
        if c >= t:
            return 100
        return max(1, min(99, int(round(c * 100 / t))))

    def is_complete(self) -> bool:
        return self.enabled and self.normalized_current() >= self.normalized_target()

    def compact_label(self) -> str:
        if not self.enabled:
            return ""
        c = self.normalized_current()
        t = self.normalized_target()
        if self.mode == "steps":
            unit = self.unit.strip()
            return f"{c}/{t}{unit}"
        return f"{self.percent()}%"

    def summary_label(self) -> str:
        if not self.enabled:
            return ""
        if self.mode == "steps":
            unit = self.unit.strip()
            return f"{self.normalized_current()}/{self.normalized_target()}{unit} · {self.percent()}%"
        return f"{self.percent()}%"

    def step_delta(self) -> int:
        return 10 if self.mode == "percent" else 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": bool(self.enabled),
            "mode": self.mode,
            "current": self.normalized_current(),
            "target": self.normalized_target(),
            "unit": self.unit.strip(),
            "last_updated_date": self.last_updated_date,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "ProgressConfig":
        if raw is None:
            return cls()
        if not isinstance(raw, dict):
            raise ValueError("ProgressConfig must be a dict")
        mode = raw.get("mode", "percent")
        if mode not in VALID_PROGRESS_MODES:
            mode = "percent"
        target = 100 if mode == "percent" else max(1, min(9999, int(raw.get("target", 5))))
        current = max(0, min(target, int(raw.get("current", 0))))
        unit = raw.get("unit", "")
        if not isinstance(unit, str):
            unit = ""
        last_date = _validate_ymd(raw.get("last_updated_date"))
        return cls(
            enabled=bool(raw.get("enabled", False)),
            mode=mode,
            current=current,
            target=target,
            unit=unit.strip()[:8],
            last_updated_date=last_date,
        )


@dataclass
class TodoItem:
    id: str = field(default_factory=new_id)
    text: str = ""
    note: str = ""
    priority: str = "normal"
    completed: bool = False
    completed_at: Optional[str] = None
    scheduled_date: Optional[str] = None  # YYYY-MM-DD for future/tomorrow planned tasks
    reminder: ReminderConfig = field(default_factory=ReminderConfig)
    progress: ProgressConfig = field(default_factory=ProgressConfig)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    deleted_at: Optional[str] = None

    def is_scheduled_future(self, today_ymd: Optional[str] = None) -> bool:
        if not self.scheduled_date:
            return False
        ref = today_ymd or today_local_str()
        return self.scheduled_date > ref

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "text": self.text,
            "note": self.note,
            "priority": self.priority if self.priority in VALID_PRIORITIES else "normal",
            "completed": bool(self.completed),
            "completed_at": self.completed_at,
            "scheduled_date": self.scheduled_date,
            "reminder": self.reminder.to_dict(),
            "progress": self.progress.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deleted_at": self.deleted_at,
        }
        return data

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
        note = raw.get("note", "")
        if not isinstance(note, str):
            note = ""
        priority = raw.get("priority", "normal")
        if not isinstance(priority, str) or priority not in VALID_PRIORITIES:
            priority = "normal"
        created_at = raw.get("created_at") or now_iso()
        updated_at = raw.get("updated_at") or created_at
        if not isinstance(created_at, str) or not isinstance(updated_at, str):
            raise ValueError("TodoItem timestamps must be strings")
        scheduled_date = _validate_ymd(raw.get("scheduled_date"))
        return cls(
            id=item_id,
            text=text,
            note=note,
            priority=priority,
            completed=bool(raw.get("completed", False)),
            completed_at=raw.get("completed_at") if isinstance(raw.get("completed_at"), str) else None,
            scheduled_date=scheduled_date,
            reminder=ReminderConfig.from_dict(raw.get("reminder")),
            progress=ProgressConfig.from_dict(raw.get("progress")),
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
    font_size: int = DEFAULT_FONT_SIZE
    sound_enabled: bool = True
    active_tab_id: Optional[str] = None
    wayland_notice_dismissed: bool = False
    auto_check_updates: bool = True
    last_update_check_at: Optional[str] = None
    ignored_update_version: Optional[str] = None
    skin_image: Optional[str] = None
    skin_tone: str = "auto"
    skin_overlay: float = DEFAULT_SKIN_OVERLAY
    show_progress_tube: bool = True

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
            "auto_check_updates": bool(self.auto_check_updates),
            "last_update_check_at": self.last_update_check_at,
            "ignored_update_version": self.ignored_update_version,
            "skin_image": self.skin_image,
            "skin_tone": self.skin_tone if self.skin_tone in VALID_SKIN_TONES else "auto",
            "skin_overlay": round(float(self.skin_overlay), 2),
            "show_progress_tube": bool(self.show_progress_tube),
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
        font_size = int(raw.get("font_size", DEFAULT_FONT_SIZE))
        font_size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, font_size))
        width = max(280, min(900, int(raw.get("width", 356))))
        height = max(300, min(1200, int(raw.get("height", 480))))
        x = int(raw.get("x", 90))
        y = int(raw.get("y", 90))
        active_tab_id = raw.get("active_tab_id")
        if active_tab_id is not None and not isinstance(active_tab_id, str):
            active_tab_id = None
        last_update_check_at = raw.get("last_update_check_at")
        if last_update_check_at is not None and not isinstance(last_update_check_at, str):
            last_update_check_at = None
        ignored_update_version = raw.get("ignored_update_version")
        if ignored_update_version is not None and not isinstance(ignored_update_version, str):
            ignored_update_version = None
        skin_image = raw.get("skin_image")
        if isinstance(skin_image, str) and skin_image.strip():
            skin_image = skin_image.strip()
        else:
            skin_image = None
        skin_tone = raw.get("skin_tone", "auto")
        if not isinstance(skin_tone, str) or skin_tone not in VALID_SKIN_TONES:
            skin_tone = "auto"
        try:
            skin_overlay = float(raw.get("skin_overlay", DEFAULT_SKIN_OVERLAY))
        except (TypeError, ValueError):
            skin_overlay = DEFAULT_SKIN_OVERLAY
        skin_overlay = max(MIN_SKIN_OVERLAY, min(MAX_SKIN_OVERLAY, skin_overlay))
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
            auto_check_updates=bool(raw.get("auto_check_updates", True)),
            last_update_check_at=last_update_check_at,
            ignored_update_version=ignored_update_version,
            skin_image=skin_image,
            skin_tone=skin_tone,
            skin_overlay=skin_overlay,
            show_progress_tube=bool(raw.get("show_progress_tube", True)),
        )


@dataclass
class DailyCompletionRecord:
    item_id: str
    tab_id: str
    tab_title: str
    text: str
    completed_at: str = field(default_factory=now_iso)
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "tab_id": self.tab_id,
            "tab_title": self.tab_title,
            "text": self.text,
            "completed_at": self.completed_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "DailyCompletionRecord":
        if not isinstance(raw, dict):
            raise ValueError("DailyCompletionRecord must be a dict")
        item_id = raw.get("item_id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("DailyCompletionRecord.item_id must be a non-empty string")
        text = raw.get("text")
        if not isinstance(text, str):
            raise ValueError("DailyCompletionRecord.text must be a string")
        tab_id = raw.get("tab_id") if isinstance(raw.get("tab_id"), str) else ""
        tab_title = raw.get("tab_title") if isinstance(raw.get("tab_title"), str) else ""
        completed_at = raw.get("completed_at") if isinstance(raw.get("completed_at"), str) else now_iso()
        note = raw.get("note") if isinstance(raw.get("note"), str) else ""
        return cls(
            item_id=item_id,
            tab_id=tab_id,
            tab_title=tab_title,
            text=text,
            completed_at=completed_at,
            note=note,
        )


@dataclass
class DailyProgressRecord:
    item_id: str
    tab_id: str
    tab_title: str
    text: str
    mode: str = "percent"
    current: int = 0
    target: int = 100
    unit: str = ""
    percent: int = 0
    updated_at: str = field(default_factory=now_iso)
    note: str = ""

    def summary_label(self) -> str:
        if self.mode == "steps":
            unit = self.unit.strip()
            return f"{self.current}/{self.target}{unit} · {self.percent}%"
        return f"{self.percent}%"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "tab_id": self.tab_id,
            "tab_title": self.tab_title,
            "text": self.text,
            "mode": self.mode,
            "current": int(self.current),
            "target": int(self.target),
            "unit": self.unit,
            "percent": int(self.percent),
            "updated_at": self.updated_at,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "DailyProgressRecord":
        if not isinstance(raw, dict):
            raise ValueError("DailyProgressRecord must be a dict")
        item_id = raw.get("item_id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("DailyProgressRecord.item_id must be a non-empty string")
        text = raw.get("text")
        if not isinstance(text, str):
            raise ValueError("DailyProgressRecord.text must be a string")
        mode = raw.get("mode", "percent")
        if mode not in VALID_PROGRESS_MODES:
            mode = "percent"
        target = 100 if mode == "percent" else max(1, min(9999, int(raw.get("target", 5))))
        current = max(0, min(target, int(raw.get("current", 0))))
        percent = max(0, min(100, int(raw.get("percent", round(current * 100 / target)))))
        note = raw.get("note") if isinstance(raw.get("note"), str) else ""
        return cls(
            item_id=item_id,
            tab_id=raw.get("tab_id") if isinstance(raw.get("tab_id"), str) else "",
            tab_title=raw.get("tab_title") if isinstance(raw.get("tab_title"), str) else "",
            text=text,
            mode=mode,
            current=current,
            target=target,
            unit=raw.get("unit") if isinstance(raw.get("unit"), str) else "",
            percent=percent,
            updated_at=raw.get("updated_at") if isinstance(raw.get("updated_at"), str) else now_iso(),
            note=note,
        )


@dataclass
class DailyLog:
    date_ymd: str
    completed: List[DailyCompletionRecord] = field(default_factory=list)
    progress_updates: List[DailyProgressRecord] = field(default_factory=list)
    custom_draft: Optional[str] = None
    draft_synced_item_ids: List[str] = field(default_factory=list)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date_ymd": self.date_ymd,
            "completed": [rec.to_dict() for rec in self.completed],
            "progress_updates": [rec.to_dict() for rec in self.progress_updates],
            "custom_draft": self.custom_draft,
            "draft_synced_item_ids": list(self.draft_synced_item_ids),
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, date_key: str, raw: Any) -> "DailyLog":
        if not isinstance(raw, dict):
            raise ValueError("DailyLog must be a dict")
        date_ymd = _validate_ymd(raw.get("date_ymd") or date_key) or date_key
        raw_completed = raw.get("completed", [])
        if not isinstance(raw_completed, list):
            raise ValueError("DailyLog.completed must be a list")
        completed = [DailyCompletionRecord.from_dict(x) for x in raw_completed]
        raw_progress = raw.get("progress_updates", [])
        if raw_progress is None:
            raw_progress = []
        if not isinstance(raw_progress, list):
            raise ValueError("DailyLog.progress_updates must be a list")
        progress_updates = [DailyProgressRecord.from_dict(x) for x in raw_progress]
        custom_draft = raw.get("custom_draft")
        if custom_draft is not None and not isinstance(custom_draft, str):
            raise ValueError("DailyLog.custom_draft must be string or None")
        raw_synced = raw.get("draft_synced_item_ids", [])
        if not isinstance(raw_synced, list) or any(not isinstance(x, str) for x in raw_synced):
            raise ValueError("DailyLog.draft_synced_item_ids must be a list of strings")
        updated_at = raw.get("updated_at") if isinstance(raw.get("updated_at"), str) else now_iso()
        return cls(
            date_ymd=date_ymd,
            completed=completed,
            progress_updates=progress_updates,
            custom_draft=custom_draft,
            draft_synced_item_ids=list(raw_synced),
            updated_at=updated_at,
        )


@dataclass
class AppState:
    schema_version: int = SCHEMA_VERSION
    last_reset_date: str = field(default_factory=today_local_str)
    settings: AppSettings = field(default_factory=AppSettings)
    tabs: List[NoteTab] = field(default_factory=list)
    daily_logs: Dict[str, DailyLog] = field(default_factory=dict)
    updated_at: str = field(default_factory=now_iso)

    MAX_DAILY_LOG_DAYS = 90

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

    def _prune_daily_logs(self) -> None:
        if len(self.daily_logs) <= self.MAX_DAILY_LOG_DAYS:
            return
        keep_keys = set(sorted(self.daily_logs.keys(), reverse=True)[: self.MAX_DAILY_LOG_DAYS])
        for key in list(self.daily_logs.keys()):
            if key not in keep_keys:
                self.daily_logs.pop(key, None)

    def ensure_daily_log(self, date_ymd: str, now: Optional[datetime] = None) -> DailyLog:
        log = self.daily_logs.get(date_ymd)
        if log is None:
            log = DailyLog(date_ymd=date_ymd, updated_at=now_iso(now))
            self.daily_logs[date_ymd] = log
            self._prune_daily_logs()
        return log

    def record_completion(
        self, tab: NoteTab, item: TodoItem, now: Optional[datetime] = None
    ) -> None:
        """Record a completed task into today's local daily log (deduped by item_id)."""
        date_ymd = today_local_str(now)
        ts = now_iso(now)
        log = self.ensure_daily_log(date_ymd, now)
        for rec in log.completed:
            if rec.item_id == item.id:
                rec.tab_id = tab.id
                rec.tab_title = tab.title
                rec.text = item.text
                rec.note = item.note.strip()
                rec.completed_at = item.completed_at or ts
                log.updated_at = ts
                return
        log.completed.append(
            DailyCompletionRecord(
                item_id=item.id,
                tab_id=tab.id,
                tab_title=tab.title,
                text=item.text,
                completed_at=item.completed_at or ts,
                note=item.note.strip(),
            )
        )
        log.updated_at = ts

    def unrecord_completion(self, item_id: str, now: Optional[datetime] = None) -> None:
        """Remove an item from today's daily log when user unchecks it."""
        date_ymd = today_local_str(now)
        log = self.daily_logs.get(date_ymd)
        if log is None:
            return
        before = len(log.completed)
        log.completed = [rec for rec in log.completed if rec.item_id != item_id]
        if len(log.completed) != before:
            log.updated_at = now_iso(now)

    def record_progress_update(
        self, tab: NoteTab, item: TodoItem, now: Optional[datetime] = None
    ) -> None:
        """Record a long-term task progress change in today's daily log."""
        if not item.progress.enabled:
            return
        date_ymd = today_local_str(now)
        ts = now_iso(now)
        item.progress.last_updated_date = date_ymd
        log = self.ensure_daily_log(date_ymd, now)
        for rec in log.progress_updates:
            if rec.item_id == item.id:
                rec.tab_id = tab.id
                rec.tab_title = tab.title
                rec.text = item.text
                rec.note = item.note.strip()
                rec.mode = item.progress.mode
                rec.current = item.progress.normalized_current()
                rec.target = item.progress.normalized_target()
                rec.unit = item.progress.unit.strip()
                rec.percent = item.progress.percent()
                rec.updated_at = ts
                log.updated_at = ts
                return
        log.progress_updates.append(
            DailyProgressRecord(
                item_id=item.id,
                tab_id=tab.id,
                tab_title=tab.title,
                text=item.text,
                mode=item.progress.mode,
                current=item.progress.normalized_current(),
                target=item.progress.normalized_target(),
                unit=item.progress.unit.strip(),
                percent=item.progress.percent(),
                updated_at=ts,
                note=item.note.strip(),
            )
        )
        log.updated_at = ts

    def update_logged_item_text(
        self, item_id: str, new_text: str, now: Optional[datetime] = None
    ) -> None:
        date_ymd = today_local_str(now)
        log = self.daily_logs.get(date_ymd)
        if log is None:
            return
        changed = False
        for rec in log.completed:
            if rec.item_id == item_id:
                rec.text = new_text
                changed = True
        for rec in log.progress_updates:
            if rec.item_id == item_id:
                rec.text = new_text
                changed = True
        if changed:
            log.updated_at = now_iso(now)

    def update_logged_item_note(
        self, item_id: str, new_note: str, now: Optional[datetime] = None
    ) -> None:
        date_ymd = today_local_str(now)
        log = self.daily_logs.get(date_ymd)
        if log is None:
            return
        cleaned = new_note.strip()
        changed = False
        for rec in log.completed:
            if rec.item_id == item_id:
                rec.note = cleaned
                changed = True
        for rec in log.progress_updates:
            if rec.item_id == item_id:
                rec.note = cleaned
                changed = True
        if changed:
            log.updated_at = now_iso(now)

    def update_logged_tab_title(
        self, tab_id: str, new_title: str, now: Optional[datetime] = None
    ) -> None:
        date_ymd = today_local_str(now)
        log = self.daily_logs.get(date_ymd)
        if log is None:
            return
        changed = False
        for rec in log.completed:
            if rec.tab_id == tab_id:
                rec.tab_title = new_title
                changed = True
        for rec in log.progress_updates:
            if rec.tab_id == tab_id:
                rec.tab_title = new_title
                changed = True
        if changed:
            log.updated_at = now_iso(now)

    def backfill_today_completions(self, now: Optional[datetime] = None) -> bool:
        """Ensure tasks already checked today (e.g. before upgrading to v0.3.0) are logged."""
        today = today_local_str(now)
        changed = False
        for tab in self.active_tabs():
            if tab.tab_type != "todo":
                continue
            for item in tab.active_items():
                if not item.completed:
                    continue
                stamp = item.completed_at or item.updated_at or ""
                if not stamp.startswith(today):
                    continue
                log = self.daily_logs.get(today)
                if log is not None and any(r.item_id == item.id for r in log.completed):
                    continue
                self.record_completion(tab, item, now)
                changed = True
        return changed

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": int(self.schema_version),
            "last_reset_date": self.last_reset_date,
            "settings": self.settings.to_dict(),
            "tabs": [tab.to_dict() for tab in self.tabs],
            "daily_logs": {k: v.to_dict() for k, v in sorted(self.daily_logs.items())},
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
        raw_logs = raw.get("daily_logs", {})
        if raw_logs is None:
            raw_logs = {}
        if not isinstance(raw_logs, dict):
            raise ValueError("daily_logs must be a dict")
        daily_logs: Dict[str, DailyLog] = {}
        for day_key, log_raw in raw_logs.items():
            if not isinstance(day_key, str):
                raise ValueError("daily_logs key must be string")
            _validate_ymd(day_key)
            daily_logs[day_key] = DailyLog.from_dict(day_key, log_raw)
        updated_at = raw.get("updated_at") or now_iso()
        if not isinstance(updated_at, str):
            raise ValueError("updated_at must be a string")
        state = cls(
            schema_version=schema_version,
            last_reset_date=last_reset_date,
            settings=settings,
            tabs=tabs,
            daily_logs=daily_logs,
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
            "# 欢迎使用 NoteAnchor 锚记\n\n"
            "轻量级 Ubuntu 桌面便签与每日任务提醒工具，支持 **Markdown 语法高亮与效果预览**（点击右下角「预览」或按 `Ctrl+E`）。\n\n"
            "### 常用操作速查\n"
            "- **待办排期**：点输入框旁 `今日 / 明日` 或 `日历` 图标，可安排任意未来日期任务，到期零点自动转入今日\n"
            "- **长期进度**：点击任务右侧进度图标，开启百分比或步骤计数进度条\n"
            "- **日报周报**：按 `Ctrl+D` 或点顶栏文档图标，一键汇总草稿并支持 Markdown 预览与复制\n"
            "- **全局搜索**：按 `Ctrl+F` 跨标签搜索任务、便签与全部定时提醒\n"
            "- **桌面锚定**：顶栏图钉可切换「贴桌面底层 / 悬浮置顶」，锁图标可防止误拖拽\n\n"
            "> [!tip] 提示\n"
            "> 预览模式下**双击空白或正文区域**可立即切回编辑，所有修改 300ms 自动保存并滚动备份。"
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
