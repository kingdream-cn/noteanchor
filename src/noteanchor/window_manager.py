"""Session detection and X11 EWMH window-layer management with safe Wayland fallback."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import os
from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QWidget

_NET_WM_STATE_REMOVE = 0
_NET_WM_STATE_ADD = 1
_CLIENT_MESSAGE = 33
_SUBSTRUCTURE_NOTIFY_MASK = 1 << 19
_SUBSTRUCTURE_REDIRECT_MASK = 1 << 20


@dataclass(frozen=True)
class SessionInfo:
    session_type: str  # "x11", "wayland", or "unknown"
    is_wayland: bool
    is_x11: bool
    supports_desktop_anchor: bool
    notice: str = ""


def detect_session(env: Optional[dict] = None) -> SessionInfo:
    """Detect real desktop compositor session (even when Qt runs under XWayland)."""
    source = env if env is not None else os.environ
    xdg_type = (source.get("XDG_SESSION_TYPE") or "").strip().lower()
    wayland_display = (source.get("WAYLAND_DISPLAY") or "").strip()
    x11_display = (source.get("DISPLAY") or "").strip()

    if xdg_type == "wayland" or bool(wayland_display):
        return SessionInfo(
            session_type="wayland",
            is_wayland=True,
            is_x11=False,
            supports_desktop_anchor=False,
            notice=(
                "检测到当前为 Wayland 会话：系统限制窗口固定到桌面底层与自动定位，"
                "已自动切换为常规窗口 + 托盘模式（如需贴桌面底层，可在登录页选择 Ubuntu on Xorg）。"
            ),
        )

    if xdg_type == "x11" or bool(x11_display):
        return SessionInfo(
            session_type="x11",
            is_wayland=False,
            is_x11=True,
            supports_desktop_anchor=True,
        )

    return SessionInfo(
        session_type="unknown",
        is_wayland=False,
        is_x11=False,
        supports_desktop_anchor=False,
        notice="未检测到标准 X11 会话，已使用常规窗口模式运行。",
    )


def is_native_wayland_qt() -> bool:
    """Return True when Qt itself is using a Wayland QPA backend."""
    app = QApplication.instance()
    if app is None:
        return False
    return (app.platformName() or "").strip().lower().startswith("wayland")


def edge_mask_to_qt_edges(edges_mask: int) -> Qt.Edges:
    """Convert internal 4-bit edge mask (1=L, 2=R, 4=T, 8=B) into Qt.Edges."""
    qt_edges = Qt.Edges()
    if edges_mask & 1:
        qt_edges |= Qt.LeftEdge
    if edges_mask & 2:
        qt_edges |= Qt.RightEdge
    if edges_mask & 4:
        qt_edges |= Qt.TopEdge
    if edges_mask & 8:
        qt_edges |= Qt.BottomEdge
    return qt_edges


def try_start_system_move(widget: QWidget) -> bool:
    """Request compositor-managed interactive move (required on native Wayland)."""
    wh = widget.windowHandle()
    if wh is None or not hasattr(wh, "startSystemMove"):
        return False
    try:
        return bool(wh.startSystemMove())
    except Exception:
        return False


def try_start_system_resize(widget: QWidget, edges_mask: int) -> bool:
    """Request compositor-managed interactive resize (required on native Wayland)."""
    qt_edges = edge_mask_to_qt_edges(edges_mask)
    if not qt_edges:
        return False
    wh = widget.windowHandle()
    if wh is None or not hasattr(wh, "startSystemResize"):
        return False
    try:
        return bool(wh.startSystemResize(qt_edges))
    except Exception:
        return False


class _ClientMessageData(ctypes.Union):
    _fields_ = [
        ("b", ctypes.c_char * 20),
        ("s", ctypes.c_short * 10),
        ("l", ctypes.c_long * 5),
    ]


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", _ClientMessageData),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [
        ("type", ctypes.c_int),
        ("xclient", _XClientMessageEvent),
        ("pad", ctypes.c_long * 24),
    ]


class _X11Helper:
    """Minimal libX11.so.6 ctypes bridge for EWMH _NET_WM_STATE messages."""

    def __init__(self) -> None:
        self._lib = None
        try:
            lib = ctypes.CDLL("libX11.so.6")
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XOpenDisplay.restype = ctypes.c_void_p

            lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            lib.XDefaultRootWindow.restype = ctypes.c_ulong

            lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            lib.XInternAtom.restype = ctypes.c_ulong

            lib.XSendEvent.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_long,
                ctypes.c_void_p,
            ]
            lib.XSendEvent.restype = ctypes.c_int

            lib.XFlush.argtypes = [ctypes.c_void_p]
            lib.XFlush.restype = ctypes.c_int

            lib.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            lib.XRaiseWindow.restype = ctypes.c_int

            lib.XLowerWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            lib.XLowerWindow.restype = ctypes.c_int

            lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
            lib.XCloseDisplay.restype = ctypes.c_int

            self._lib = lib
        except OSError:
            self._lib = None

    @property
    def available(self) -> bool:
        return self._lib is not None

    def _send_client_message(
        self,
        display,
        root: int,
        win_id: int,
        msg_type: int,
        l0: int,
        l1: int = 0,
        l2: int = 0,
        l3: int = 0,
        l4: int = 0,
    ) -> None:
        ev = _XEvent()
        ev.xclient.type = _CLIENT_MESSAGE
        ev.xclient.serial = 0
        ev.xclient.send_event = 1
        ev.xclient.display = display
        ev.xclient.window = win_id
        ev.xclient.message_type = msg_type
        ev.xclient.format = 32
        ev.xclient.data.l[0] = l0
        ev.xclient.data.l[1] = l1
        ev.xclient.data.l[2] = l2
        ev.xclient.data.l[3] = l3
        ev.xclient.data.l[4] = l4
        mask = _SUBSTRUCTURE_REDIRECT_MASK | _SUBSTRUCTURE_NOTIFY_MASK
        self._lib.XSendEvent(display, root, 0, mask, ctypes.byref(ev))

    def send_wm_state(
        self,
        win_id: int,
        action: int,
        atom1_name: bytes,
        atom2_name: Optional[bytes] = None,
    ) -> bool:
        if self._lib is None or not win_id:
            return False
        display = self._lib.XOpenDisplay(None)
        if not display:
            return False
        try:
            root = self._lib.XDefaultRootWindow(display)
            net_wm_state = self._lib.XInternAtom(display, b"_NET_WM_STATE", 0)
            atom1 = self._lib.XInternAtom(display, atom1_name, 0)
            atom2 = self._lib.XInternAtom(display, atom2_name, 0) if atom2_name else 0
            if not net_wm_state or not atom1:
                return False
            self._send_client_message(display, root, win_id, net_wm_state, action, atom1, atom2, 1, 0)
            self._lib.XFlush(display)
            return True
        except Exception:
            return False
        finally:
            self._lib.XCloseDisplay(display)

    def raise_above_normal(self, win_id: int) -> bool:
        """Atomically remove _NET_WM_STATE_BELOW, activate (source=2), and XRaiseWindow."""
        if self._lib is None or not win_id:
            return False
        display = self._lib.XOpenDisplay(None)
        if not display:
            return False
        try:
            root = self._lib.XDefaultRootWindow(display)
            net_wm_state = self._lib.XInternAtom(display, b"_NET_WM_STATE", 0)
            below = self._lib.XInternAtom(display, b"_NET_WM_STATE_BELOW", 0)
            active = self._lib.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 0)
            if net_wm_state and below:
                self._send_client_message(
                    display, root, win_id, net_wm_state, _NET_WM_STATE_REMOVE, below, 0, 2, 0
                )
            if active:
                self._send_client_message(display, root, win_id, active, 2, 0, 0, 0, 0)
            self._lib.XRaiseWindow(display, win_id)
            self._lib.XFlush(display)
            return True
        except Exception:
            return False
        finally:
            self._lib.XCloseDisplay(display)

    def sink_below_normal(self, win_id: int) -> bool:
        """Atomically remove ABOVE, add BELOW, and XLowerWindow."""
        if self._lib is None or not win_id:
            return False
        display = self._lib.XOpenDisplay(None)
        if not display:
            return False
        try:
            root = self._lib.XDefaultRootWindow(display)
            net_wm_state = self._lib.XInternAtom(display, b"_NET_WM_STATE", 0)
            above = self._lib.XInternAtom(display, b"_NET_WM_STATE_ABOVE", 0)
            below = self._lib.XInternAtom(display, b"_NET_WM_STATE_BELOW", 0)
            if net_wm_state and above:
                self._send_client_message(
                    display, root, win_id, net_wm_state, _NET_WM_STATE_REMOVE, above, 0, 2, 0
                )
            if net_wm_state and below:
                self._send_client_message(
                    display, root, win_id, net_wm_state, _NET_WM_STATE_ADD, below, 0, 2, 0
                )
            self._lib.XLowerWindow(display, win_id)
            self._lib.XFlush(display)
            return True
        except Exception:
            return False
        finally:
            self._lib.XCloseDisplay(display)


class WindowLayerManager:
    """Applies desktop-anchor / pinned / normal modes cleanly across X11 and Wayland."""

    def __init__(self, session: Optional[SessionInfo] = None) -> None:
        self.session = session if session is not None else detect_session()
        self._x11 = _X11Helper() if self.session.supports_desktop_anchor else None

    @property
    def supports_desktop_anchor(self) -> bool:
        return bool(self.session.supports_desktop_anchor and self._x11 and self._x11.available)

    @property
    def prefers_system_move_resize(self) -> bool:
        """True on Wayland sessions / Wayland QPA where client move() is ignored by compositors."""
        return bool(self.session.is_wayland or is_native_wayland_qt())

    def effective_mode(self, requested_mode: str) -> str:
        if not self.supports_desktop_anchor and requested_mode == "desktop":
            return "normal"
        if requested_mode not in ("desktop", "pinned", "normal"):
            return "desktop" if self.supports_desktop_anchor else "normal"
        return requested_mode

    def apply(self, widget: QWidget, requested_mode: str) -> str:
        """Apply window stacking/taskbar hints. Returns actual mode applied."""
        mode = self.effective_mode(requested_mode)
        if not self.supports_desktop_anchor or self._x11 is None:
            # Wayland / non-X11: never invoke X11 EWMH hints.
            return mode

        win_id = int(widget.winId())
        if not win_id:
            return mode

        if mode == "desktop":
            self._x11.send_wm_state(win_id, _NET_WM_STATE_REMOVE, b"_NET_WM_STATE_ABOVE")
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_ADD,
                b"_NET_WM_STATE_BELOW",
                b"_NET_WM_STATE_STICKY",
            )
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_ADD,
                b"_NET_WM_STATE_SKIP_TASKBAR",
                b"_NET_WM_STATE_SKIP_PAGER",
            )
        elif mode == "pinned":
            self._x11.send_wm_state(win_id, _NET_WM_STATE_REMOVE, b"_NET_WM_STATE_BELOW")
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_ADD,
                b"_NET_WM_STATE_ABOVE",
                b"_NET_WM_STATE_STICKY",
            )
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_ADD,
                b"_NET_WM_STATE_SKIP_TASKBAR",
                b"_NET_WM_STATE_SKIP_PAGER",
            )
        else:  # normal
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_REMOVE,
                b"_NET_WM_STATE_BELOW",
                b"_NET_WM_STATE_ABOVE",
            )
            self._x11.send_wm_state(
                win_id,
                _NET_WM_STATE_REMOVE,
                b"_NET_WM_STATE_SKIP_TASKBAR",
                b"_NET_WM_STATE_SKIP_PAGER",
            )
            self._x11.send_wm_state(win_id, _NET_WM_STATE_REMOVE, b"_NET_WM_STATE_STICKY")

        return mode

    def set_desktop_raised(self, widget: QWidget, raised: bool) -> bool:
        """Temporarily raise a desktop-anchored X11 window on focus, or sink it back on blur."""
        if not self.supports_desktop_anchor or self._x11 is None:
            return False

        win_id = int(widget.winId())
        if not win_id:
            return False

        if raised:
            if hasattr(self._x11, "raise_above_normal"):
                self._x11.raise_above_normal(win_id)
            else:
                self._x11.send_wm_state(win_id, _NET_WM_STATE_REMOVE, b"_NET_WM_STATE_BELOW")
            widget.raise_()
        else:
            if hasattr(self._x11, "sink_below_normal"):
                self._x11.sink_below_normal(win_id)
            else:
                self._x11.send_wm_state(win_id, _NET_WM_STATE_REMOVE, b"_NET_WM_STATE_ABOVE")
                self._x11.send_wm_state(win_id, _NET_WM_STATE_ADD, b"_NET_WM_STATE_BELOW")
            widget.lower()
        return True

    def raise_window_x11(self, widget: QWidget) -> bool:
        """Follow-up raise on the same X11 connection after Mutter re-layers the window."""
        if not self.supports_desktop_anchor or self._x11 is None:
            return False
        win_id = int(widget.winId())
        if not win_id:
            return False
        if hasattr(self._x11, "raise_above_normal"):
            self._x11.raise_above_normal(win_id)
        widget.raise_()
        return True
