# Kindle Paperwhite 3 橫式電子日曆（桃園市）

專為 **Kindle Paperwhite 3（第 7 代，`DP75SDI`，`1448 × 1072`，韌體 `5.16.2.1.1`）** 設計的報刊風橫式電子日曆：

- **純雲端免費生成**：GitHub Actions 每 15 分鐘抓取桃園市桃園區即時天氣、24 小時預報、空氣品質，計算農曆、節氣、擬真灰階月相與節日倒數，輸出 16 階灰階 PNG 並發佈至 GitHub Pages。
- **Kindle 超省電顯示**：越獄後透過 `calendar.sh` 定時喚醒抓圖並全螢幕顯示，其餘時間深度休眠（充一次電可撐數週）。

---

## 第一步：把專案放到 GitHub 並開啟自動更新

1. 在 GitHub 建立一個新的 **Public** repository（例如命名為 `kindle-calendar`）。
2. 把這個資料夾的所有檔案推送上去：
   ```bash
   git init
   git add .
   git commit -m "init kindle calendar"
   git branch -M main
   git remote add origin https://github.com/你的帳號/kindle-calendar.git
   git push -u origin main
   ```
3. 進入 GitHub repo 的 **Settings → Pages**：
   - **Source** 選擇 **GitHub Actions**。
4. 進入 **Actions** 分頁 → 點 **Render Kindle Calendar** → 按 **Run workflow** 手動跑第一次。
5. 等約 1～2 分鐘跑完後，打開 `https://你的帳號.github.io/kindle-calendar/` 就能看到即時渲染好的 `1448×1072` 桃園市電子日曆！

---

## 第二步：Kindle PW3（5.16.2.1.1）越獄與安裝

1. **越獄（WinterBreak）**：
   - 前往 [Kindle Modding Wiki — WinterBreak](https://kindlemodding.org/jailbreaking/WinterBreak/) 照步驟完成越獄（PW3 `5.16.2.1.1` 完整支援，約 10～15 分鐘）。
2. **安裝 KUAL 與 FBInk**：
   - 依同網站步驟裝好 **Hotfix → MRPI → KUAL**，並安裝 **FBInk**（或 Python/ScreenSavers 內附的 `fbink`）。
3. **放入日曆腳本**：
   - 編輯 [kindle/calendar.sh](kindle/calendar.sh) 第 7 行，把 `BASE_URL` 改成你的 GitHub Pages 網址。
   - 用 USB 接上電腦，在 Kindle 根目錄建立 `calendar` 資料夾，把 `calendar.sh` 放進去（路徑為 `/mnt/us/calendar/calendar.sh`）。
   - 透過 KUAL 或 SSH 執行 `sh /mnt/us/calendar/calendar.sh &` 即可啟動全螢幕電子日曆。
4. **如果橫放方向上下顛倒**：
   - 打開 `src/render.py` 第 70 行，把 `img.rotate(-90, expand=True)` 改成 `img.rotate(90, expand=True)` 並推上 GitHub 即可。
5. **退出日曆模式**：
   - 長按電源鍵重開機，或在 `/mnt/us/calendar/` 建一個空檔案 `STOP`。

---

## 本地測試指令

```bash
python src/render.py --demo   # 離線示意模式
python src/render.py          # 抓取桃園市即時天氣並產圖至 dist/
```
