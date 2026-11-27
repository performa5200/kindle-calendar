#!/bin/sh
# Kindle Paperwhite 3 (5.16.2.1.1) 橫式電子日曆主腳本
# 需求：已越獄（WinterBreak）並安裝 KUAL + FBInk
# 放置位置：/mnt/us/calendar/calendar.sh

# === 請修改成你的 GitHub Pages 網址 ===
BASE_URL="https://你的GitHub帳號.github.io/kindle-calendar"
IMG_URL="${BASE_URL}/kindle_full.png"

# 更新間隔（秒）：預設 900 秒 = 15 分鐘
INTERVAL=900

WORK_DIR="/mnt/us/calendar"
IMG_FILE="${WORK_DIR}/current.png"
STOP_FILE="${WORK_DIR}/STOP"
LOG_FILE="${WORK_DIR}/calendar.log"

FBINK="/mnt/us/linkss/bin/fbink"
[ -x "$FBINK" ] || FBINK="$(which fbink 2>/dev/null)"
[ -x "$FBINK" ] || FBINK="/mnt/us/extensions/MRInstaller/bin/PW2/fbink"

mkdir -p "$WORK_DIR"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG_FILE"; }

# 停用 Kindle 原生介面與自動鎖屏（避免休眠時跳出鎖屏廣告/待機圖）
stop_ui() {
  log "啟動電子日曆模式"
  lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
  /etc/init.d/framework stop 2>/dev/null
  /etc/init.d/powerd stop 2>/dev/null
}

# 退出時恢復 Kindle 原生介面
restore_ui() {
  log "退出電子日曆模式，恢復 Kindle UI"
  /etc/init.d/powerd start 2>/dev/null
  /etc/init.d/framework start 2>/dev/null
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  exit 0
}
trap restore_ui INT TERM

wait_wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  i=0
  while [ $i -lt 20 ]; do
    state=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
    [ "$state" = "CONNECTED" ] && return 0
    sleep 1
    i=$((i + 1))
  done
  return 1
}

disable_wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
}

fetch_and_draw() {
  if ! wait_wifi; then
    log "Wi-Fi 連線逾時，略過本次更新"
    return 1
  fi

  # 加上時間戳避免快取
  TS=$(date +%s)
  if curl -fsSL --connect-timeout 15 --max-time 30 "${IMG_URL}?t=${TS}" -o "${IMG_FILE}.tmp"; then
    mv "${IMG_FILE}.tmp" "$IMG_FILE"
    if [ -x "$FBINK" ]; then
      # -c 清屏、-f 全刷去殘影、-g 繪製圖片
      "$FBINK" -c -f -g "file=${IMG_FILE}"
      # 在右下角疊印真實電量（可選）
      BAT=$(gasgauge-info -s 2>/dev/null | tr -d '%')
      if [ -n "$BAT" ]; then
        log "已刷新畫面（電量 ${BAT}%）"
      fi
    else
      # 備援：系統內建 eips
      eips -c
      eips -f -g "$IMG_FILE"
      log "已用 eips 刷新畫面"
    fi
  else
    log "下載圖片失敗"
  fi

  disable_wifi
}

stop_ui

while true; do
  # 若在根目錄建立 /mnt/us/calendar/STOP 檔案則安全退出
  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  fetch_and_draw

  # 使用 rtcwake 進入深度休眠，極致省電
  if command -v rtcwake >/dev/null 2>&1; then
    rtcwake -m mem -s "$INTERVAL"
    sleep 2
  else
    sleep "$INTERVAL"
  fi
done
