#!/usr/bin/env python3
"""將即時資料注入 template.html，截圖並轉成 Kindle Paperwhite 3 (1448×1072) 16 階灰階 PNG。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from fetch_data import build_payload

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "src" / "template.html"
DIST = ROOT / "dist"
W, H = 1448, 1072


def find_browser() -> str | None:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    for name in ("chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def screenshot_with_playwright(url: str, out_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_path))
        browser.close()


def screenshot_with_chrome(browser_bin: str, url: str, out_path: Path, profile_dir: Path) -> None:
    cmd = [
        browser_bin,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--hide-scrollbars",
        f"--user-data-dir={profile_dir}",
        f"--window-size={W},{H}",
        f"--screenshot={out_path}",
        url,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)


def to_eink_grayscale(src_png: Path, dst_png: Path, rotate_cw: bool = False) -> None:
    """轉成 8-bit 灰階（量化為墨水屏 16 階，保留柔和平滑過渡）並優化 PNG 體積。"""
    img = Image.open(src_png).convert("L")
    if img.size != (W, H):
        img = img.resize((W, H), Image.Resampling.LANCZOS)
    # 量化到 16 階灰階（0, 17, 34, ..., 255），完全對應 Kindle Carta 16 階
    img = img.point(lambda p: round(p / 17) * 17)
    if rotate_cw:
        # PW3 原生螢幕為直式 1072×1448，順時針轉 90° 讓橫放時（右側握把或左側握把）正立顯示
        img = img.rotate(-90, expand=True)
    img.save(dst_png, format="PNG", optimize=True)


def write_index_html() -> None:
    html = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kindle 桃園市電子日曆</title>
<style>
  body{margin:0;padding:24px;background:#e5e2dc;font-family:sans-serif;text-align:center}
  img{max-width:100%;height:auto;box-shadow:0 8px 32px rgba(0,0,0,.22);background:#fff}
  p{color:#555;font-size:14px;margin-top:12px}
  a{color:#222}
</style>
</head>
<body>
  <img src="preview.png" alt="Kindle Calendar Preview">
  <p>
    <a href="preview.png">preview.png (1448×1072)</a> ·
    <a href="kindle_full.png">kindle_full.png (直式旋轉)</a> ·
    <a href="kindle_base_rot.png">kindle_base_rot.png (含時鐘留白)</a>
  </p>
</body>
</html>
"""
    (DIST / "index.html").write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="使用離線示意天氣資料")
    args = parser.parse_args()

    DIST.mkdir(parents=True, exist_ok=True)
    payload = build_payload(demo=args.demo)
    (DIST / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    tpl = TEMPLATE.read_text(encoding="utf-8")
    injected = tpl.replace(
        "<!-- __INJECT_DATA__ -->",
        f"<script>window.__DATA__ = {json.dumps(payload, ensure_ascii=False)};</script>",
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        html_file = tmp_dir / "render.html"
        html_file.write_text(injected, encoding="utf-8")
        file_url = html_file.as_uri()

        raw_preview = tmp_dir / "raw_preview.png"
        raw_base = tmp_dir / "raw_base.png"

        use_pw = False
        try:
            import playwright  # noqa: F401
            use_pw = True
        except ImportError:
            pass

        if use_pw:
            screenshot_with_playwright(file_url, raw_preview)
            screenshot_with_playwright(file_url + "?mode=base", raw_base)
        else:
            browser = find_browser()
            if not browser:
                raise RuntimeError("找不到 Playwright 或 Chrome/Edge，無法渲染圖片")
            prof = tmp_dir / "profile"
            screenshot_with_chrome(browser, file_url, raw_preview, prof)
            screenshot_with_chrome(browser, file_url + "?mode=base", raw_base, prof)

        # 輸出 4 種格式供不同需求使用
        to_eink_grayscale(raw_preview, DIST / "preview.png", rotate_cw=False)
        to_eink_grayscale(raw_preview, DIST / "kindle_full.png", rotate_cw=True)
        to_eink_grayscale(raw_base, DIST / "kindle_base.png", rotate_cw=False)
        to_eink_grayscale(raw_base, DIST / "kindle_base_rot.png", rotate_cw=True)

    write_index_html()
    print(f"[ok] 已輸出至 {DIST}")


if __name__ == "__main__":
    main()
