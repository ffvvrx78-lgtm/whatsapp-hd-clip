"""動態產生清晰高質感的系統匣與視窗圖示（.ico）。"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from config import DATA_DIR

ASSETS_DIR = DATA_DIR / "assets"
ICON_AUTO_PATH = ASSETS_DIR / "tray_auto.ico"
ICON_HOTKEY_PATH = ASSETS_DIR / "tray_hotkey.ico"


def _render_badge(bg_color: tuple[int, int, int], ring_color: tuple[int, int, int], size: int = 128) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    radius = size // 4
    # 外框圓角矩形
    draw.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1],
        radius=radius,
        fill=bg_color,
        outline=ring_color,
        width=max(2, size // 24),
    )

    # 繪製粗體 "HD" 字樣（使用系統字體，無則回退內建）
    font = None
    for font_name in ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf"):
        try:
            font = ImageFont.truetype(font_name, int(size * 0.48))
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()

    text = "HD"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = (size - th) // 2 - bbox[1] - int(size * 0.02)

    # 微陰影讓字體在淺色/深色工作列都銳利
    draw.text((tx + 2, ty + 2), text, font=font, fill=(0, 0, 0, 90))
    draw.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))
    return img


def ensure_icons() -> tuple[Path, Path]:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)]

    if not ICON_AUTO_PATH.exists():
        # WhatsApp 亮綠色（代表自動監聽開啟中）
        auto_img = _render_badge(bg_color=(37, 211, 102), ring_color=(18, 140, 126))
        auto_img.save(ICON_AUTO_PATH, format="ICO", sizes=sizes)

    if not ICON_HOTKEY_PATH.exists():
        # 沉穩藍綠色（代表僅手動快捷鍵模式）
        hk_img = _render_badge(bg_color=(18, 140, 126), ring_color=(7, 94, 84))
        hk_img.save(ICON_HOTKEY_PATH, format="ICO", sizes=sizes)

    return ICON_AUTO_PATH, ICON_HOTKEY_PATH
