#!/bin/sh
# Kindle Paperwhite 3 橫式電子日曆主腳本（每 2 小時自動更新＋深度休眠）
BASE_URL="https://performa5200.github.io/kindle-calendar"
IMG_URL="${BASE_URL}/kindle_full.png"
INTERVAL=7200

WORK_DIR="/mnt/us/calendar"
IMG_FILE="${WORK_DIR}/current.png"
STOP_FILE="${WORK_DIR}/STOP"
LOG_FILE="${WORK_DIR}/calendar.log"
PID_FILE="/tmp/kindle_calendar.pid"

FBINK="/var/local/kmc/bin/fbink"
[ -x "$FBINK" ] || FBINK="/mnt/us/libkh/bin/fbink"
[ -x "$FBINK" ] || FBINK="$(which fbink 2>/dev/null)"

mkdir -p "$WORK_DIR"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG_FILE"; }

# 單一實例保護：若有舊的日曆行程在跑，先結束它，避免互搶 Wi-Fi
if [ -f "$PID_FILE" ]; then
  OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
  if [ -n "$OLD_PID" ] && [ "$OLD_PID" != "$$" ]; then
    kill "$OLD_PID" 2>/dev/null
    sleep 1
  fi
fi
echo "$$" > "$PID_FILE"

UI_STOPPED=0

stop_ui() {
  if [ "$UI_STOPPED" -eq 0 ]; then
    lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
    # 同時停掉 framework 與 lab126_gui（頂部狀態列/飛航圖示由它繪製）
    stop framework 2>/dev/null || initctl stop framework 2>/dev/null || /etc/init.d/framework stop 2>/dev/null
    stop lab126_gui 2>/dev/null || initctl stop lab126_gui 2>/dev/null
    sleep 3
    UI_STOPPED=1
  fi
}

restore_ui() {
  log "退出電子日曆模式"
  rm -f "$PID_FILE"
  if [ "$UI_STOPPED" -eq 1 ]; then
    start lab126_gui 2>/dev/null || initctl start lab126_gui 2>/dev/null
    start framework 2>/dev/null || initctl start framework 2>/dev/null || /etc/init.d/framework start 2>/dev/null
  fi
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  exit 0
}
trap restore_ui INT TERM

wait_wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
  i=0
  while [ $i -lt 35 ]; do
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

draw_img() {
  if [ -x "$FBINK" ]; then
    "$FBINK" -c -f -g "file=${IMG_FILE}"
  else
    eips -c
    eips -f -g "$IMG_FILE"
  fi
}

fetch_and_draw() {
  if ! wait_wifi; then
    log "Wi-Fi 連線逾時"
    return 1
  fi

  # 連上 Wi-Fi 後等 2 秒讓 DNS 穩定
  sleep 2
  TS=$(date +%s)
  if curl -kfsSL --connect-timeout 15 --max-time 30 "${IMG_URL}?t=${TS}" -o "${IMG_FILE}.tmp"; then
    mv "${IMG_FILE}.tmp" "$IMG_FILE"
    # 先關 Wi-Fi 再停 UI 並最後才繪圖，避免關閉 Wi-Fi 時狀態列把飛航小飛機畫在「2」上
    disable_wifi
    sleep 1
    stop_ui
    draw_img
    log "已刷新畫面"
    return 0
  else
    rm -f "${IMG_FILE}.tmp"
    log "下載圖片失敗"
    disable_wifi
    return 1
  fi
}

log "啟動電子日曆模式 (PID=$$)"

# 第一次先抓圖成功才關閉觸控介面，避免一開始就卡住
if ! fetch_and_draw; then
  [ -x "$FBINK" ] && "$FBINK" -y 2 -m "Calendar download failed. Check Wi-Fi."
  restore_ui
fi

while true; do
  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  if command -v rtcwake >/dev/null 2>&1; then
    sleep 2
    rtcwake -m mem -s "$INTERVAL"
    sleep 3
  else
    sleep "$INTERVAL"
  fi

  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  fetch_and_draw
done
