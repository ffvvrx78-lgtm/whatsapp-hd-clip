# WhatsApp 截圖高清防糊工具（Windows PC 版）

專門解決在 Windows 電腦上「截圖 → 複製 → 直接貼到 WhatsApp (`Ctrl+V`)」時畫面模糊、細字起毛邊的問題。

- **100% 本機離線處理**：不連網、不上傳任何截圖，純 Win32 原生系統匣與事件驅動監聽（閒置幾乎 0% CPU）。
- **兩種觸發方式自由切換**：支援「全自動監聽剪貼簿」與「僅手動按快捷鍵」。
- **零第三方系統套件依賴**：僅需 Python 3 + Pillow，原生呼叫 Windows API（PNG + CF_DIB 雙格式剪貼簿）。

---

## 為什麼 WhatsApp 貼截圖會變模糊？
1. **小截圖觸發不了 HD**：局部截圖（寬度低於約 1600px）貼進 WhatsApp 時不會出現 **HD** 按鈕，直接被強制標準壓縮。
2. **JPEG 4:2:0 壓縮摧毀 1px 細字**：螢幕截圖的 1px 文字與表格線一經轉檔立刻起毛邊。
3. **細長截圖被硬砍**：長條／單行截圖比例過扁時，短邊文字會被壓爛。

## 核心功能
- **文字／介面截圖模式（預設）**：整數倍點對點無模糊放大（2×～6×，如 `800×450 → 2400×1350`、`1920×1080 → 3840×2160`），讓 1px 文字變粗抗壓縮並穩定跨過 WhatsApp HD 門檻。
- **照片／插畫混合模式**：Lanczos 高清插值＋微銳化。
- **細長截圖自動補邊**：自動取樣邊緣中位色（深色／淺色模式自動適配）補齊長條圖。
- **100% 零壓縮原圖模式（`Ctrl + Alt + D`）**：秒存原始截圖為無損 PNG 並複製路徑，在 WhatsApp 點「附加 → 文件」按 `Ctrl+V` → `Enter` 完全零壓縮送出。
- **支援開機自動靜音啟動**與自訂全域快捷鍵。

---

## 快速下載與開始

### 方式一：免安裝單檔 `.exe`（推薦一般 Windows 用戶，免裝 Python）
1. 前往 **[Releases 最新版本下載頁](https://github.com/ffvvrx78-lgtm/whatsapp-hd-clip/releases/latest)**，下載 **`WhatsApp-HD-Clip-Windows.exe`**。
2. 直接雙擊執行即可（設定檔會自動存在本機 `%LOCALAPPDATA%\WhatsAppHDClip`，不會弄亂桌面）。
   - *首次開啟若出現 Windows 藍色 SmartScreen 提示「已保護您的電腦」，因本工具為免費個人開源軟體未購買商業簽章，點「**其他資訊 → 仍要執行**」即可。*

> 📱 **手機／Mac 免安裝網頁版**：https://ffvvrx78-lgtm.github.io/whatsapp-hd-web/

### 方式二：從原始碼執行（開發者）
- Windows 10 / 11 + Python 3.10+ 與 `Pillow`

```powershell
pip install -r requirements.txt
```

- 雙擊 **`啟動_WhatsApp截圖高清工具.vbs`**（免黑窗啟動，關閉視窗自動縮小到右下角系統匣）。
- 或以命令列執行：`python app.py`（加 `--tray` 可啟動時直接隱藏至系統匣）。

### 預設全域快捷鍵（皆可在視窗內自訂）

| 快捷鍵 | 功能 |
| --- | --- |
| `Ctrl + Alt + H` | 立即將剪貼簿截圖高清防糊強化，完成後直接到 WhatsApp `Ctrl+V` 貼上 |
| `Ctrl + Alt + D` | 秒存 100% 無損 PNG 並複製路徑，於 WhatsApp「附加 → 文件」`Ctrl+V` → `Enter` 零壓縮送出 |

---

## ⚠️ 最佳高清效果注意事項
1. **局部截圖請直接用 Windows 內建 `Win + Shift + S` 框選範圍**，進 WhatsApp 直接 `Ctrl + V` 送出。
2. **請勿使用 WhatsApp 內建的「裁切／畫筆／加字」功能**，否則 WhatsApp 編輯器會重繪圖片並降低畫質。
3. 建議開啟 WhatsApp **【設定 → 儲存空間與數據 → 媒體上傳畫質 → HD 高畫質】**（或貼上預覽時點亮右上角 **HD**）。

---

## 授權
[MIT License](LICENSE)
