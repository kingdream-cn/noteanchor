"""Pure-Python lightweight GitHub Releases update checker for NoteAnchor.

Zero PyQt5 imports and zero third-party dependencies (stdlib urllib/json only).
Supports:
- GitHub Releases JSON API as primary source (with full release notes & .deb asset URL)
- Automatic HTTP 302 redirect fallback on ``/releases/latest`` when shared-IP API
  rate limits (HTTP 403/429) occur in team office networks
- 24-hour local throttle helper so background checks never poll or spam
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import re
from typing import Any, Dict, Optional, Tuple

from noteanchor.models import local_now

GITHUB_REPO = "kingdream-cn/noteanchor"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_LATEST_WEB_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
DEFAULT_CHECK_INTERVAL_HOURS = 24

_TAG_IN_URL_RE = re.compile(r"/releases/tag/([^/?#]+)")
_INT_PREFIX_RE = re.compile(r"^(\d+)")


@dataclass(frozen=True)
class UpdateInfo:
    current_version: str
    latest_version: str
    tag_name: str
    release_url: str
    deb_url: str
    deb_filename: str
    release_notes: str = ""
    published_at: str = ""

    @property
    def has_update(self) -> bool:
        return is_newer_version(self.latest_version, self.current_version)


def normalize_version(raw: str) -> str:
    """Strip whitespace and optional leading 'v'/'V' prefix."""
    text = (raw or "").strip()
    if text.startswith(("v", "V")):
        text = text[1:].strip()
    return text


def parse_version(raw: str) -> Optional[Tuple[int, ...]]:
    """Parse dotted numeric version like 'v0.5.1' -> (0, 5, 1)."""
    cleaned = normalize_version(raw)
    if not cleaned:
        return None
    parts = []
    for seg in cleaned.split("."):
        m = _INT_PREFIX_RE.match(seg.strip())
        if not m:
            return None
        parts.append(int(m.group(1)))
    return tuple(parts) if parts else None


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if semantic numeric version `latest` is strictly greater than `current`."""
    lv = parse_version(latest)
    cv = parse_version(current)
    if lv is None or cv is None:
        return False
    max_len = max(len(lv), len(cv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    cv_pad = cv + (0,) * (max_len - len(cv))
    return lv_pad > cv_pad


def should_auto_check(
    auto_check: bool,
    last_check_iso: Optional[str],
    *,
    now: Optional[datetime] = None,
    interval_hours: int = DEFAULT_CHECK_INTERVAL_HOURS,
) -> bool:
    """Return True when background update check is enabled and throttle interval elapsed."""
    if not auto_check:
        return False
    if not last_check_iso:
        return True
    current = now if now is not None else local_now()
    if current.tzinfo is None:
        current = current.astimezone()
    try:
        prev = datetime.fromisoformat(last_check_iso)
        if prev.tzinfo is None:
            prev = prev.astimezone()
        else:
            prev = prev.astimezone()
    except ValueError:
        return True
    elapsed = current - prev
    if elapsed < timedelta(0):
        # Clock rolled backward; allow refresh cleanly.
        return True
    return elapsed >= timedelta(hours=max(1, int(interval_hours)))


def _canonical_deb_asset(tag_name: str, latest_version: str) -> Tuple[str, str]:
    filename = f"noteanchor_{latest_version}_all.deb"
    url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag_name}/{filename}"
    return filename, url


def _is_http_url(url: str) -> bool:
    low = (url or "").strip().lower()
    return low.startswith(("https://", "http://"))


def parse_github_release_payload(
    payload: Any,
    current_version: str,
) -> Optional[UpdateInfo]:
    """Parse GitHub REST API `/releases/latest` JSON payload into UpdateInfo."""
    if not isinstance(payload, dict):
        return None
    if payload.get("draft") or payload.get("prerelease"):
        return None

    tag_name = str(payload.get("tag_name") or "").strip()
    latest_ver = normalize_version(tag_name)
    if parse_version(latest_ver) is None:
        return None

    html_url = str(payload.get("html_url") or "").strip()
    if not _is_http_url(html_url):
        html_url = f"https://github.com/{GITHUB_REPO}/releases/tag/{tag_name}"

    deb_filename, deb_url = _canonical_deb_asset(tag_name, latest_ver)
    assets = payload.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "").strip()
            dl_url = str(asset.get("browser_download_url") or "").strip()
            if name.endswith(".deb") and _is_http_url(dl_url):
                deb_filename = name
                deb_url = dl_url
                break

    body = str(payload.get("body") or "").strip()
    if len(body) > 4000:
        body = body[:4000].rstrip() + "\n\n…（更多更新详情请点击「打开下载页」查看）"
    published_at = str(payload.get("published_at") or "").strip()

    return UpdateInfo(
        current_version=normalize_version(current_version),
        latest_version=latest_ver,
        tag_name=tag_name,
        release_url=html_url,
        deb_url=deb_url,
        deb_filename=deb_filename,
        release_notes=body,
        published_at=published_at,
    )


def parse_redirect_release_url(
    final_url: str,
    current_version: str,
) -> Optional[UpdateInfo]:
    """Parse version info from GitHub's `/releases/latest` -> `/releases/tag/vX.Y.Z` redirect."""
    if not _is_http_url(final_url):
        return None
    m = _TAG_IN_URL_RE.search(final_url)
    if not m:
        return None
    tag_name = m.group(1).strip()
    latest_ver = normalize_version(tag_name)
    if parse_version(latest_ver) is None:
        return None
    deb_filename, deb_url = _canonical_deb_asset(tag_name, latest_ver)
    fallback_notes = (
        f"检测到 GitHub 已发布 **NoteAnchor {tag_name}**。\n\n"
        "- 点击下方 **「打开下载页」** 可查看完整更新日志并下载 `.deb` 安装包。\n"
        "- 或点击 **「复制升级命令」** 粘贴到终端一键平滑升级（本地便签数据完整保留）。"
    )
    return UpdateInfo(
        current_version=normalize_version(current_version),
        latest_version=latest_ver,
        tag_name=tag_name,
        release_url=final_url,
        deb_url=deb_url,
        deb_filename=deb_filename,
        release_notes=fallback_notes,
        published_at="",
    )


def build_upgrade_command(info: UpdateInfo) -> str:
    """Build a copy-pasteable Ubuntu upgrade command using preinstalled wget + apt."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", info.deb_filename or f"noteanchor_{info.latest_version}_all.deb")
    tmp_deb = f"/tmp/{safe_name}"
    return f'wget -O "{tmp_deb}" "{info.deb_url}" && sudo apt install -y "{tmp_deb}"'


def _fetch_via_redirect(
    current_version: str,
    *,
    web_url: str,
    timeout: float,
    user_agent: str,
) -> Optional[UpdateInfo]:
    import urllib.error
    import urllib.request

    headers = {"User-Agent": user_agent}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(web_url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                final_url = resp.geturl()
                return parse_redirect_release_url(final_url, current_version)
        except urllib.error.HTTPError as exc:
            if exc.code == 405 and method == "HEAD":
                continue
            return None
        except (urllib.error.URLError, OSError, TimeoutError):
            return None
    return None


def fetch_latest_release(
    current_version: str,
    *,
    timeout: float = 5.0,
    api_url: str = RELEASES_API_URL,
    web_url: str = RELEASES_LATEST_WEB_URL,
) -> Tuple[Optional[UpdateInfo], Optional[str]]:
    """Fetch latest GitHub release info with automatic redirect fallback on API rate limit.

    Returns ``(UpdateInfo | None, error_message | None)``. Never raises.
    """
    import urllib.error
    import urllib.request

    user_agent = f"NoteAnchor/{normalize_version(current_version) or '0.0.0'}"
    req = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/vnd.github+json",
        },
        method="GET",
    )

    api_error: Optional[str] = None
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_bytes = resp.read(256 * 1024)
        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        parsed = parse_github_release_payload(payload, current_version)
        if parsed is not None:
            return (parsed, None)
        api_error = "未能解析 GitHub Release 版本信息"
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return (None, "GitHub 仓库尚未发布正式版本")
        api_error = f"GitHub API 返回状态码 {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError):
        api_error = "无法连接到 GitHub 检查更新（请检查网络或稍后再试）"
    except (ValueError, json.JSONDecodeError):
        api_error = "GitHub 返回的数据格式异常"

    # Fallback via /releases/latest redirect (avoids 60 req/hr unauthenticated API limit)
    fallback = _fetch_via_redirect(
        current_version,
        web_url=web_url,
        timeout=timeout,
        user_agent=user_agent,
    )
    if fallback is not None:
        return (fallback, None)
    return (None, api_error or "无法检查更新，请稍后再试")
