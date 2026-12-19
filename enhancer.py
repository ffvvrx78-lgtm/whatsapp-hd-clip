"""WhatsApp 截圖高清防糊影像強化引擎。

核心原理：
1. WhatsApp 對小截圖（長邊小於 ~1600px 或總像素過低）不會提供 HD 選項，會直接以低畫質 JPEG 壓縮。
2. 螢幕截圖的文字筆畫通常為 1px，進 JPEG 4:2:0 色度抽樣後會明顯糊掉與起毛邊。
3. 透過整數倍點對點放大（文字/介面模式）或 Lanczos + 微銳化（照片/混合模式），
   將影像提升至 WhatsApp HD 門檻之上且低於 4096px 上限（預設 <= 3600px），
   讓筆畫加厚抗壓縮，同時穩定觸發 WhatsApp HD 畫質。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple

from PIL import Image, ImageFilter, ImageOps

from config import AppConfig

# 細長比例門檻：超過 3.2:1 或 1:3.2 時，WhatsApp 容易大幅壓低短邊解析度
EXTREME_ASPECT_THRESHOLD = 3.2
TARGET_PADDED_ASPECT = 2.8
MAX_INT_SCALE = 6


@dataclass
class EnhanceResult:
    image: Image.Image
    orig_size: Tuple[int, int]
    new_size: Tuple[int, int]
    scale_factor: float
    padded: bool
    mode_used: str
    note: str


def _flatten_to_rgb(img: Image.Image) -> Image.Image:
    """確保影像為 RGB（若有透明通道則合成至純白背景，避免 WhatsApp 轉 JPEG 變黑底）。"""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return img.convert("RGB")


def _sample_border_color(img: Image.Image) -> Tuple[int, int, int]:
    """取樣四邊像素中位數，讓深色模式截圖自動補深色邊、淺色模式自動補淺色邊。"""
    w, h = img.size
    samples = []
    step_x = max(1, w // 40)
    step_y = max(1, h // 40)
    px = img.load()
    for x in range(0, w, step_x):
        samples.append(px[x, 0])
        samples.append(px[x, h - 1])
    for y in range(0, h, step_y):
        samples.append(px[0, y])
        samples.append(px[w - 1, y])
    if not samples:
        return (255, 255, 255)
    rs = sorted(c[0] for c in samples)
    gs = sorted(c[1] for c in samples)
    bs = sorted(c[2] for c in samples)
    mid = len(samples) // 2
    return (rs[mid], gs[mid], bs[mid])


def _pad_extreme_aspect(img: Image.Image) -> Tuple[Image.Image, bool]:
    """若圖片極度細長，依邊緣主色補齊至合理比例，防止 WhatsApp 壓爛短邊文字。"""
    w, h = img.size
    if w <= 0 or h <= 0:
        return img, False
    aspect = max(w / h, h / w)
    if aspect <= EXTREME_ASPECT_THRESHOLD:
        return img, False

    bg_color = _sample_border_color(img)
    if w > h:
        # 橫向長條（例如單行文字、錯誤訊息條）
        target_h = int(math.ceil(w / TARGET_PADDED_ASPECT))
        pad_total = max(0, target_h - h)
        pad_top = pad_total // 2
        pad_bottom = pad_total - pad_top
        padded = ImageOps.expand(img, border=(0, pad_top, 0, pad_bottom), fill=bg_color)
        return padded, True
    else:
        # 縱向超長截圖（例如長對話或長網頁）
        target_w = int(math.ceil(h / TARGET_PADDED_ASPECT))
        pad_total = max(0, target_w - w)
        pad_left = pad_total // 2
        pad_right = pad_total - pad_left
        padded = ImageOps.expand(img, border=(pad_left, 0, pad_right, 0), fill=bg_color)
        return padded, True


def _choose_integer_scale(w: int, h: int, cfg: AppConfig) -> int:
    """為文字/介面截圖挑選最佳整數放大倍率（不超過 max_edge）。"""
    long_edge = max(w, h)
    if long_edge >= cfg.max_edge:
        return 1

    max_allowed_k = min(MAX_INT_SCALE, cfg.max_edge // long_edge)
    if max_allowed_k <= 1:
        return 1

    # 即使原圖已接近 1920px，若 2x 仍在安全上限內（例如 1080p -> 3840px 若 max_edge 允許），仍建議放大保護 1px 文字
    for k in range(2, max_allowed_k + 1):
        new_long = long_edge * k
        new_pixels = (w * k) * (h * k)
        if new_long >= cfg.min_hd_edge and new_pixels >= cfg.min_hd_pixels:
            return k

    return max_allowed_k


def _choose_smooth_scale(w: int, h: int, cfg: AppConfig) -> float:
    """為照片/混合圖挑選最佳連續縮放倍率。"""
    long_edge = max(w, h)
    pixels = w * h
    if long_edge >= cfg.max_edge:
        return 1.0
    if long_edge >= cfg.min_hd_edge and pixels >= cfg.min_hd_pixels:
        # 已達 HD 門檻，僅若離上限還遠則適度放大 1.5x（上限 max_edge）強化抗壓縮
        return min(1.5, cfg.max_edge / long_edge)

    scale_edge = cfg.min_hd_edge / long_edge
    scale_area = math.sqrt(cfg.min_hd_pixels / max(1, pixels))
    desired = max(2.0, scale_edge, scale_area)
    max_scale = min(4.0, cfg.max_edge / long_edge)
    return max(1.0, min(desired, max_scale))


def enhance_screenshot(img: Image.Image, cfg: AppConfig) -> EnhanceResult:
    """執行截圖防糊高清強化。"""
    rgb = _flatten_to_rgb(img)
    orig_size = rgb.size
    work = rgb

    padded = False
    if cfg.pad_extreme_aspect:
        work, padded = _pad_extreme_aspect(work)

    w, h = work.size

    if cfg.enhance_mode == "crisp":
        k = _choose_integer_scale(w, h, cfg)
        if k > 1:
            out = work.resize((w * k, h * k), resample=Image.Resampling.NEAREST)
            scale_used = float(k)
            note = f"文字無模糊 {k}× 放大"
        else:
            # 原圖已夠大（超過 max_edge 的一半以上），若還沒超過 3840 可做極輕微銳化避免發軟
            if max(w, h) < cfg.min_hd_edge:
                scale_used = min(cfg.max_edge / max(w, h), 2.0)
                nw, nh = int(round(w * scale_used)), int(round(h * scale_used))
                out = work.resize((nw, nh), resample=Image.Resampling.LANCZOS)
                out = out.filter(ImageFilter.UnsharpMask(radius=0.8, percent=70, threshold=2))
                note = f"高清補齊 {scale_used:.2f}×"
            else:
                out = work
                scale_used = 1.0
                note = "原圖已達 HD 規格"
    else:
        scale_used = _choose_smooth_scale(w, h, cfg)
        if scale_used > 1.02:
            nw = int(round(w * scale_used))
            nh = int(round(h * scale_used))
            out = work.resize((nw, nh), resample=Image.Resampling.LANCZOS)
            out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=85, threshold=2))
            note = f"高清插值 {scale_used:.2f}× + 銳化"
        else:
            out = work.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=3))
            scale_used = 1.0
            note = "原圖微銳化"

    if padded:
        note += "（已補邊）"

    return EnhanceResult(
        image=out,
        orig_size=orig_size,
        new_size=out.size,
        scale_factor=scale_used,
        padded=padded,
        mode_used=cfg.enhance_mode,
        note=note,
    )

