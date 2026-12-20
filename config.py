"""設定管理模組：負責讀寫 config.json 與開機自動啟動捷徑。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
# 單檔 .exe 執行時將設定、圖示快取與無損原圖放至 %LOCALAPPDATA%\WhatsAppHDClip，避免弄亂使用者桌面
DATA_DIR = (
    Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "WhatsAppHDClip"
    if IS_FROZEN
    else APP_DIR
)
CONFIG_PATH = DATA_DIR / "config.json"
EXPORTS_DIR = DATA_DIR / "exports"
STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
STARTUP_LNK_NAME = "WhatsApp截圖高清工具.lnk"


@dataclass
class AppConfig:
    # 觸發方式："hotkey"（僅快捷鍵手動觸發）或 "auto"（自動監聽剪貼簿 + 快捷鍵可用）
    trigger_mode: str = "auto"
    # 強化模式："crisp"（文字/介面整數倍無模糊）或 "smooth"（照片/混合 Lanczos + 銳化）
    enhance_mode: str = "crisp"
    # 目標最大邊長（3840px 安全低於 WhatsApp HD 4096px 上限，且可讓 1080p 截圖完美 2× 整數放大）
    max_edge: int = 3840
    # 最低目標長邊（確保跨過 WhatsApp HD 門檻）
    min_hd_edge: int = 2200
    # 最低目標總像素（確保細小截圖也能觸發 HD）
    min_hd_pixels: int = 2_200_000
    # 細長截圖自動補邊（防 WhatsApp 過度壓縮長條圖）
    pad_extreme_aspect: bool = True
    # 是否顯示右下角系統通知
    show_notifications: bool = True
    # 快捷鍵設定（格式如 "Ctrl+Alt+H"）
    hotkey_enhance: str = "Ctrl+Alt+H"
    hotkey_document: str = "Ctrl+Alt+D"
    # 無損 PNG 保留上限筆數（避免佔用 SSD）
    max_export_files: int = 50


def load_config() -> AppConfig:
    cfg = AppConfig()
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in asdict(cfg).keys():
                    if key in raw:
                        setattr(cfg, key, raw[key])
        except Exception:
            pass
    # 欄位邊界保護
    if cfg.trigger_mode not in ("auto", "hotkey"):
        cfg.trigger_mode = "auto"
    if cfg.enhance_mode not in ("crisp", "smooth"):
        cfg.enhance_mode = "crisp"
    cfg.max_edge = max(2000, min(3960, int(cfg.max_edge)))
    cfg.min_hd_edge = max(1600, min(cfg.max_edge, int(cfg.min_hd_edge)))
    cfg.min_hd_pixels = max(1_000_000, min(8_000_000, int(cfg.min_hd_pixels)))
    return cfg


def save_config(cfg: AppConfig) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_startup_lnk_path() -> Path:
    return STARTUP_DIR / STARTUP_LNK_NAME


def is_autostart_enabled() -> bool:
    return get_startup_lnk_path().exists()


def set_autostart(enabled: bool) -> bool:
    lnk = get_startup_lnk_path()
    try:
        if not enabled:
            if lnk.exists():
                lnk.unlink()
            return True
        if IS_FROZEN:
            target_path = Path(sys.executable).resolve()
        else:
            target_path = APP_DIR / "啟動_WhatsApp截圖高清工具.vbs"
        if not target_path.exists():
            return False
        STARTUP_DIR.mkdir(parents=True, exist_ok=True)
        # 使用 Windows 內建 WScript.Shell 建立標準 .lnk 捷徑
        ps_script = (
            "$ws = New-Object -ComObject WScript.Shell; "
            f"$s = $ws.CreateShortcut('{str(lnk)}'); "
            f"$s.TargetPath = '{str(target_path)}'; "
            "$s.Arguments = '--tray'; "
            f"$s.WorkingDirectory = '{str(target_path.parent)}'; "
            "$s.Description = 'WhatsApp 截圖高清防糊工具'; "
            "$s.Save()"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=10,
        )
        return res.returncode == 0
    except Exception:
        return False
