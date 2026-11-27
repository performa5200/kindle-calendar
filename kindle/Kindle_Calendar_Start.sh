#!/bin/sh
# 啟動桃園市電子日曆（每 15 分鐘自動更新＋深度休眠；長按電源鍵重開機即可退出）
nohup /bin/sh /mnt/us/calendar/calendar.sh >/dev/null 2>&1 &
