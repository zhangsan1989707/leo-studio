#!/usr/bin/env python3
"""独立 Playwright 抖音扫码登录脚本：扫码后自动保存 Cookie 与 User-Agent 到 config/douyin_ref_cookie.json。"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"
for p in (str(WORKBENCH_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.references import save_cookie_config  # noqa: E402

LOGIN_URL = "https://www.douyin.com/"
COOKIE_DOMAINS = ["https://www.douyin.com", "https://sso.douyin.com"]
LOGIN_KEYS = {"sessionid", "sessionid_ss", "sid_tt"}


def _read_cookies(context) -> dict[str, str]:
    out: dict[str, str] = {}
    for c in context.cookies(COOKIE_DOMAINS):
        name = str(c.get("name") or "").strip()
        val = str(c.get("value") or "").strip()
        if name and val:
            out[name] = val
    return out


def run_qr_login(timeout_sec: int = 180) -> int:
    from playwright.sync_api import sync_playwright

    print("🔐 [1/3] 正在启动浏览器打开抖音登录页...", flush=True)
    with sync_playwright() as p:
        exe = Path(p.chromium.executable_path)
        browser = (
            p.chromium.launch(headless=False)
            if exe.is_file()
            else p.chromium.launch(headless=False, channel="chrome")
        )
        context = browser.new_context(viewport={"width": 1040, "height": 720}, locale="zh-CN")
        page = context.new_page()
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)

        # 自动点击页面登录按钮弹出二维码（若尚未自动弹出）
        try:
            page.wait_for_timeout(1500)
            for sel in ('button:has-text("登录")', '[data-e2e="login-button"]', "text=扫码登录"):
                loc = page.locator(sel).first
                if loc.is_visible(timeout=600):
                    loc.click(timeout=1000)
                    break
        except Exception:
            pass

        print(f"📱 [2/3] 请在弹出的浏览器中用抖音 App 扫码登录（超时 {timeout_sec}s）...", flush=True)
        deadline = time.time() + max(30, timeout_sec)
        captured: dict[str, str] | None = None
        user_agent = ""

        while time.time() < deadline:
            if page.is_closed() or not browser.is_connected():
                print("⏹ 浏览器窗口已关闭，扫码取消", flush=True)
                return 3
            cmap = _read_cookies(context)
            if {k.lower() for k in cmap} & LOGIN_KEYS:
                print("✅ 检测到登录成功，等待补全设备会话信息...", flush=True)
                page.wait_for_timeout(2500)
                try:
                    user_agent = str(page.evaluate("() => navigator.userAgent") or "").strip()
                except Exception:
                    pass
                captured = _read_cookies(context)
                break
            page.wait_for_timeout(1000)

        browser.close()
        if not captured:
            print("⌛ 等待扫码超时，未检测到登录状态", flush=True)
            return 4

        cookie_str = "; ".join(f"{k}={v}" for k, v in captured.items())
        status = save_cookie_config(cookie_str, user_agent=user_agent, source="qr_login")
        print(f"🎉 [3/3] Cookie 已自动保存（共 {len(captured)} 项，{status['cookieLength']} 字符）", flush=True)
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="抖音扫码自动获取 Cookie")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    return run_qr_login(timeout_sec=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())

