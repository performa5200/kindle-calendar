#!/bin/sh
# Kindle Paperwhite 3 橫式電子日曆主腳本（每 2 小時自動更新＋深度休眠）
# 退出方式：連按 3 下電源鍵（6 秒內）即可回到 Kindle 圖書館；或長按電源鍵強制重開機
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

# 偵測電源鍵對應的 Linux input 裝置（供「連按 3 下電源鍵退出」使用）
find_power_dev() {
  DEV=$(awk '
    /^N: Name=/ { match_pwr = (tolower($0) ~ /pwr|power|button|keypad|mxckpd|bd7181/) }
    /^H: Handlers=/ && match_pwr {
      for (i=1; i<=NF; i++) if ($i ~ /^event[0-9]+$/) { print "/dev/input/" $i; exit }
    }
  ' /proc/bus/input/devices 2>/dev/null)
  [ -c "$DEV" ] && echo "$DEV" || echo "/dev/input/event0"
}
PWR_DEV=$(find_power_dev)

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
  log "退出電子日曆模式，返回圖書館"
  rm -f "$PID_FILE"
  [ -x "$FBINK" ] && "$FBINK" -y 2 -m "Returning to Kindle Library..."
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  if [ "$UI_STOPPED" -eq 1 ]; then
    start lab126_gui 2>/dev/null || initctl start lab126_gui 2>/dev/null
    start framework 2>/dev/null || initctl start framework 2>/dev/null || /etc/init.d/framework start 2>/dev/null
  fi
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  exit 0
}
trap restore_ui INT TERM

# 第 1 下電源鍵喚醒後，6 秒內若再按 2 下電源鍵（共 3 下）即回傳 0 並退出
wait_two_more_presses() {
  [ -c "$PWR_DEV" ] || return 1
  # 32-bit ARM input_event 為 16 bytes；每次按下+放開約 64 bytes，2 次 = 128 bytes
  dd if="$PWR_DEV" of=/dev/null bs=64 count=2 2>/dev/null &
  DD_PID=$!
  ( sleep 6; kill "$DD_PID" 2>/dev/null ) &
  TIMER_PID=$!
  wait "$DD_PID"
  RC=$?
  kill "$TIMER_PID" 2>/dev/null
  return "$RC"
}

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

log "啟動電子日曆模式 (PID=$$, PWR=$PWR_DEV)"

if ! fetch_and_draw; then
  [ -x "$FBINK" ] && "$FBINK" -y 2 -m "Calendar download failed. Check Wi-Fi."
  restore_ui
fi

REM=$INTERVAL
while true; do
  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  if command -v rtcwake >/dev/null 2>&1; then
    BEFORE=$(date +%s)
    sleep 1
    rtcwake -m mem -s "$REM"
    AFTER=$(date +%s)
    ELAPSED=$((AFTER - BEFORE))

    # 若提前被喚醒（未滿休眠時間），代表按了第 1 下電源鍵
    if [ "$ELAPSED" -lt $((REM - 30)) ]; then
      if wait_two_more_presses; then
        log "偵測到連按 3 下電源鍵"
        restore_ui
      fi
      # 若只是誤觸 1 下，繼續睡完剩下時間（不浪費電開 Wi-Fi）
      REM=$((REM - ELAPSED))
      [ "$REM" -lt 30 ] && REM=30
      continue
    fi
    sleep 2
  else
    sleep "$INTERVAL"
  fi

  if [ -f "$STOP_FILE" ]; then
    rm -f "$STOP_FILE"
    restore_ui
  fi

  fetch_and_draw
  REM=$INTERVAL
done
