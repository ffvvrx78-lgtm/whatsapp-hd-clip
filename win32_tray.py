"""Windows 原生系統匣、全域快捷鍵與剪貼簿事件監聽引擎（零第三方依賴）。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# 視窗訊息常數
WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_HOTKEY = 0x0312
WM_CLIPBOARDUPDATE = 0x031D
WM_USER = 0x0400

WM_TRAYICON = WM_USER + 20
WM_APP_UPDATE_TRAY = WM_USER + 21
WM_APP_RELOAD_HOTKEYS = WM_USER + 22
WM_APP_NOTIFY = WM_USER + 23
WM_APP_QUIT = WM_USER + 24

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

# 系統匣常數
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002

NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010

NIIF_NONE = 0x00000000
NIIF_INFO = 0x00000001
NIIF_WARNING = 0x00000002
NIIF_NOSOUND = 0x00000010

# 選單常數
MF_STRING = 0x00000000
MF_GRAYED = 0x00000001
MF_CHECKED = 0x00000008
MF_SEPARATOR = 0x00000800
TPM_RIGHTBUTTON = 0x0002
TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020

# 圖示載入常數
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040

# 快捷鍵修飾鍵
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

HOTKEY_ID_ENHANCE = 101
HOTKEY_ID_DOCUMENT = 102

# 右鍵選單項目 ID
CMD_ENHANCE_NOW = 2001
CMD_EXPORT_DOC = 2002
CMD_MODE_AUTO = 2010
CMD_MODE_HOTKEY = 2011
CMD_ENHANCE_CRISP = 2020
CMD_ENHANCE_SMOOTH = 2021
CMD_TOGGLE_PAD = 2030
CMD_OPEN_SETTINGS = 2040
CMD_OPEN_EXPORTS = 2041
CMD_EXIT = 2099

# 64-bit Win32 型別
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wintypes.HICON),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", WPARAM),
        ("lParam", LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
        ("lPrivate", wintypes.DWORD),
    ]


# 64-bit 安全宣告
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.LoadImageW.restype = wintypes.HANDLE
user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyIcon.restype = wintypes.BOOL
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.AddClipboardFormatListener.argtypes = [wintypes.HWND]
user32.AddClipboardFormatListener.restype = wintypes.BOOL
user32.RemoveClipboardFormatListener.argtypes = [wintypes.HWND]
user32.RemoveClipboardFormatListener.restype = wintypes.BOOL
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL

WM_TASKBARCREATED = user32.RegisterWindowMessageW("TaskbarCreated")
WINDOW_CLASS_NAME = "WhatsAppHDClipTrayWnd_v1"
ERROR_ALREADY_EXISTS = 183


# 常用按鍵虛擬碼對照表
VK_MAP: Dict[str, int] = {
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): ord(str(d)) for d in range(10)},
    **{f"F{i}": 0x70 + (i - 1) for i in range(1, 13)},
    "SPACE": 0x20,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
}


def parse_hotkey(hotkey_str: str) -> Optional[Tuple[int, int]]:
    """將例如 'Ctrl+Alt+H' 轉成 (modifiers, vk_code)。"""
    if not hotkey_str:
        return None
    parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods = MOD_NOREPEAT
    vk = None
    for part in parts[:-1]:
        if part in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif part == "ALT":
            mods |= MOD_ALT
        elif part == "SHIFT":
            mods |= MOD_SHIFT
        elif part in ("WIN", "SUPER"):
            mods |= MOD_WIN
        else:
            return None
    key = parts[-1]
    vk = VK_MAP.get(key)
    if vk is None or mods == MOD_NOREPEAT:
        return None
    return mods, vk


def acquire_single_instance(mutex_name: str = "Local\\WhatsAppHDClip_Mutex_v1") -> Optional[int]:
    """確保單一執行個體；若已開啟，喚醒既有視窗並回傳 None。"""
    handle = kernel32.CreateMutexW(None, False, mutex_name)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        existing_hwnd = user32.FindWindowW(WINDOW_CLASS_NAME, None)
        if existing_hwnd:
            user32.PostMessageW(existing_hwnd, WM_COMMAND, CMD_OPEN_SETTINGS, 0)
        return None
    return handle


class TrayHost:
    """在專屬執行緒中運行 Win32 訊息迴圈，負責系統匣、剪貼簿監聽與全域快捷鍵。"""

    def __init__(
        self,
        icon_auto: Path,
        icon_hotkey: Path,
        get_state: Callable[[], dict],
        on_clipboard_update: Callable[[], None],
        on_command: Callable[[int], None],
        on_hotkey: Callable[[int], None],
    ) -> None:
        self.icon_auto_path = icon_auto
        self.icon_hotkey_path = icon_hotkey
        self.get_state = get_state
        self.on_clipboard_update = on_clipboard_update
        self.on_command = on_command
        self.on_hotkey = on_hotkey

        self.hwnd: Optional[int] = None
        self._hicon_auto: Optional[int] = None
        self._hicon_hotkey: Optional[int] = None
        self._ready = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._wndproc_ref = WNDPROC(self._wndproc)
        self._notify_lock = threading.Lock()
        self._pending_notify: Optional[Tuple[str, str, int]] = None
        self.hotkey_status: Dict[int, bool] = {
            HOTKEY_ID_ENHANCE: False,
            HOTKEY_ID_DOCUMENT: False,
        }

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_loop, name="Win32TrayThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5.0)

    def stop(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def refresh_tray(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_UPDATE_TRAY, 0, 0)

    def reload_hotkeys(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_RELOAD_HOTKEYS, 0, 0)

    def show_notification(self, title: str, message: str, warning: bool = False) -> None:
        flags = (NIIF_WARNING if warning else NIIF_INFO) | NIIF_NOSOUND
        with self._notify_lock:
            self._pending_notify = (title[:63], message[:255], flags)
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_NOTIFY, 0, 0)

    def _load_icon(self, path: Path) -> Optional[int]:
        return user32.LoadImageW(
            None,
            str(path),
            IMAGE_ICON,
            0,
            0,
            LR_LOADFROMFILE | LR_DEFAULTSIZE,
        )

    def _current_icon_and_tip(self) -> Tuple[Optional[int], str]:
        st = self.get_state()
        is_auto = st.get("trigger_mode") == "auto"
        hicon = self._hicon_auto if is_auto else self._hicon_hotkey
        mode_text = "自動監聽中" if is_auto else "手動快捷鍵模式"
        hk = st.get("hotkey_enhance", "Ctrl+Alt+H")
        tip = f"WhatsApp 截圖高清工具｜{mode_text} ({hk})"
        return hicon, tip[:127]

    def _add_tray_icon(self) -> None:
        if not self.hwnd:
            return
        hicon, tip = self._current_icon_and_tip()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = hicon or 0
        nid.szTip = tip
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

    def _update_tray_icon(self) -> None:
        if not self.hwnd:
            return
        hicon, tip = self._current_icon_and_tip()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_ICON | NIF_TIP
        nid.hIcon = hicon or 0
        nid.szTip = tip
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def _send_balloon(self) -> None:
        if not self.hwnd:
            return
        with self._notify_lock:
            item = self._pending_notify
            self._pending_notify = None
        if not item:
            return
        title, msg, info_flags = item
        hicon, tip = self._current_icon_and_tip()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_INFO | NIF_TIP | NIF_ICON
        nid.hIcon = hicon or 0
        nid.szTip = tip
        nid.szInfoTitle = title
        nid.szInfo = msg
        nid.dwInfoFlags = info_flags
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def _remove_tray_icon(self) -> None:
        if not self.hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def _register_all_hotkeys(self) -> None:
        if not self.hwnd:
            return
        user32.UnregisterHotKey(self.hwnd, HOTKEY_ID_ENHANCE)
        user32.UnregisterHotKey(self.hwnd, HOTKEY_ID_DOCUMENT)

        st = self.get_state()
        for hid, key_name in (
            (HOTKEY_ID_ENHANCE, st.get("hotkey_enhance", "Ctrl+Alt+H")),
            (HOTKEY_ID_DOCUMENT, st.get("hotkey_document", "Ctrl+Alt+D")),
        ):
            parsed = parse_hotkey(key_name)
            if parsed:
                mods, vk = parsed
                ok = bool(user32.RegisterHotKey(self.hwnd, hid, mods, vk))
                self.hotkey_status[hid] = ok
            else:
                self.hotkey_status[hid] = False

    def _show_context_menu(self) -> None:
        if not self.hwnd:
            return
        st = self.get_state()
        hmenu = user32.CreatePopupMenu()
        if not hmenu:
            return
        try:
            hk_e = st.get("hotkey_enhance", "Ctrl+Alt+H")
            hk_d = st.get("hotkey_document", "Ctrl+Alt+D")
            is_auto = st.get("trigger_mode") == "auto"
            is_crisp = st.get("enhance_mode") == "crisp"
            is_pad = bool(st.get("pad_extreme_aspect", True))

            user32.AppendMenuW(hmenu, MF_STRING, CMD_ENHANCE_NOW, f"⚡ 立即強化剪貼簿截圖 ({hk_e})")
            user32.AppendMenuW(hmenu, MF_STRING, CMD_EXPORT_DOC, f"📄 存成無損 PNG 並複製路徑 ({hk_d})")
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)

            user32.AppendMenuW(
                hmenu,
                MF_STRING | (MF_CHECKED if is_auto else 0),
                CMD_MODE_AUTO,
                "觸發方式：全自動監聽剪貼簿",
            )
            user32.AppendMenuW(
                hmenu,
                MF_STRING | (MF_CHECKED if not is_auto else 0),
                CMD_MODE_HOTKEY,
                "觸發方式：僅手動按快捷鍵",
            )
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)

            user32.AppendMenuW(
                hmenu,
                MF_STRING | (MF_CHECKED if is_crisp else 0),
                CMD_ENHANCE_CRISP,
                "畫質：文字／介面（整數倍無模糊）",
            )
            user32.AppendMenuW(
                hmenu,
                MF_STRING | (MF_CHECKED if not is_crisp else 0),
                CMD_ENHANCE_SMOOTH,
                "畫質：照片／混合（高清插值＋銳化）",
            )
            user32.AppendMenuW(
                hmenu,
                MF_STRING | (MF_CHECKED if is_pad else 0),
                CMD_TOGGLE_PAD,
                "細長截圖自動補邊（防長圖壓糊）",
            )
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)

            user32.AppendMenuW(hmenu, MF_STRING, CMD_OPEN_SETTINGS, "⚙ 開啟設定視窗...")
            user32.AppendMenuW(hmenu, MF_STRING, CMD_OPEN_EXPORTS, "📂 開啟無損 PNG 資料夾")
            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(hmenu, MF_STRING, CMD_EXIT, "❌ 結束程式")

            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            user32.TrackPopupMenu(
                hmenu,
                TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON,
                pt.x,
                pt.y,
                0,
                self.hwnd,
                None,
            )
            user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        finally:
            user32.DestroyMenu(hmenu)

    def _wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_TRAYICON:
            event = lparam & 0xFFFF
            if event == WM_RBUTTONUP:
                self._show_context_menu()
                return 0
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.on_command(CMD_OPEN_SETTINGS)
                return 0
        elif msg == WM_COMMAND:
            cmd_id = wparam & 0xFFFF
            self.on_command(cmd_id)
            return 0
        elif msg == WM_HOTKEY:
            self.on_hotkey(int(wparam))
            return 0
        elif msg == WM_CLIPBOARDUPDATE:
            self.on_clipboard_update()
            return 0
        elif msg == WM_APP_UPDATE_TRAY:
            self._update_tray_icon()
            return 0
        elif msg == WM_APP_RELOAD_HOTKEYS:
            self._register_all_hotkeys()
            self._update_tray_icon()
            return 0
        elif msg == WM_APP_NOTIFY:
            self._send_balloon()
            return 0
        elif msg == WM_APP_QUIT:
            user32.DestroyWindow(hwnd)
            return 0
        elif msg == WM_TASKBARCREATED and WM_TASKBARCREATED != 0:
            self._add_tray_icon()
            return 0
        elif msg == WM_DESTROY:
            user32.RemoveClipboardFormatListener(hwnd)
            user32.UnregisterHotKey(hwnd, HOTKEY_ID_ENHANCE)
            user32.UnregisterHotKey(hwnd, HOTKEY_ID_DOCUMENT)
            self._remove_tray_icon()
            user32.PostQuitMessage(0)
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run_loop(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        self._hicon_auto = self._load_icon(self.icon_auto_path)
        self._hicon_hotkey = self._load_icon(self.icon_hotkey_path)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = WINDOW_CLASS_NAME
        user32.RegisterClassExW(ctypes.byref(wc))

        self.hwnd = user32.CreateWindowExW(
            0,
            WINDOW_CLASS_NAME,
            "WhatsAppHDClipTrayHost",
            0,
            0, 0, 0, 0,
            None,
            None,
            hinst,
            None,
        )

        if self.hwnd:
            user32.AddClipboardFormatListener(self.hwnd)
            self._add_tray_icon()
            self._register_all_hotkeys()

        self._ready.set()

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._hicon_auto:
            user32.DestroyIcon(self._hicon_auto)
        if self._hicon_hotkey:
            user32.DestroyIcon(self._hicon_hotkey)
