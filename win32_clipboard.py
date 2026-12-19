"""Windows 原生剪貼簿讀寫模組（支援 PNG + CF_DIB 雙格式與防重複處理標記）。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import datetime
import io
import os
import time
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageGrab

from config import EXPORTS_DIR

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# 常數定義
CF_DIB = 8
CF_UNICODETEXT = 13
CF_HDROP = 15
CF_DIBV5 = 17
GMEM_MOVEABLE = 0x0002

# 64-bit 安全宣告
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t

CF_PNG = user32.RegisterClipboardFormatW("PNG")
CF_PROCESSED_MARKER = user32.RegisterClipboardFormatW("WhatsAppHDClip_Processed_v1")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff"}


def get_clipboard_seq() -> int:
    return int(user32.GetClipboardSequenceNumber())


def is_already_processed() -> bool:
    """檢查目前剪貼簿內容是否帶有本工具已強化的標記，避免無限迴圈或重複放大。"""
    return bool(user32.IsClipboardFormatAvailable(CF_PROCESSED_MARKER))


def has_raw_clipboard_image() -> bool:
    """檢查剪貼簿是否直接包含影像（而非檔案清單或純文字）。"""
    if user32.IsClipboardFormatAvailable(CF_HDROP):
        return False
    return bool(
        user32.IsClipboardFormatAvailable(CF_PNG)
        or user32.IsClipboardFormatAvailable(CF_DIB)
        or user32.IsClipboardFormatAvailable(CF_DIBV5)
    )


def _open_clipboard_retry(retries: int = 10, delay: float = 0.04) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def _alloc_and_copy(data: bytes) -> Optional[int]:
    size = len(data)
    hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    if not hmem:
        return None
    ptr = kernel32.GlobalLock(hmem)
    if not ptr:
        kernel32.GlobalFree(hmem)
        return None
    try:
        ctypes.memmove(ptr, data, size)
    finally:
        kernel32.GlobalUnlock(hmem)
    return hmem


def read_clipboard_image(allow_file_drop: bool = False) -> Optional[Image.Image]:
    """從剪貼簿讀取圖片。若 allow_file_drop=True，也支援手動複製的單張圖片檔案。"""
    # 優先嘗試直接讀取 PNG 註冊格式（比 DIB 保留更完整資訊且避免某些 Win11 截圖相容問題）
    if _open_clipboard_retry():
        try:
            if user32.IsClipboardFormatAvailable(CF_PNG):
                hmem = user32.GetClipboardData(CF_PNG)
                if hmem:
                    size = kernel32.GlobalSize(hmem)
                    ptr = kernel32.GlobalLock(hmem)
                    if ptr and size > 0:
                        try:
                            raw = ctypes.string_at(ptr, size)
                        finally:
                            kernel32.GlobalUnlock(hmem)
                        try:
                            img = Image.open(io.BytesIO(raw))
                            img.load()
                            return img
                        except Exception:
                            pass
        finally:
            user32.CloseClipboard()

    # 次選使用 Pillow ImageGrab（支援 CF_DIB / CF_DIBV5 / 檔案清單）
    try:
        grabbed = ImageGrab.grabclipboard()
    except Exception:
        return None

    if isinstance(grabbed, Image.Image):
        return grabbed

    if allow_file_drop and isinstance(grabbed, list) and len(grabbed) == 1:
        p = Path(grabbed[0])
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            try:
                with Image.open(p) as im:
                    return im.copy()
            except Exception:
                return None

    return None


def write_clipboard_image(img: Image.Image, mark_processed: bool = True) -> Tuple[bool, int]:
    """將圖片同時以 PNG 與 CF_DIB 雙格式寫入剪貼簿，確保 WhatsApp 電腦版與網頁版皆完美相容。

    回傳 (是否成功, 寫入後的剪貼簿序號)。
    """
    rgb = img.convert("RGB")

    # 準備 PNG 資料（compress_level=3 兼顧極速與體積）
    png_buf = io.BytesIO()
    rgb.save(png_buf, format="PNG", compress_level=3)
    png_bytes = png_buf.getvalue()

    # 準備 CF_DIB 資料（BMP 去掉前 14 bytes BITMAPFILEHEADER）
    bmp_buf = io.BytesIO()
    rgb.save(bmp_buf, format="BMP")
    dib_bytes = bmp_buf.getvalue()[14:]

    if not _open_clipboard_retry():
        return False, get_clipboard_seq()

    try:
        if not user32.EmptyClipboard():
            return False, get_clipboard_seq()

        ok_any = False

        h_png = _alloc_and_copy(png_bytes)
        if h_png:
            if user32.SetClipboardData(CF_PNG, h_png):
                ok_any = True
            else:
                kernel32.GlobalFree(h_png)

        h_dib = _alloc_and_copy(dib_bytes)
        if h_dib:
            if user32.SetClipboardData(CF_DIB, h_dib):
                ok_any = True
            else:
                kernel32.GlobalFree(h_dib)

        if ok_any and mark_processed:
            marker = _alloc_and_copy(b"1")
            if marker:
                if not user32.SetClipboardData(CF_PROCESSED_MARKER, marker):
                    kernel32.GlobalFree(marker)

        return ok_any, get_clipboard_seq()
    finally:
        user32.CloseClipboard()


def write_clipboard_text(text: str) -> bool:
    """將 Unicode 文字（例如無損 PNG 檔案路徑）寫入剪貼簿。"""
    encoded = (text + "\x00").encode("utf-16-le")
    if not _open_clipboard_retry():
        return False
    try:
        if not user32.EmptyClipboard():
            return False
        hmem = _alloc_and_copy(encoded)
        if not hmem:
            return False
        if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
            kernel32.GlobalFree(hmem)
            return False
        return True
    finally:
        user32.CloseClipboard()


def save_lossless_png_and_copy_path(img: Image.Image, max_files: int = 50) -> Tuple[Path, bool]:
    """將圖片以 100% 無損 PNG 存至 exports/ 並將完整路徑複製到剪貼簿，方便 WhatsApp 走「文件」傳送。"""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    out_path = EXPORTS_DIR / f"WhatsApp_HD_{ts}.png"
    img.convert("RGB").save(out_path, format="PNG", compress_level=6)

    # 自動清理過舊檔案，防止 SSD 空間膨脹
    try:
        pngs = sorted(
            EXPORTS_DIR.glob("WhatsApp_HD_*.png"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in pngs[max(10, max_files):]:
            try:
                old.unlink()
            except Exception:
                pass
    except Exception:
        pass

    copied = write_clipboard_text(str(out_path))
    return out_path, copied
