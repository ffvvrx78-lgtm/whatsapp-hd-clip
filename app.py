"""WhatsApp 截圖高清防糊工具 — 主程式與雙分頁設定介面。"""

from __future__ import annotations

import ctypes
import datetime
import os
import sys
import threading
import time
import tkinter as tk
from dataclasses import asdict
from tkinter import messagebox, ttk
from typing import Optional

from PIL import Image

from config import (
    EXPORTS_DIR,
    AppConfig,
    is_autostart_enabled,
    load_config,
    save_config,
    set_autostart,
)
from enhancer import enhance_screenshot
from icon_gen import ensure_icons
from win32_clipboard import (
    get_clipboard_seq,
    has_raw_clipboard_image,
    is_already_processed,
    read_clipboard_image,
    save_lossless_png_and_copy_path,
    write_clipboard_image,
)
from win32_tray import (
    CMD_ENHANCE_CRISP,
    CMD_ENHANCE_NOW,
    CMD_ENHANCE_SMOOTH,
    CMD_EXIT,
    CMD_EXPORT_DOC,
    CMD_MODE_AUTO,
    CMD_MODE_HOTKEY,
    CMD_OPEN_EXPORTS,
    CMD_OPEN_SETTINGS,
    CMD_TOGGLE_PAD,
    HOTKEY_ID_DOCUMENT,
    HOTKEY_ID_ENHANCE,
    TrayHost,
    acquire_single_instance,
    parse_hotkey,
)


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class WhatsAppHDApp:
    def __init__(self, start_hidden: bool = False) -> None:
        self.cfg: AppConfig = load_config()
        self._lock = threading.Lock()
        self._process_lock = threading.Lock()
        self._debounce_timer: Optional[threading.Timer] = None
        self._last_written_seq: int = -1
        self._last_orig_img: Optional[Image.Image] = None
        self._last_orig_seq: int = -1
        self._first_hide_notified: bool = False
        self._exiting: bool = False

        self.icon_auto, self.icon_hotkey = ensure_icons()

        # 建立 Tkinter 主視窗
        self.root = tk.Tk()
        self.root.title("WhatsApp 截圖高清防糊工具")
        self.root.configure(bg="#F4F6F8")
        self.root.resizable(False, False)
        try:
            self.root.iconbitmap(str(self.icon_auto))
        except Exception:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_to_tray)

        self._init_styles()
        self._build_ui()
        self._sync_ui_from_config()

        # 啟動 Win32 系統匣與全域快捷鍵引擎
        self.tray = TrayHost(
            icon_auto=self.icon_auto,
            icon_hotkey=self.icon_hotkey,
            get_state=self._get_state_snapshot,
            on_clipboard_update=self._on_clipboard_update,
            on_command=self._on_tray_command,
            on_hotkey=self._on_hotkey,
        )
        self.tray.start()
        self._update_hotkey_badges()

        if start_hidden:
            self.root.withdraw()
        else:
            self._center_window()
            self.root.deiconify()

    # ── UI 樣式與版面 ──────────────────────────────────────────────────────────

    def _init_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except Exception:
            pass

        base_font = ("Microsoft JhengHei UI", 9)
        bold_font = ("Microsoft JhengHei UI", 9, "bold")
        title_font = ("Microsoft JhengHei UI", 12, "bold")

        style.configure("Bg.TFrame", background="#F4F6F8")
        style.configure("Card.TFrame", background="#FFFFFF")
        style.configure("Title.TLabel", background="#128C7E", foreground="#FFFFFF", font=title_font)
        style.configure("SubTitle.TLabel", background="#128C7E", foreground="#DCF8C6", font=("Microsoft JhengHei UI", 8))
        style.configure("Section.TLabel", background="#FFFFFF", foreground="#075E54", font=bold_font)
        style.configure("WarnSection.TLabel", background="#FFF7ED", foreground="#9A3412", font=bold_font)
        style.configure("Card.TLabel", background="#FFFFFF", foreground="#222222", font=base_font)
        style.configure("Muted.TLabel", background="#FFFFFF", foreground="#667085", font=("Microsoft JhengHei UI", 8))
        style.configure("Card.TRadiobutton", background="#FFFFFF", foreground="#1F2937", font=base_font)
        style.configure("Card.TCheckbutton", background="#FFFFFF", foreground="#1F2937", font=base_font)
        style.configure("Accent.TButton", font=bold_font, padding=(11, 5))
        style.configure("Normal.TButton", font=base_font, padding=(10, 5))
        style.configure("TNotebook", background="#F4F6F8")
        style.configure("TNotebook.Tab", font=bold_font, padding=(14, 6))

    def _make_card(
        self,
        parent: tk.Widget,
        title: str,
        bg: str = "#FFFFFF",
        border: str = "#E2E8F0",
        title_style: str = "Section.TLabel",
    ) -> tk.Frame:
        outer = tk.Frame(parent, bg=border, bd=0, padx=1, pady=1)
        outer.pack(fill="x", pady=(0, 8))
        inner = tk.Frame(outer, bg=bg, padx=13, pady=9)
        inner.pack(fill="x")
        ttk.Label(inner, text=title, style=title_style).pack(anchor="w", pady=(0, 5))
        return inner

    def _build_ui(self) -> None:
        # 頂部橫幅
        header = tk.Frame(self.root, bg="#128C7E", padx=16, pady=11)
        header.pack(fill="x")
        ttk.Label(header, text="WhatsApp 截圖高清防糊工具", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="截圖貼上自動／一鍵防糊放大，跨過 WhatsApp HD 門檻、保留文字銳利度",
            style="SubTitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        body = ttk.Frame(self.root, style="Bg.TFrame", padding=(12, 10, 12, 10))
        body.pack(fill="both", expand=True)

        # 分頁 Notebook
        self.notebook = ttk.Notebook(body)
        self.notebook.pack(fill="both", expand=True, pady=(0, 8))

        tab_main = ttk.Frame(self.notebook, style="Bg.TFrame", padding=(10, 10))
        tab_notes = ttk.Frame(self.notebook, style="Bg.TFrame", padding=(10, 10))
        self.notebook.add(tab_main, text="⚙ 設定與操作")
        self.notebook.add(tab_notes, text="📌 注意事項與高清技巧")

        self._build_main_tab(tab_main)
        self._build_notes_tab(tab_notes)

        # 底部共用收合列
        footer = ttk.Frame(body, style="Bg.TFrame")
        footer.pack(fill="x")
        ttk.Button(footer, text="縮小到右下角系統匣", style="Normal.TButton", command=self._on_close_to_tray).pack(
            side="left"
        )
        ttk.Button(footer, text="結束程式", style="Normal.TButton", command=self.quit_app).pack(side="right")

    def _build_main_tab(self, parent: ttk.Frame) -> None:
        # 顯眼置頂使用提示卡
        tip_banner = self._make_card(
            parent,
            "💡 局部截圖最佳做法（最清晰、最省事）",
            bg="#FFF7ED",
            border="#FDBA74",
            title_style="WarnSection.TLabel",
        )
        tk.Label(
            tip_banner,
            text=(
                "• 需要局部截圖時，請直接按 Windows 內建【Win + Shift + S】框選範圍，再進 WhatsApp 按 Ctrl + V 送出！\n"
                "• ⚠️ 請勿在 WhatsApp 貼圖預覽裡使用「內建裁切／畫筆／加字」，否則會重新壓縮變糊。"
            ),
            bg="#FFF7ED",
            fg="#7C2D12",
            font=("Microsoft JhengHei UI", 9),
            justify="left",
            anchor="w",
        ).pack(fill="x")

        # 1. 觸發方式卡片
        card_trigger = self._make_card(parent, "1. 觸發方式（兩種模式都支援手動快捷鍵）")
        self.var_trigger = tk.StringVar(value=self.cfg.trigger_mode)
        ttk.Radiobutton(
            card_trigger,
            text="全自動監聽剪貼簿（截圖後 0.2 秒自動強化，直接進 WhatsApp 按 Ctrl+V）",
            variable=self.var_trigger,
            value="auto",
            style="Card.TRadiobutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=1)
        ttk.Radiobutton(
            card_trigger,
            text="僅手動按快捷鍵（平常不干擾其他軟體，要貼 WhatsApp 前再按快捷鍵）",
            variable=self.var_trigger,
            value="hotkey",
            style="Card.TRadiobutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=1)

        # 2. 強化模式與細部選項卡片
        card_quality = self._make_card(parent, "2. 畫質強化設定")
        self.var_enhance = tk.StringVar(value=self.cfg.enhance_mode)
        ttk.Radiobutton(
            card_quality,
            text="文字／介面截圖模式（整數倍點對點無模糊放大，字體與表格最銳利，推薦）",
            variable=self.var_enhance,
            value="crisp",
            style="Card.TRadiobutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=1)
        ttk.Radiobutton(
            card_quality,
            text="照片／插畫混合模式（Lanczos 高清插值＋微銳化，適合含照片的截圖）",
            variable=self.var_enhance,
            value="smooth",
            style="Card.TRadiobutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=1)

        row_opt = tk.Frame(card_quality, bg="#FFFFFF")
        row_opt.pack(fill="x", pady=(5, 0))
        ttk.Label(row_opt, text="目標最大邊長上限：", style="Card.TLabel").pack(side="left")
        self.var_max_edge = tk.StringVar()
        self.edge_choices = {
            "3840 px（推薦，1080p 可整數 2× 防糊）": 3840,
            "3200 px（平衡畫質與檔案大小）": 3200,
            "2600 px（較小體積、傳送更快）": 2600,
        }
        combo_edge = ttk.Combobox(
            row_opt,
            textvariable=self.var_max_edge,
            values=list(self.edge_choices.keys()),
            state="readonly",
            width=32,
        )
        combo_edge.pack(side="left", padx=(6, 0))
        combo_edge.bind("<<ComboboxSelected>>", lambda _e: self._apply_settings_from_ui())

        self.var_pad = tk.BooleanVar(value=self.cfg.pad_extreme_aspect)
        ttk.Checkbutton(
            card_quality,
            text="細長截圖自動依背景色補邊（防止超長／單行截圖被 WhatsApp 壓爛）",
            variable=self.var_pad,
            style="Card.TCheckbutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=(5, 1))

        self.var_notify = tk.BooleanVar(value=self.cfg.show_notifications)
        ttk.Checkbutton(
            card_quality,
            text="強化完成時顯示右下角氣泡通知",
            variable=self.var_notify,
            style="Card.TCheckbutton",
            command=self._apply_settings_from_ui,
        ).pack(anchor="w", pady=1)

        self.var_autostart = tk.BooleanVar(value=is_autostart_enabled())
        ttk.Checkbutton(
            card_quality,
            text="Windows 開機時自動在系統匣靜音啟動",
            variable=self.var_autostart,
            style="Card.TCheckbutton",
            command=self._on_toggle_autostart,
        ).pack(anchor="w", pady=1)

        # 3. 全域快捷鍵設定卡片
        card_hk = self._make_card(parent, "3. 全域快捷鍵設定（格式如 Ctrl+Alt+H、Ctrl+Shift+Q、Alt+F9）")

        r1 = tk.Frame(card_hk, bg="#FFFFFF")
        r1.pack(fill="x", pady=1)
        ttk.Label(r1, text="強化剪貼簿截圖：", style="Card.TLabel", width=18).pack(side="left")
        self.var_hk_enhance = tk.StringVar(value=self.cfg.hotkey_enhance)
        ttk.Entry(r1, textvariable=self.var_hk_enhance, width=16).pack(side="left")
        self.lbl_hk_enhance_state = ttk.Label(r1, text="", style="Muted.TLabel")
        self.lbl_hk_enhance_state.pack(side="left", padx=(8, 0))

        r2 = tk.Frame(card_hk, bg="#FFFFFF")
        r2.pack(fill="x", pady=1)
        ttk.Label(r2, text="存無損 PNG 路徑：", style="Card.TLabel", width=18).pack(side="left")
        self.var_hk_doc = tk.StringVar(value=self.cfg.hotkey_document)
        ttk.Entry(r2, textvariable=self.var_hk_doc, width=16).pack(side="left")
        self.lbl_hk_doc_state = ttk.Label(r2, text="", style="Muted.TLabel")
        self.lbl_hk_doc_state.pack(side="left", padx=(8, 0))

        r3 = tk.Frame(card_hk, bg="#FFFFFF")
        r3.pack(fill="x", pady=(5, 0))
        ttk.Button(r3, text="套用快捷鍵", style="Normal.TButton", command=self._apply_hotkeys).pack(side="left")
        ttk.Label(
            r3,
            text="（無損 PNG 路徑：用於 WhatsApp『附加 → 文件』100% 零壓縮原圖傳送）",
            style="Muted.TLabel",
        ).pack(side="left", padx=(8, 0))

        # 4. 即時操作與狀態卡片
        card_act = self._make_card(parent, "4. 立即操作與最近處理狀態")
        btn_row = tk.Frame(card_act, bg="#FFFFFF")
        btn_row.pack(fill="x", pady=(0, 7))
        ttk.Button(
            btn_row,
            text="⚡ 立即強化剪貼簿截圖",
            style="Accent.TButton",
            command=lambda: self._trigger_enhance(manual=True),
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_row,
            text="📄 存無損 PNG 並複製路徑",
            style="Normal.TButton",
            command=self._trigger_export_document,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_row,
            text="📂 開啟原圖資料夾",
            style="Normal.TButton",
            command=self._open_exports_dir,
        ).pack(side="left")

        self.var_status = tk.StringVar(value="就緒：按 Win+Shift+S 截圖後會自動強化（或按快捷鍵觸發）。")
        status_box = tk.Label(
            card_act,
            textvariable=self.var_status,
            bg="#F0FDF4",
            fg="#14532D",
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            padx=10,
            pady=7,
            relief="solid",
            bd=1,
            highlightthickness=0,
        )
        status_box.pack(fill="x")

    def _build_notes_tab(self, parent: ttk.Frame) -> None:
        wrap = 540

        # 重點警告卡片：局部截圖與避免 WhatsApp 內建裁切
        c_warn = self._make_card(
            parent,
            "⚠️ 重要：局部截圖請用系統快捷鍵，勿用 WhatsApp 內建裁切",
            bg="#FFF7ED",
            border="#FDBA74",
            title_style="WarnSection.TLabel",
        )
        tk.Label(
            c_warn,
            text=(
                "只要在 WhatsApp 貼圖預覽裡動到「內建裁切／畫筆／加字」，即使開了本工具仍會變糊：\n"
                "  1. WhatsApp 編輯器會把圖片重新繪製並壓縮，打散原本銳利的點對點像素。\n"
                "  2. 裁切後解析度變小，容易掉出 HD 門檻，被迫降回低畫質標準壓縮。\n\n"
                "✅ 最省事又最高清的正確做法：\n"
                "  • Windows：直接按【Win + Shift + S】框選想要的局部範圍 → 進 WhatsApp 按 Ctrl + V 直接送出！\n"
                "  • （補充：若使用 Mac，局部截圖直接複製到剪貼簿的快捷鍵為【Command + Control + Shift + 4】）"
            ),
            bg="#FFF7ED",
            fg="#7C2D12",
            font=("Microsoft JhengHei UI", 9),
            justify="left",
            anchor="w",
            wraplength=wrap,
        ).pack(fill="x")

        # 卡片 2：WhatsApp HD 預設設定
        c_hd = self._make_card(parent, "💡 必開設定：將 WhatsApp 預設上傳畫質設為「HD 高畫質」")
        tk.Label(
            c_hd,
            text=(
                "本工具會把小截圖智慧放大並跨過 WhatsApp HD 門檻（2200～3840px），但仍需讓 WhatsApp 以 HD 傳送：\n"
                "  • 一次設定永逸：開啟 WhatsApp【設定 → 儲存空間與數據（或對話）→ 媒體上傳畫質 → HD 高畫質】。\n"
                "  • 或在每次 Ctrl+V 貼上後的預覽視窗中，確認點亮右上角的「HD」圖示再送出。"
            ),
            bg="#FFFFFF",
            fg="#1F2937",
            font=("Microsoft JhengHei UI", 9),
            justify="left",
            anchor="w",
            wraplength=wrap,
        ).pack(fill="x")

        # 卡片 3：各種情境怎麼選
        c_mode = self._make_card(parent, "🎯 不同圖片建議使用方式")
        tk.Label(
            c_mode,
            text=(
                "  • 文字、Excel 報表、程式碼、網頁介面截圖 → 選「文字／介面截圖模式」（預設，整數倍點對點最銳利）。\n"
                "  • 含照片、海報、漸層插畫的截圖 → 選「照片／插畫混合模式」（高清插值＋微銳化）。\n"
                "  • 需要 100% 完全零壓縮原圖 → 按【Ctrl + Alt + D】秒存無損 PNG 並複製路徑，\n"
                "    在 WhatsApp 點「附加 → 文件」後按 Ctrl+V → Enter 送出（無任何壓縮）。"
            ),
            bg="#FFFFFF",
            fg="#1F2937",
            font=("Microsoft JhengHei UI", 9),
            justify="left",
            anchor="w",
            wraplength=wrap,
        ).pack(fill="x")

        # 卡片 4：常駐與隱私說明
        c_priv = self._make_card(parent, "🔒 背景常駐、結束程式與隱私安全說明")
        tk.Label(
            c_priv,
            text=(
                "  • 縮小與結束差別：按右上角「×」會縮小至右下角系統匣背景待命（事件驅動、閒置幾乎 0% CPU）；\n"
                "    若按「結束程式」，已經傳出去的圖仍維持高清，但之後新截的圖就不會再自動強化。\n"
                "  • 100% 離線本機處理：所有影像強化皆在你的電腦本機完成，完全不連網、不上傳任何截圖。"
            ),
            bg="#FFFFFF",
            fg="#374151",
            font=("Microsoft JhengHei UI", 9),
            justify="left",
            anchor="w",
            wraplength=wrap,
        ).pack(fill="x")

    def _center_window(self) -> None:
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.root.geometry(f"+{x}+{y}")

    def _sync_ui_from_config(self) -> None:
        self.var_trigger.set(self.cfg.trigger_mode)
        self.var_enhance.set(self.cfg.enhance_mode)
        self.var_pad.set(self.cfg.pad_extreme_aspect)
        self.var_notify.set(self.cfg.show_notifications)
        self.var_hk_enhance.set(self.cfg.hotkey_enhance)
        self.var_hk_doc.set(self.cfg.hotkey_document)
        matched_label = next(
            (lbl for lbl, val in self.edge_choices.items() if val == self.cfg.max_edge),
            next(iter(self.edge_choices.keys())),
        )
        self.var_max_edge.set(matched_label)

    def _update_hotkey_badges(self) -> None:
        def _refresh() -> None:
            for hid, lbl in (
                (HOTKEY_ID_ENHANCE, self.lbl_hk_enhance_state),
                (HOTKEY_ID_DOCUMENT, self.lbl_hk_doc_state),
            ):
                ok = self.tray.hotkey_status.get(hid, False)
                lbl.config(
                    text="✓ 已啟用" if ok else "⚠ 註冊失敗（可能與其他程式衝突）",
                    foreground="#15803D" if ok else "#B91C1C",
                )

        self.root.after(150, _refresh)

    # ── 設定讀寫與套用 ──────────────────────────────────────────────────────────

    def _get_state_snapshot(self) -> dict:
        with self._lock:
            return asdict(self.cfg)

    def _apply_settings_from_ui(self) -> None:
        with self._lock:
            self.cfg.trigger_mode = self.var_trigger.get()
            self.cfg.enhance_mode = self.var_enhance.get()
            self.cfg.pad_extreme_aspect = bool(self.var_pad.get())
            self.cfg.show_notifications = bool(self.var_notify.get())
            self.cfg.max_edge = self.edge_choices.get(self.var_max_edge.get(), 3840)
            save_config(self.cfg)
        self.tray.refresh_tray()
        mode_str = "全自動監聽" if self.cfg.trigger_mode == "auto" else "僅手動快捷鍵"
        self._set_status(f"設定已儲存｜目前觸發方式：{mode_str}")

    def _apply_hotkeys(self) -> None:
        hk_e = self.var_hk_enhance.get().strip()
        hk_d = self.var_hk_doc.get().strip()

        for label, hk in (("強化剪貼簿截圖", hk_e), ("存無損 PNG 路徑", hk_d)):
            if not parse_hotkey(hk):
                messagebox.showwarning(
                    "快捷鍵格式無效",
                    f"「{label}」的快捷鍵「{hk}」格式不正確。\n請使用如 Ctrl+Alt+H、Alt+Shift+H 或 Ctrl+F9。",
                )
                return

        if hk_e.upper() == hk_d.upper():
            messagebox.showwarning("快捷鍵重複", "兩個功能不能使用完全相同的快捷鍵。")
            return

        with self._lock:
            self.cfg.hotkey_enhance = hk_e
            self.cfg.hotkey_document = hk_d
            save_config(self.cfg)

        self.tray.reload_hotkeys()
        self._update_hotkey_badges()
        self._set_status(f"已套用快捷鍵：強化({hk_e}) / 無損PNG({hk_d})")

    def _on_toggle_autostart(self) -> None:
        want = bool(self.var_autostart.get())
        ok = set_autostart(want)
        if not ok:
            self.var_autostart.set(is_autostart_enabled())
            messagebox.showerror("開機自動啟動設定失敗", "無法建立或移除 Windows 啟動資料夾捷徑。")
        else:
            self._set_status("已開啟 Windows 開機自動啟動。" if want else "已關閉開機自動啟動。")

    def _set_status(self, text: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.root.after(0, lambda: self.var_status.set(f"[{ts}] {text}"))

    def _notify(self, title: str, msg: str, warning: bool = False) -> None:
        with self._lock:
            allow = self.cfg.show_notifications
        if allow:
            self.tray.show_notification(title, msg, warning=warning)

    # ── 剪貼簿事件與核心執行流程 ─────────────────────────────────────────────────

    def _on_clipboard_update(self) -> None:
        with self._lock:
            if self.cfg.trigger_mode != "auto":
                return
            last_seq = self._last_written_seq

        cur_seq = get_clipboard_seq()
        if cur_seq == last_seq:
            return
        if is_already_processed():
            return
        if not has_raw_clipboard_image():
            return

        # 120ms 防抖：等待 Windows 截圖工具把所有剪貼簿格式寫入完畢
        with self._lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
            timer = threading.Timer(0.12, self._auto_process_worker)
            timer.daemon = True
            self._debounce_timer = timer
            timer.start()

    def _auto_process_worker(self) -> None:
        with self._lock:
            if self.cfg.trigger_mode != "auto":
                return
        if is_already_processed() or not has_raw_clipboard_image():
            return
        self._trigger_enhance(manual=False)

    def _trigger_enhance(self, manual: bool) -> None:
        threading.Thread(
            target=self._enhance_worker,
            args=(manual,),
            name="EnhanceWorker",
            daemon=True,
        ).start()

    def _enhance_worker(self, manual: bool) -> None:
        if not self._process_lock.acquire(blocking=False):
            return
        try:
            if is_already_processed():
                if manual:
                    msg = "這張截圖已經強化過囉，直接進 WhatsApp 按 Ctrl+V 即可！"
                    self._set_status(msg)
                    self._notify("已完成強化", msg)
                return

            img = read_clipboard_image(allow_file_drop=manual)
            if img is None:
                if manual:
                    msg = "剪貼簿裡目前沒有圖片，請先按 Win+Shift+S 截圖再試一次。"
                    self._set_status(msg)
                    self._notify("找不到剪貼簿圖片", msg, warning=True)
                return

            with self._lock:
                cfg_copy = AppConfig(**asdict(self.cfg))

            orig_backup = img.copy()

            t0 = time.perf_counter()
            result = enhance_screenshot(img, cfg_copy)
            ok, new_seq = write_clipboard_image(result.image, mark_processed=True)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            if not ok:
                err = "寫入剪貼簿失敗（可能暫時被其他程式鎖定），請再按一次快捷鍵。"
                self._set_status(err)
                self._notify("強化失敗", err, warning=True)
                return

            with self._lock:
                self._last_written_seq = new_seq
                self._last_orig_img = orig_backup
                self._last_orig_seq = new_seq

            ow, oh = result.orig_size
            nw, nh = result.new_size
            summary = f"已強化 {ow}×{oh} → {nw}×{nh}｜{result.note}（{elapsed_ms}ms）"
            self._set_status(summary + "，可直接到 WhatsApp 按 Ctrl+V")
            self._notify(
                "WhatsApp 截圖已高清強化",
                f"{ow}×{oh} → {nw}×{nh}（{result.note}）\n直接按 Ctrl+V 貼上（勿用 WhatsApp 內建裁切）！",
            )
        except Exception as exc:
            err = f"強化過程發生錯誤：{exc}"
            self._set_status(err)
            if manual:
                self._notify("強化失敗", err, warning=True)
        finally:
            self._process_lock.release()

    # ── 100% 無損 PNG 傳檔模式 ───────────────────────────────────────────────────

    def _trigger_export_document(self) -> None:
        threading.Thread(
            target=self._export_doc_worker,
            name="ExportDocWorker",
            daemon=True,
        ).start()

    def _export_doc_worker(self) -> None:
        if not self._process_lock.acquire(blocking=False):
            return
        try:
            cur_seq = get_clipboard_seq()
            img = None
            with self._lock:
                max_files = self.cfg.max_export_files
                if is_already_processed() and cur_seq == self._last_orig_seq and self._last_orig_img is not None:
                    img = self._last_orig_img.copy()

            if img is None:
                img = read_clipboard_image(allow_file_drop=True)

            if img is None:
                msg = "剪貼簿裡目前沒有圖片，請先截圖後再使用無損原圖模式。"
                self._set_status(msg)
                self._notify("找不到剪貼簿圖片", msg, warning=True)
                return

            out_path, copied = save_lossless_png_and_copy_path(img, max_files=max_files)
            w, h = img.size
            if copied:
                msg = f"已存無損 PNG（{w}×{h}）並複製檔案路徑：{out_path.name}"
                self._set_status(msg)
                self._notify(
                    "已備妥 100% 無損原圖路徑",
                    f"檔案：{out_path.name}（{w}×{h}）\n在 WhatsApp 點「附加 → 文件」後按 Ctrl+V → Enter 送出！",
                )
            else:
                msg = f"已存檔至 {out_path.name}，但複製路徑失敗。"
                self._set_status(msg)
                self._notify("已存檔", msg, warning=True)
        except Exception as exc:
            err = f"儲存無損 PNG 失敗：{exc}"
            self._set_status(err)
            self._notify("儲存失敗", err, warning=True)
        finally:
            self._process_lock.release()

    # ── 系統匣指令與視窗生命週期 ─────────────────────────────────────────────────

    def _on_hotkey(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_ID_ENHANCE:
            self._trigger_enhance(manual=True)
        elif hotkey_id == HOTKEY_ID_DOCUMENT:
            self._trigger_export_document()

    def _on_tray_command(self, cmd_id: int) -> None:
        if cmd_id == CMD_ENHANCE_NOW:
            self._trigger_enhance(manual=True)
        elif cmd_id == CMD_EXPORT_DOC:
            self._trigger_export_document()
        elif cmd_id == CMD_MODE_AUTO:
            self._set_trigger_mode("auto")
        elif cmd_id == CMD_MODE_HOTKEY:
            self._set_trigger_mode("hotkey")
        elif cmd_id == CMD_ENHANCE_CRISP:
            self._set_enhance_mode("crisp")
        elif cmd_id == CMD_ENHANCE_SMOOTH:
            self._set_enhance_mode("smooth")
        elif cmd_id == CMD_TOGGLE_PAD:
            self._toggle_padding()
        elif cmd_id == CMD_OPEN_SETTINGS:
            self.root.after(0, self._show_settings_window)
        elif cmd_id == CMD_OPEN_EXPORTS:
            self.root.after(0, self._open_exports_dir)
        elif cmd_id == CMD_EXIT:
            self.root.after(0, self.quit_app)

    def _set_trigger_mode(self, mode: str) -> None:
        with self._lock:
            self.cfg.trigger_mode = mode
            save_config(self.cfg)
        self.tray.refresh_tray()
        self.root.after(0, self._sync_ui_from_config)
        label = "全自動監聽剪貼簿" if mode == "auto" else "僅手動按快捷鍵"
        self._set_status(f"已切換觸發方式：{label}")
        self._notify("已切換觸發方式", f"目前模式：{label}")

    def _set_enhance_mode(self, mode: str) -> None:
        with self._lock:
            self.cfg.enhance_mode = mode
            save_config(self.cfg)
        self.tray.refresh_tray()
        self.root.after(0, self._sync_ui_from_config)
        label = "文字／介面（整數倍無模糊）" if mode == "crisp" else "照片／混合（高清插值＋銳化）"
        self._set_status(f"已切換畫質模式：{label}")

    def _toggle_padding(self) -> None:
        with self._lock:
            self.cfg.pad_extreme_aspect = not self.cfg.pad_extreme_aspect
            enabled = self.cfg.pad_extreme_aspect
            save_config(self.cfg)
        self.root.after(0, self._sync_ui_from_config)
        self._set_status(f"細長截圖自動補邊：{'開啟' if enabled else '關閉'}")

    def _show_settings_window(self) -> None:
        self._sync_ui_from_config()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _open_exports_dir(self) -> None:
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(EXPORTS_DIR))
        except Exception:
            pass

    def _on_close_to_tray(self) -> None:
        self.root.withdraw()
        if not self._first_hide_notified:
            self._first_hide_notified = True
            self.tray.show_notification(
                "WhatsApp 截圖高清工具已在背景執行",
                "點擊右下角綠色「HD」圖示可重新開啟設定，右鍵可快速切換模式或結束程式。",
            )

    def quit_app(self) -> None:
        if self._exiting:
            return
        self._exiting = True
        with self._lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
        self.tray.stop()
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()


def main() -> int:
    _enable_dpi_awareness()
    if "--self-test" in sys.argv:
        # 供打包後快速驗證所有內嵌模組（Tkinter / Pillow / Win32 Tray）可正常載入與啟動
        ensure_icons()
        root = tk.Tk()
        root.withdraw()
        root.update_idletasks()
        root.destroy()
        return 0
    mutex = acquire_single_instance()
    if not mutex:
        return 0
    try:
        start_hidden = "--tray" in sys.argv or "--minimized" in sys.argv
        app = WhatsAppHDApp(start_hidden=start_hidden)
        app.run()
        return 0
    finally:
        try:
            ctypes.windll.kernel32.CloseHandle(mutex)
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
