"""Unit and widget tests for v0.5.1 lightweight GitHub Releases update notification."""

from __future__ import annotations

from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import urllib.error

from PyQt5.QtWidgets import QApplication

from noteanchor.models import create_default_state
from noteanchor.storage import StateStorage
from noteanchor.ui.main_window import MainWindow
from noteanchor.ui.tray import TrayController
from noteanchor.ui.update_dialog import UpdateDialog
from noteanchor.updater import (
    UpdateInfo,
    build_upgrade_command,
    fetch_latest_release,
    is_newer_version,
    parse_github_release_payload,
    parse_redirect_release_url,
    parse_version,
    should_auto_check,
)
from noteanchor.window_manager import WindowLayerManager, detect_session


def _local_dt(y: int, m: int, d: int, h: int = 12, mi: int = 0) -> datetime:
    tz = datetime.now().astimezone().tzinfo
    return datetime(y, m, d, h, mi, 0, tzinfo=tz)


def test_version_parsing_and_comparison() -> None:
    assert parse_version("v0.5.1") == (0, 5, 1)
    assert parse_version("0.10.2") == (0, 10, 2)
    assert parse_version("v1.0.0-rc1") == (1, 0, 0)
    assert parse_version("invalid") is None

    assert is_newer_version("v0.5.2", "0.5.1") is True
    assert is_newer_version("0.10.0", "0.9.9") is True
    assert is_newer_version("0.5.1", "0.5.1") is False
    assert is_newer_version("0.5.0", "0.5.1") is False
    assert is_newer_version("0.5.1", "0.5") is True
    assert is_newer_version("bad", "0.5.1") is False


def test_should_auto_check_throttle_and_opt_out() -> None:
    now = _local_dt(2026, 12, 15, 14, 0)
    assert should_auto_check(False, None, now=now) is False
    assert should_auto_check(True, None, now=now) is True
    assert should_auto_check(True, "not-a-timestamp", now=now) is True

    recent = (now - timedelta(hours=6)).isoformat(timespec="seconds")
    assert should_auto_check(True, recent, now=now, interval_hours=24) is False

    stale = (now - timedelta(hours=25)).isoformat(timespec="seconds")
    assert should_auto_check(True, stale, now=now, interval_hours=24) is True


def test_parse_github_release_payload_and_redirect_fallback() -> None:
    payload = {
        "tag_name": "v0.6.0",
        "html_url": "https://github.com/kingdream-cn/noteanchor/releases/tag/v0.6.0",
        "published_at": "2026-12-20T08:00:00Z",
        "body": "### 新特性\n- 支持团队同步",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": "SHA256SUMS",
                "browser_download_url": "https://github.com/kingdream-cn/noteanchor/releases/download/v0.6.0/SHA256SUMS",
            },
            {
                "name": "noteanchor_0.6.0_all.deb",
                "browser_download_url": "https://github.com/kingdream-cn/noteanchor/releases/download/v0.6.0/noteanchor_0.6.0_all.deb",
            },
        ],
    }
    info = parse_github_release_payload(payload, "0.5.1")
    assert info is not None
    assert info.has_update is True
    assert info.latest_version == "0.6.0"
    assert info.deb_filename == "noteanchor_0.6.0_all.deb"
    assert info.deb_url.endswith("noteanchor_0.6.0_all.deb")
    assert "支持团队同步" in info.release_notes

    cmd = build_upgrade_command(info)
    assert 'wget -O "/tmp/noteanchor_0.6.0_all.deb"' in cmd
    assert 'sudo apt install -y "/tmp/noteanchor_0.6.0_all.deb"' in cmd

    # Draft / prerelease ignored
    assert parse_github_release_payload({**payload, "draft": True}, "0.5.1") is None
    assert parse_github_release_payload({**payload, "prerelease": True}, "0.5.1") is None

    # Redirect URL fallback parser
    redir = parse_redirect_release_url(
        "https://github.com/kingdream-cn/noteanchor/releases/tag/v0.5.2",
        "0.5.1",
    )
    assert redir is not None
    assert redir.has_update is True
    assert redir.latest_version == "0.5.2"
    assert redir.deb_filename == "noteanchor_0.5.2_all.deb"


def test_fetch_latest_release_falls_back_to_redirect_on_rate_limit(monkeypatch) -> None:
    class _FakeResp:
        def __init__(self, final_url: str, data: bytes = b"") -> None:
            self._final_url = final_url
            self._buf = io.BytesIO(data)

        def geturl(self) -> str:
            return self._final_url

        def read(self, size: int = -1) -> bytes:
            return self._buf.read(size)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def _fake_urlopen(req, timeout=5.0):
        url = req.full_url
        if "api.github.com" in url:
            raise urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)
        return _FakeResp("https://github.com/kingdream-cn/noteanchor/releases/tag/v0.6.1")

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    info, err = fetch_latest_release("0.5.1", timeout=2.0)
    assert err is None
    assert info is not None
    assert info.latest_version == "0.6.1"
    assert info.has_update is True

    # Offline error returns graceful message without raising
    def _offline_urlopen(req, timeout=5.0):
        raise urllib.error.URLError("network unreachable")

    monkeypatch.setattr("urllib.request.urlopen", _offline_urlopen)
    info2, err2 = fetch_latest_release("0.5.1", timeout=2.0)
    assert info2 is None
    assert err2 is not None and "GitHub" in err2


def test_backward_compatibility_for_update_settings_fields(tmp_path: Path) -> None:
    payload = {
        "schema_version": 1,
        "last_reset_date": "2026-12-15",
        "settings": {"window_mode": "desktop", "font_size": 13},
        "tabs": [
            {
                "id": "t1",
                "title": "今日任务",
                "tab_type": "todo",
                "color": "sky",
                "items": [],
            }
        ],
    }
    storage = StateStorage(data_dir=tmp_path)
    storage.ensure_dirs()
    storage.data_file.write_text(json.dumps(payload), encoding="utf-8")

    res = storage.load()
    assert res.recovered_from is None
    assert res.state.settings.auto_check_updates is True
    assert res.state.settings.last_update_check_at is None
    assert res.state.settings.ignored_update_version is None

    res.state.settings.auto_check_updates = False
    res.state.settings.ignored_update_version = "0.5.2"
    storage.save(res.state, create_backup=False)

    reloaded = storage.load()
    assert reloaded.state.settings.auto_check_updates is False
    assert reloaded.state.settings.ignored_update_version == "0.5.2"


def test_mainwindow_update_badge_dialog_ignore_and_tray(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    storage = StateStorage(data_dir=tmp_path)
    state = create_default_state()
    storage.save(state, create_backup=False)
    mgr = WindowLayerManager(session=detect_session({"XDG_SESSION_TYPE": "wayland"}))

    win = MainWindow(storage=storage, state=state, window_mgr=mgr)
    tray = TrayController(supports_desktop_anchor=False)
    win.update_available_changed.connect(
        lambda info: tray.set_update_available(info.latest_version if info else None)
    )

    # Hidden by default when no update detected
    assert win._update_btn.isHidden() is True
    assert tray._act_update.isVisible() is False

    newer = UpdateInfo(
        current_version="0.5.1",
        latest_version="0.6.0",
        tag_name="v0.6.0",
        release_url="https://github.com/kingdream-cn/noteanchor/releases/tag/v0.6.0",
        deb_url="https://github.com/kingdream-cn/noteanchor/releases/download/v0.6.0/noteanchor_0.6.0_all.deb",
        deb_filename="noteanchor_0.6.0_all.deb",
        release_notes="### 更新亮点\n- 新增团队同步体验",
        published_at="2026-12-20T09:00:00Z",
    )

    # Background check result reveals top-bar badge and tray menu action
    win._on_update_check_finished(newer, None, manual=False)
    assert win._update_btn.isHidden() is False
    assert "v0.6.0" in win._update_btn.toolTip()
    assert tray._act_update.isVisible() is True
    assert "0.6.0" in tray._act_update.text()
    assert state.settings.last_update_check_at is not None

    # UpdateDialog renders notes, copies command, and ignores version cleanly
    dlg = UpdateDialog(newer)
    ignored_versions: list[str] = []
    dlg.ignore_version_requested.connect(ignored_versions.append)
    assert "新增团队同步体验" in dlg._notes_browser.toPlainText()
    dlg._on_copy_cmd()
    assert "noteanchor_0.6.0_all.deb" in QApplication.clipboard().text()
    dlg._on_ignore()
    assert ignored_versions == ["0.6.0"]

    # Ignoring hides badge & suppresses subsequent automatic notifications for the same version
    win._on_ignore_update_version("0.6.0")
    assert win._update_btn.isHidden() is True
    assert tray._act_update.isVisible() is False
    assert state.settings.ignored_update_version == "0.6.0"

    win._on_update_check_finished(newer, None, manual=False)
    assert win._update_btn.isHidden() is True

    win.prepare_quit()
    win.close()
