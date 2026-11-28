#!/bin/sh
# 單次測試：下載桃園市電子日曆並全螢幕顯示（不關觸控介面，按螢幕或電源鍵即可回主畫面）
IMG_URL="https://performa5200.github.io/kindle-calendar/kindle_full.png?t=$(date +%s)"
WORK_DIR="/mnt/us/calendar"
TMP="${WORK_DIR}/test.png"
PID_FILE="/tmp/kindle_calendar.pid"
mkdir -p "$WORK_DIR"

# 若背景已有長駐日曆在跑，先結束避免互搶 Wi-Fi
if [ -f "$PID_FILE" ]; then
  kill "$(cat "$PID_FILE" 2>/dev/null)" 2>/dev/null
  rm -f "$PID_FILE"
fi

FBINK="/var/local/kmc/bin/fbink"
[ -x "$FBINK" ] || FBINK="/mnt/us/libkh/bin/fbink"
[ -x "$FBINK" ] || FBINK="$(which fbink 2>/dev/null)"

[ -x "$FBINK" ] && "$FBINK" -y 2 -m "Downloading Taoyuan Calendar..."

lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
i=0
while [ $i -lt 25 ]; do
  state=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
  [ "$state" = "CONNECTED" ] && break
  sleep 1
  i=$((i + 1))
done

sleep 1
if curl -kfsSL --connect-timeout 15 --max-time 30 "$IMG_URL" -o "$TMP"; then
  # 等書庫點擊動畫結束再繪圖，避免卡片蓋住畫面
  sleep 2
  if [ -x "$FBINK" ]; then
    "$FBINK" -c -f -g "file=${TMP}"
  else
    eips -c
    eips -f -g "$TMP"
  fi
else
  [ -x "$FBINK" ] && "$FBINK" -y 4 -m "Download failed! Check Wi-Fi."
fi
