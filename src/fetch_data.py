#!/usr/bin/env python3
"""抓取桃園市桃園區即時天氣、24小時預報、空品，並計算農曆、節氣、月相與倒數。"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

try:
    import requests
except ImportError:
    requests = None

try:
    from lunar_python import Lunar, Solar
except ImportError:
    Lunar = Solar = None

try:
    import ephem
except ImportError:
    ephem = None

TZ_TAIPEI = timezone(timedelta(hours=8))

# 桃園市桃園區座標，畫面顯示名稱為「桃園市」
LAT = 24.9936
LON = 121.3010
CITY_DISPLAY = "桃園市"

WEEKDAYS_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
WEEKDAYS_SHORT = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]
MONTHS_ZH = ["", "一月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "十一月", "十二月"]

# 簡體轉繁體（lunar-python 內建部分簡體字）
S2T = str.maketrans({
    "腊": "臘", "闰": "閏", "惊": "驚", "蛰": "蟄", "谷": "穀",
    "满": "滿", "种": "種", "处": "處", "节": "節", "气": "氣",
})


def to_trad(s: str) -> str:
    return s.translate(S2T)


def wmo_to_info(code: int) -> tuple[str, str]:
    """回傳 (繁體天氣描述, 圖示鍵名)。"""
    if code == 0:
        return "晴", "sun"
    if code in (1, 2):
        return "多雲", "pcloud"
    if code == 3:
        return "陰", "cloud"
    if code in (45, 48):
        return "霧", "fog"
    if code in (51, 53, 55, 56, 57):
        return "毛毛雨", "rain"
    if code in (61, 66, 80):
        return "小雨", "rain"
    if code in (63, 81):
        return "中雨", "rain"
    if code in (65, 67, 82):
        return "大雨", "rain"
    if code in (95, 96, 99):
        return "雷雨", "storm"
    return "多雲", "pcloud"


def wind_dir_zh(deg: float) -> str:
    dirs = ["北", "東北", "東", "東南", "南", "西南", "西", "西北"]
    return dirs[int((deg + 22.5) // 45) % 8]


def kmh_to_beaufort(kmh: float) -> int:
    # 蒲福風級門檻 (km/h)
    limits = [1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118]
    for i, lim in enumerate(limits):
        if kmh < lim:
            return i
    return 12


def aqi_label(aqi: int | None) -> str:
    if aqi is None:
        return "—"
    if aqi <= 50:
        return "良好"
    if aqi <= 100:
        return "普通"
    if aqi <= 150:
        return "敏感"
    if aqi <= 200:
        return "不良"
    return "危害"


def calc_lunar_and_countdowns(now: datetime) -> dict:
    """計算農曆、干支年、節氣、以及各節日倒數。"""
    year_end = datetime(now.year, 12, 31, tzinfo=TZ_TAIPEI).date()
    next_new_year = datetime(now.year + 1, 1, 1, tzinfo=TZ_TAIPEI).date()
    today = now.date()
    days_left_year = (year_end - today).days
    days_to_yuandan = (next_new_year - today).days

    if Solar is not None and Lunar is not None:
        solar = Solar.fromYmd(today.year, today.month, today.day)
        lunar = solar.getLunar()
        lunar_month = to_trad(lunar.getMonthInChinese()) + "月"
        lunar_day = to_trad(lunar.getDayInChinese())
        ganzhi_year = to_trad(lunar.getYearInGanZhi()) + "年"

        prev_jq = lunar.getPrevJieQi(True)
        next_jq = lunar.getNextJieQi(False)
        curr_term = to_trad(prev_jq.getName()) if prev_jq else ""
        next_term_name = to_trad(next_jq.getName()) if next_jq else ""
        if next_jq:
            ns = next_jq.getSolar()
            next_term_date = datetime(ns.getYear(), ns.getMonth(), ns.getDay(), tzinfo=TZ_TAIPEI).date()
            days_to_next_term = (next_term_date - today).days
        else:
            days_to_next_term = 0

        # 下一個農曆春節（正月初一）
        cny_lunar_year = lunar.getYear() if (lunar.getMonth() == 1 and lunar.getDay() == 1) else lunar.getYear() + 1
        cny_solar = Lunar.fromYmd(cny_lunar_year, 1, 1).getSolar()
        cny_date = datetime(cny_solar.getYear(), cny_solar.getMonth(), cny_solar.getDay(), tzinfo=TZ_TAIPEI).date()
        days_to_cny = (cny_date - today).days

        return {
            "lunar_text": f"{lunar_month}{lunar_day}",
            "lunar_sub": f"{ganzhi_year} · {curr_term}" if curr_term else ganzhi_year,
            "next_term_name": next_term_name,
            "days_to_next_term": days_to_next_term,
            "days_to_yuandan": days_to_yuandan,
            "days_left_year": days_left_year,
            "days_to_cny": days_to_cny,
        }

    # 本地無安裝 lunar_python 時的簡易備援
    return {
        "lunar_text": "十月十九",
        "lunar_sub": "丙午年 · 小雪",
        "next_term_name": "大雪",
        "days_to_next_term": 10,
        "days_to_yuandan": days_to_yuandan,
        "days_left_year": days_left_year,
        "days_to_cny": 71,
    }


def calc_moon(now: datetime) -> dict:
    """計算月相亮度、盈虧、中文名稱、距滿月天數與月出時間。"""
    if ephem is not None:
        obs = ephem.Observer()
        obs.lat = str(LAT)
        obs.lon = str(LON)
        obs.date = now.astimezone(timezone.utc)

        moon = ephem.Moon(obs)
        illum = max(0.0, min(1.0, moon.phase / 100.0))

        # 判斷盈虧：比較 6 小時後亮度
        obs_later = ephem.Observer()
        obs_later.lat = str(LAT)
        obs_later.lon = str(LON)
        obs_later.date = (now + timedelta(hours=6)).astimezone(timezone.utc)
        waxing = ephem.Moon(obs_later).phase >= moon.phase

        # 計算距最近一次滿月的天數（以月齡判斷）
        prev_full = ephem.previous_full_moon(obs.date).datetime().replace(tzinfo=timezone.utc)
        next_full = ephem.next_full_moon(obs.date).datetime().replace(tzinfo=timezone.utc)
        now_utc = now.astimezone(timezone.utc)
        since_full = round((now_utc - prev_full).total_seconds() / 86400)
        until_full = round((next_full - now_utc).total_seconds() / 86400)

        if since_full == 0 or until_full == 0:
            full_note = "今日滿月"
        elif not waxing:
            full_note = f"滿月後第 {max(1, since_full)} 天"
        else:
            full_note = f"距滿月還有 {max(1, until_full)} 天"

        # 今日月出時間
        start_of_day_utc = datetime(now.year, now.month, now.day, 0, 0, tzinfo=TZ_TAIPEI).astimezone(timezone.utc)
        obs_day = ephem.Observer()
        obs_day.lat = str(LAT)
        obs_day.lon = str(LON)
        obs_day.date = start_of_day_utc
        try:
            mr_utc = obs_day.next_rising(ephem.Moon()).datetime().replace(tzinfo=timezone.utc)
            mr_local = mr_utc.astimezone(TZ_TAIPEI)
            moonrise = f"月出 {mr_local.strftime('%H:%M')}"
        except Exception:
            moonrise = ""
    else:
        # 簡化天文公式（參考新月 2000-01-06 18:14 UTC，朔望月 29.53058867 天）
        ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
        age = ((now.astimezone(timezone.utc) - ref).total_seconds() / 86400.0) % 29.53058867
        illum = 0.5 * (1 - math.cos(2 * math.pi * age / 29.53058867))
        waxing = age < 14.765
        if abs(age - 14.765) < 0.6:
            full_note = "今日滿月"
        elif not waxing:
            full_note = f"滿月後第 {max(1, round(age - 14.765))} 天"
        else:
            full_note = f"距滿月還有 {max(1, round(14.765 - age))} 天"
        moonrise = "月出 20:52"

    # 依亮度與盈虧決定月相名稱
    if illum < 0.03:
        name = "新月"
    elif illum > 0.97:
        name = "滿月"
    elif 0.46 <= illum <= 0.54:
        name = "上弦月" if waxing else "下弦月"
    elif illum < 0.46:
        name = "眉月" if waxing else "殘月"
    else:
        name = "盈凸月" if waxing else "虧凸月"

    return {
        "illum": round(illum, 3),
        "waxing": waxing,
        "name": name,
        "full_note": full_note,
        "moonrise": moonrise,
    }


def make_advice(curr_temp: int, tmin: int, tmax: int, max_rain_12h: int, aqi: int | None, wind_lvl: int) -> str:
    """根據未來 12 小時降雨、溫差與空品產出一句出門建議。"""
    diff = tmax - tmin
    if max_rain_12h >= 60:
        return f"降雨機率 {max_rain_12h}% · 出門務必帶傘"
    if max_rain_12h >= 30:
        return f"降雨機率 {max_rain_12h}% · 出門記得帶傘"
    if aqi is not None and aqi > 100:
        return f"空品偏弱（AQI {aqi}）· 建議配戴口罩"
    if curr_temp <= 15 or tmin <= 14:
        return f"今日偏涼（最低 {tmin}°）· 出門加件外套"
    if curr_temp >= 32 or tmax >= 33:
        return f"高溫達 {tmax}° · 注意防曬補水"
    if diff >= 7:
        return f"日夜溫差 {diff}° · 建議洋蔥式穿搭"
    if wind_lvl >= 5:
        return f"風勢偏強（{wind_lvl}級）· 注意保暖防風"
    return "天氣穩定舒適 · 適合出門"


def fetch_weather(now: datetime, demo: bool = False) -> dict:
    """呼叫 Open-Meteo 取得桃園市桃園區即時天氣與 24 小時預報。"""
    if demo or requests is None:
        return _demo_weather(now)

    w_url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LAT}&longitude={LON}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m"
        "&hourly=temperature_2m,precipitation_probability,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_probability_max"
        "&timezone=Asia%2FTaipei&forecast_days=3"
    )
    a_url = (
        "https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={LAT}&longitude={LON}&current=us_aqi&timezone=Asia%2FTaipei"
    )

    try:
        wr = requests.get(w_url, timeout=15)
        wr.raise_for_status()
        w = wr.json()
    except Exception as e:
        print(f"[warn] Open-Meteo 抓取失敗（{e}），改用示意資料")
        return _demo_weather(now)

    aqi_val = None
    try:
        ar = requests.get(a_url, timeout=10)
        ar.raise_for_status()
        aqi_val = ar.json().get("current", {}).get("us_aqi")
        if aqi_val is not None:
            aqi_val = int(round(aqi_val))
    except Exception:
        pass

    cur = w["current"]
    daily = w["daily"]
    hourly = w["hourly"]

    curr_temp = int(round(cur["temperature_2m"]))
    feels = int(round(cur["apparent_temperature"]))
    humidity = int(round(cur["relative_humidity_2m"]))
    cond_text, cond_icon = wmo_to_info(int(cur["weather_code"]))
    w_dir = wind_dir_zh(float(cur["wind_direction_10m"]))
    w_lvl = kmh_to_beaufort(float(cur["wind_speed_10m"]))

    today_min = int(round(daily["temperature_2m_min"][0]))
    today_max = int(round(daily["temperature_2m_max"][0]))
    sunrise = daily["sunrise"][0].split("T")[1][:5]
    sunset = daily["sunset"][0].split("T")[1][:5]

    # 明天預報
    tmr_date = now.date() + timedelta(days=1)
    tmr_wk = WEEKDAYS_SHORT[tmr_date.weekday()]
    tmr_cond, _ = wmo_to_info(int(daily["weather_code"][1]))
    tmr_min = int(round(daily["temperature_2m_min"][1]))
    tmr_max = int(round(daily["temperature_2m_max"][1]))
    tmr_rain = int(round(daily["precipitation_probability_max"][1] or 0))
    tomorrow_summary = f"明天 {tmr_wk}　{tmr_cond} {tmr_min}–{tmr_max}°　降雨 {tmr_rain}%"

    # 未來 24 小時（每 3 小時 1 點，共 9 點）
    now_hour_str = now.strftime("%Y-%m-%dT%H:00")
    times = hourly["time"]
    start_idx = 0
    for i, t in enumerate(times):
        if t >= now_hour_str:
            start_idx = i
            break

    chart_temps, chart_rains, chart_labels = [], [], []
    midnight_idx = None
    midnight_label = ""
    prev_day = now.strftime("%Y-%m-%d")
    for step in range(9):
        idx = min(start_idx + step * 3, len(times) - 1)
        dt = datetime.fromisoformat(times[idx]).replace(tzinfo=TZ_TAIPEI)
        chart_temps.append(curr_temp if step == 0 else int(round(hourly["temperature_2m"][idx])))
        chart_rains.append(int(round(hourly["precipitation_probability"][idx] or 0)))
        chart_labels.append("現在" if step == 0 else f"{dt.strftime('%H')}時")
        d_str = dt.strftime("%Y-%m-%d")
        if step > 0 and midnight_idx is None and d_str != prev_day:
            midnight_idx = step
            midnight_label = f"{dt.strftime('%m/%d')} {WEEKDAYS_SHORT[dt.weekday()]}"
        prev_day = d_str

    # 未來 12 小時最大降雨機率
    rain_12h = max(chart_rains[:5]) if chart_rains else 0
    curr_rain = chart_rains[0] if chart_rains else 0

    return {
        "temp": curr_temp,
        "feels": feels,
        "humidity": humidity,
        "cond": cond_text,
        "icon": cond_icon,
        "tmin": today_min,
        "tmax": today_max,
        "rain": curr_rain,
        "wind_dir": w_dir,
        "wind_lvl": f"{w_lvl}級",
        "aqi": aqi_val if aqi_val is not None else "—",
        "aqi_label": aqi_label(aqi_val),
        "sunrise": sunrise,
        "sunset": sunset,
        "chart": {
            "temps": chart_temps,
            "rains": chart_rains,
            "labels": chart_labels,
            "midnight_idx": midnight_idx,
            "midnight_label": midnight_label,
        },
        "advice": make_advice(curr_temp, today_min, today_max, rain_12h, aqi_val, w_lvl),
        "tomorrow": tomorrow_summary,
        "source": "Open-Meteo",
    }


def _demo_weather(now: datetime) -> dict:
    tmr = now.date() + timedelta(days=1)
    tmr_wk = WEEKDAYS_SHORT[tmr.weekday()]
    return {
        "temp": 18,
        "feels": 17,
        "humidity": 82,
        "cond": "多雲",
        "icon": "pcloud",
        "tmin": 16,
        "tmax": 21,
        "rain": 40,
        "wind_dir": "東北",
        "wind_lvl": "3級",
        "aqi": 42,
        "aqi_label": "良好",
        "sunrise": "06:23",
        "sunset": "17:05",
        "chart": {
            "temps": [18, 17, 16, 16, 19, 21, 21, 19, 18],
            "rains": [40, 30, 20, 20, 10, 10, 20, 30, 30],
            "labels": ["現在", "00時", "03時", "06時", "09時", "12時", "15時", "18時", "21時"],
            "midnight_idx": 1,
            "midnight_label": f"{tmr.strftime('%m/%d')} {tmr_wk}",
        },
        "advice": "降雨機率 40% · 出門記得帶傘",
        "tomorrow": f"明天 {tmr_wk}　多雲 16–22°　降雨 30%",
        "source": "Open-Meteo（離線示意）",
    }


def build_payload(demo: bool = False) -> dict:
    now = datetime.now(TZ_TAIPEI)
    lunar = calc_lunar_and_countdowns(now)
    moon = calc_moon(now)
    weather = fetch_weather(now, demo=demo)

    return {
        "date_str": f"{now.year}年{now.month:02d}月{now.day:02d}日",
        "year_month_zh": f"{now.year}年 {MONTHS_ZH[now.month]}",
        "month_num": f"{now.month} 月",
        "day_num": str(now.day),
        "weekday": WEEKDAYS_ZH[now.weekday()],
        "city": CITY_DISPLAY,
        "time_str": now.strftime("%H:%M"),
        "updated_str": now.strftime("%H:%M"),
        "lunar": lunar,
        "moon": moon,
        "weather": weather,
        "battery": "—",
    }


if __name__ == "__main__":
    print(json.dumps(build_payload(), ensure_ascii=False, indent=2))
