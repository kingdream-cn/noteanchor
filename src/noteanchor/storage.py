"""Crash-safe atomic JSON persistence with rolling backups and auto-recovery."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import time
from typing import List, Optional

from noteanchor import APP_ID
from noteanchor.models import AppState, create_default_state, local_now, now_iso


@dataclass
class LoadResult:
    state: AppState
    recovered_from: Optional[Path] = None
    corrupted_backup: Optional[Path] = None
    created_fresh: bool = False


def default_data_dir() -> Path:
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        return Path(xdg_data) / APP_ID
    return Path.home() / ".local" / "share" / APP_ID


class StateStorage:
    """Handles atomic persistence, schema verification, rolling backups, and recovery."""

    MAX_RECENT_BACKUPS = 10
    MAX_DAILY_SNAPSHOTS = 7
    MIN_BACKUP_INTERVAL_SEC = 15.0

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        self.data_file = self.data_dir / "data.json"
        self.backup_dir = self.data_dir / "backups"
        self.skins_dir = self.data_dir / "skins"
        self._last_backup_ts: float = 0.0

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def ensure_skins_dir(self) -> Path:
        self.skins_dir.mkdir(parents=True, exist_ok=True)
        return self.skins_dir

    def resolve_skin_path(self, skin_image: Optional[str]) -> Optional[Path]:
        if not skin_image or not isinstance(skin_image, str):
            return None
        cleaned = skin_image.strip()
        if not cleaned:
            return None
        # Block path traversal for stored skin filenames while allowing absolute paths.
        raw = Path(cleaned)
        if raw.is_absolute():
            return raw if raw.is_file() else None
        if raw.name != cleaned or cleaned in (".", ".."):
            return None
        candidate = self.skins_dir / raw.name
        return candidate if candidate.is_file() else None

    def prune_unused_skins(self, keep_filename: Optional[str] = None) -> None:
        if not self.skins_dir.exists():
            return
        for entry in self.skins_dir.iterdir():
            if not entry.is_file():
                continue
            if keep_filename and entry.name == keep_filename:
                continue
            try:
                entry.unlink()
            except OSError:
                pass

    @staticmethod
    def _parse_file(path: Path) -> AppState:
        raw_text = path.read_text(encoding="utf-8")
        if not raw_text.strip():
            raise ValueError("Empty JSON file")
        payload = json.loads(raw_text)
        return AppState.from_dict(payload)

    def _list_backups_newest_first(self) -> List[Path]:
        if not self.backup_dir.exists():
            return []
        candidates = [p for p in self.backup_dir.glob("data_*.json") if p.is_file()]
        candidates.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
        return candidates

    def load(self) -> LoadResult:
        self.ensure_dirs()
        corrupted_copy: Optional[Path] = None

        if self.data_file.exists():
            try:
                state = self._parse_file(self.data_file)
                return LoadResult(state=state)
            except Exception:
                # Preserve corrupted primary file for user forensics before recovery.
                stamp = local_now().strftime("%Y%m%d_%H%M%S")
                corrupted_copy = self.data_dir / f"data.json.corrupted.{stamp}"
                try:
                    shutil.copy2(self.data_file, corrupted_copy)
                except OSError:
                    corrupted_copy = None

        # Primary missing or corrupted: attempt newest valid backup.
        for backup_path in self._list_backups_newest_first():
            try:
                state = self._parse_file(backup_path)
                # Restore recovered state atomically as primary data.json.
                self.save(state, create_backup=False)
                return LoadResult(
                    state=state,
                    recovered_from=backup_path,
                    corrupted_backup=corrupted_copy,
                )
            except Exception:
                continue

        # No valid data or backups available: initialize fresh defaults.
        fresh = create_default_state()
        self.save(fresh, create_backup=False)
        return LoadResult(
            state=fresh,
            corrupted_backup=corrupted_copy,
            created_fresh=True,
        )

    def _write_atomic_text(self, target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.parent / f".{target.name}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
        # Best-effort directory fsync for metadata durability.
        try:
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass

    def _maybe_create_backup(self, new_content: str, force: bool = False) -> Optional[Path]:
        if not self.data_file.exists():
            return None
        try:
            old_content = self.data_file.read_text(encoding="utf-8")
            # Only back up a currently valid file whose content actually changed.
            AppState.from_dict(json.loads(old_content))
        except Exception:
            return None

        if old_content == new_content and not force:
            return None

        now_mono = time.monotonic()
        today_prefix = f"data_{local_now().strftime('%Y%m%d')}_"
        has_today_backup = any(
            p.name.startswith(today_prefix) for p in self._list_backups_newest_first()
        )
        if (
            not force
            and has_today_backup
            and (now_mono - self._last_backup_ts) < self.MIN_BACKUP_INTERVAL_SEC
        ):
            return None

        stamp = local_now().strftime("%Y%m%d_%H%M%S")
        backup_path = self.backup_dir / f"data_{stamp}.json"
        counter = 1
        while backup_path.exists():
            backup_path = self.backup_dir / f"data_{stamp}_{counter}.json"
            counter += 1

        self._write_atomic_text(backup_path, old_content)
        self._last_backup_ts = now_mono
        self._prune_backups()
        return backup_path

    def _prune_backups(self) -> None:
        backups = self._list_backups_newest_first()
        if len(backups) <= self.MAX_RECENT_BACKUPS:
            return

        keep: set[Path] = set(backups[: self.MAX_RECENT_BACKUPS])

        # Also preserve the earliest snapshot for each of the last MAX_DAILY_SNAPSHOTS days.
        by_day: dict[str, Path] = {}
        for path in reversed(backups):
            parts = path.stem.split("_")
            if len(parts) >= 2 and len(parts[1]) == 8 and parts[1].isdigit():
                day = parts[1]
                if day not in by_day:
                    by_day[day] = path
        for day in sorted(by_day.keys(), reverse=True)[: self.MAX_DAILY_SNAPSHOTS]:
            keep.add(by_day[day])

        for path in backups:
            if path not in keep:
                try:
                    path.unlink()
                except OSError:
                    pass

    def save(self, state: AppState, *, create_backup: bool = True, force_backup: bool = False) -> None:
        self.ensure_dirs()
        state.updated_at = now_iso()
        serialized = json.dumps(state.to_dict(), ensure_ascii=False, indent=2) + "\n"
        if create_backup:
            self._maybe_create_backup(serialized, force=force_backup)
        self._write_atomic_text(self.data_file, serialized)

    def export_json(self, state: AppState, destination: Path) -> None:
        serialized = json.dumps(state.to_dict(), ensure_ascii=False, indent=2) + "\n"
        self._write_atomic_text(Path(destination), serialized)

    def import_json(self, source: Path) -> AppState:
        """Validate external JSON backup, snapshot current state, and replace."""
        imported = self._parse_file(Path(source))
        self.save(imported, create_backup=True, force_backup=True)
        return imported
