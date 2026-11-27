#!/bin/sh
# Kindle Paperwhite 3 橫式電子日曆主腳本（每 2 小時自動更新＋深度休眠）
BASE_URL="https://performa5200.github.io/kindle-calendar"
IMG_URL="${BASE_URL}/kindle_full.png"
INTERVAL=7200

WORK_DIR="/mnt/us/calendar"
IMG_FILE="${WORK_DIR}/current.png"
STOP_FILE="${WORK_DIR}/STOP"
LOG_FILE="${WORK_DIR}/calendar.log"

FBINK="/var/local/kmc/bin/fbink"
[ -x "$FBINK" ] || FBINK="/mnt/us/libkh/bin/fbink"
[ -x "$FBINK" ] || FBINK="$(which fbink 2>/dev/null)"

mkdir -p "$WORK_DIR"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "$LOG_FILE"; }

stop_ui() {
  log "啟動電子日曆模式"
  lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
  /etc/init.d/framework stop 2>/dev/null
  /etc/init.d/powerd stop 2>/dev/null
}

restore_ui() {
  log "退出電子日曆模式"
  /etc/init.d/powerd start 2>/dev/null
  /etc/init.d/framework start 2>/dev/null
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  exit 0
}
trap restore_ui INT TERM

wait_wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  i=0
  while [ $i -lt 25 ]; do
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
    log "Wi-Fi 連線逾時"
    return 1
  fi

  TS=$(date +%s)
  if curl -kfsSL --connect-timeout 15 --max-time 30 "${IMG_URL}?t=${TS}" -o "${IMG_FILE}.tmp"; then
    mv "${IMG_FILE}.tmp" "$IMG_FILE"
    if [ -x "$FBINK" ]; then
      "$FBINK" -c -f -g "file=${IMG_FILE}"
    else
      eips -c
      eips -f -g "$IMG_FILE"
    fi
    log "已刷新畫面"
  else
    log "下載圖片失敗"
  fi

  disable_wifi
}

stop_ui

while true; do
  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  fetch_and_draw

  if command -v rtcwake >/dev/null 2>&1; then
    rtcwake -m mem -s "$INTERVAL"
    sleep 2
  else
    sleep "$INTERVAL"
  fi
done
