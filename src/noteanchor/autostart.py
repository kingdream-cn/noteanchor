"""XDG autostart (~/.config/autostart/noteanchor.desktop) helper."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

from noteanchor import APP_DISPLAY_NAME, APP_ID


def autostart_file_path() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else (Path.home() / ".config")
    return base / "autostart" / f"{APP_ID}.desktop"


def _resolve_exec_command() -> str:
    installed = shutil.which(APP_ID)
    if installed:
        return installed
    # Fallback for running from source checkout.
    pkg_root = Path(__file__).resolve().parent.parent
    py = sys.executable or "/usr/bin/python3"
    return f'env PYTHONPATH="{pkg_root}" "{py}" -m {APP_ID}'


def is_autostart_enabled() -> bool:
    return autostart_file_path().is_file()


def set_autostart_enabled(enabled: bool) -> bool:
    target = autostart_file_path()
    if not enabled:
        try:
            if target.exists():
                target.unlink()
        except OSError:
            return False
        return True

    target.parent.mkdir(parents=True, exist_ok=True)
    exec_cmd = _resolve_exec_command()
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        f"Name={APP_DISPLAY_NAME}\n"
        "Comment=Lightweight desktop sticky notes and daily reminders\n"
        f"Exec={exec_cmd}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=Utility;Office;\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=2\n"
    )
    target.write_text(content, encoding="utf-8")
    return True
