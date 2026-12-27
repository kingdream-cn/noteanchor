# AGENTS.md — NoteAnchor (`noteanchor`) Engineering Guide

This file documents the architecture, invariants, and workflows for contributors and coding agents working on **NoteAnchor 锚记**.

## 1. Project Identity & Hard Constraints

- **Stack**: Python 3.10+ + PyQt5 (`python3-pyqt5`, `python3-pyqt5.qtsvg`), targeting **Ubuntu 22.04 / 24.04 Desktop**.
- **Low-memory first**: Reuse Ubuntu system packages (`apt`). Never introduce Electron/WebView runtimes or heavy third-party Python dependencies that break the ~50 KB `.deb` / ~35 MB private RAM (`RssAnon`) budget.
- **Zero idle polling**: Never add 1s/500ms polling timers. Use event-driven single-shot `QTimer` (capped at 60s for suspend resilience), systemd-logind D-Bus `PrepareForSleep`, and `QSocketNotifier` + `signal.set_wakeup_fd` for POSIX signals.
- **Path quoting**: Workspace or user paths may contain spaces. Always double-quote shell variables in scripts (`"$ROOT_DIR"`, `"$PKG_ROOT"`).

## 2. Architecture & Module Map

```text
src/noteanchor/
├── app.py              # CLI (--toggle/--summary/--show/--hide/--check-deps), IPC wiring, signal shutdown
├── models.py           # Dataclasses, strict schema validation, sync fields, 90-day daily_logs
├── storage.py          # Atomic tmp+fsync+os.replace writes, rolling backups, auto-recovery on corruption
├── recurrence.py       # Pure Python (no Qt) local-time recurrence, midnight rollover, tray status summary
├── search.py           # Pure Python (no Qt) cross-tab search & chronological reminder aggregation
├── summary.py          # Pure Python (no Qt) daily/weekly brief draft generator & non-duplicating append
├── markdown_render.py  # Pure Python (no Qt) lightweight Markdown-to-HTML renderer with callout cards
├── updater.py          # Pure Python (no Qt) throttled GitHub Releases checker with 302 redirect fallback
├── scheduler.py        # Event-driven QTimer + PrepareForSleep D-Bus + notify-send / gentle sound
├── single_instance.py  # Kernel fcntl.flock ($XDG_RUNTIME_DIR) + QLocalServer/QLocalSocket IPC
├── window_manager.py   # Real X11/Wayland session detection + ctypes libX11.so.6 EWMH hints
├── autostart.py        # ~/.config/autostart/noteanchor.desktop management
├── icons.py            # Embedded SVG icons rendered via QSvgRenderer
└── ui/
    ├── theme.py        # 6 macaron light palettes + 1 dark eye-care palette + QSS generator
    ├── main_window.py  # Unified single-card window, centered 2-line header, drag/resize, undo toast, lazy dialogs
    ├── tab_rail.py     # Inner horizontal pill tab bar with in-widget pointer drag & wheel switching
    ├── progress_tube.py # Pure-QPainter glass test-tube header pill & lazy WA_DeleteOnClose detail popup
    ├── todo_view.py    # Todo checklist with unified quick-add card, hover-revealed row actions, progress bar, pointer drag
    ├── calendar_popup.py # Lazy-loaded, WA_DeleteOnClose mini calendar popup for arbitrary future scheduling
    ├── note_view.py    # Markdown-highlighted note editor + Ctrl+E preview toggle with 300ms autosave
    ├── markdown_widgets.py # Lightweight QSyntaxHighlighter + QTextBrowser Markdown preview widget
    ├── search_view.py  # Ctrl+F cross-tab search & all-reminders view
    ├── summary_dialog.py # Lazy-loaded, WA_DeleteOnClose daily/weekly draft dialog with Markdown preview
    ├── update_dialog.py  # Lazy-loaded, WA_DeleteOnClose release notes & 1-click upgrade command dialog
    ├── progress_dialog.py # Lazy-loaded modal for configuring percent/steps long-term progress
    ├── reminder_dialog.py # Reminder rule configuration dialog
    ├── strong_alert.py # Center-screen floating strong reminder modal (Complete / Snooze 10m / Dismiss)
    ├── tray.py         # Ubuntu top-bar system tray icon + live summary header & menu
    └── zoom.py         # Shared Ctrl+Wheel zoom accumulator & window-scoped event filter
```

## 3. Non-Negotiable Engineering Invariants

1. **Backward-compatible persistence (`models.py`, `storage.py`)**:
   - Keep `schema_version = 1` strictly backward-compatible: any new JSON fields MUST be optional with safe defaults in `from_dict()` so existing users never trigger false corruption recovery on upgrade.
   - Preserve `id` (UUID), `created_at`, `updated_at`, and `deleted_at` soft-delete tombstones across reorder/edit operations for future sync.
   - All writes go through `StateStorage.save()` (atomic temp file + `fsync` + `os.replace`).

2. **Real Wayland detection (`window_manager.py`)**:
   - Always detect Wayland via `XDG_SESSION_TYPE == "wayland"` or `WAYLAND_DISPLAY` — **never** rely on `QApplication.platformName()`, which reports `xcb` under XWayland.
   - Never invoke X11 EWMH calls on Wayland; gracefully degrade `"desktop"` to `"normal"`.

3. **Kernel-lock single instance (`single_instance.py`)**:
   - Mutual exclusion relies on `fcntl.flock(LOCK_EX | LOCK_NB)` so crashes / `SIGKILL` release the lock automatically with zero stale deadlocks. Clean stale local sockets only after acquiring the flock.

4. **Pure in-widget pointer drag (`todo_view.py`, `tab_rail.py`)**:
   - Do **not** switch internal list/tab reordering back to OS-level `QDrag` (XDND), which conflicts with X11 `_NET_WM_STATE_BELOW` + `WA_TranslucentBackground`.
   - Always defer list/tab rebuild signals triggered from mouse release using `QTimer.singleShot(0, ...)` to prevent destroying widgets mid-handler.

5. **Lazy secondary dialogs & completion logging (`summary_dialog.py`, `models.py`)**:
   - Keep heavy secondary windows (`SummaryDialog`) lazy-imported and marked `Qt.WA_DeleteOnClose` so resident RAM remains flat.
   - Every code path that marks a todo completed (both `MainWindow._on_toggle_todo` and `app.py._complete_from_alert`) MUST call `state.record_completion(tab, item)`.
   - Clearing/deleting completed items must NOT delete `daily_logs` entries; only explicit unchecking (`unrecord_completion`) removes today's entry.

6. **Pure-Python domain logic**:
   - Keep `models.py`, `storage.py`, `recurrence.py`, `search.py`, `summary.py`, `markdown_render.py`, and `updater.py` free of PyQt5 imports so core logic stays fast, deterministic, and easy to unit test with local timezone timestamps (`datetime.now().astimezone()`).

## 4. Development, Verification & Release Checklist

```bash
# Run from source checkout
./scripts/run_dev.sh

# Run full unit + widget tests (both desktop and headless CI mode)
pytest -v
QT_QPA_PLATFORM=offscreen pytest -v

# Build Debian package -> dist/noteanchor_<version>_all.deb
./scripts/build_deb.sh
```

Before releasing a new version:
1. Update `__version__` in **both** `src/noteanchor/__init__.py` and `pyproject.toml`.
2. If runtime packages changed, update `Depends` / `Recommends` in `packaging/debian/control.in`.
3. Run `pytest -v`, `QT_QPA_PLATFORM=offscreen pytest -v`, and `./scripts/build_deb.sh`.
4. Verify live launch (zero stderr tracebacks, RSS/PSS sanity, clean `SIGTERM` exit code `0`).
5. Commit changes, push `main`, and push version tag `vX.Y.Z` — `.github/workflows/build-deb.yml` runs tests, smoke-installs the `.deb` on Ubuntu 24.04, and publishes the GitHub Release automatically.
