#!/usr/bin/env python3
"""头条号本机半自动填草稿箱脚本（Playwright 持久登录态）。

硬性安全约束：
1. 仅自动完成：打开 mp.toutiao.com 发文页 → 填标题 → 导入 .docx（含配图）/回退粘贴干净 HTML
   → 上传 16:9 单图封面 → 勾选「投放广告赚收益」与（按需）「头条首发」。
2. 严禁自动点击「预览并发布」「发布」「定时发布」！填完后保持浏览器窗口打开，交由用户人工核对并手动发布。

Usage:
    /opt/homebrew/bin/python3.13 scripts/toutiao/fill_draft.py <slug> [--no-exclusive] [--no-ad]
    /opt/homebrew/bin/python3.13 scripts/toutiao/fill_draft.py --login-only
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from toutiao.export import OUT_TOUTIAO_DIR, export_toutiao_bundle  # noqa: E402

PROFILE_DIR = ROOT_DIR / ".cache" / "toutiao-browser-profile"
PUBLISH_URL = "https://mp.toutiao.com/profile_v4/graphic/publish"


def _log(msg: str) -> None:
    print(f"[toutiao-fill] {msg}", flush=True)


def _launch_context(p: Any):
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    common_kwargs = {
        "user_data_dir": str(PROFILE_DIR),
        "headless": False,
        "viewport": {"width": 1440, "height": 920},
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    }
    try:
        return p.chromium.launch_persistent_context(channel="chrome", **common_kwargs)
    except Exception as exc:
        _log(f"未检测到本机 Chrome channel（{exc}），改用 Playwright Chromium 启动...")
        return p.chromium.launch_persistent_context(**common_kwargs)


def _wait_for_editor_ready(page: Any, timeout_sec: int = 180) -> bool:
    """Wait until user finishes QR login (if needed) and graphic editor is visible."""
    deadline = time.time() + timeout_sec
    warned_login = False
    while time.time() < deadline:
        url = page.url or ""
        # Check if title input or contenteditable editor is present
        title_loc = page.locator("textarea[placeholder*='标题'], input[placeholder*='标题']").first
        try:
            if title_loc.is_visible(timeout=800):
                return True
        except Exception:
            pass

        if ("login" in url or "auth" in url or "passport" in url) and not warned_login:
            _log("检测到未登录头条号，请在弹出的浏览器中扫码登录（最长等待 3 分钟）...")
            warned_login = True
        elif "/profile_v4/graphic/publish" not in url and "mp.toutiao.com" in url and "login" not in url:
            try:
                page.goto(PUBLISH_URL, wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
        time.sleep(1.5)
    return False


def _fill_title(page: Any, title: str) -> bool:
    clean_title = title.strip()[:30]
    for sel in [
        "textarea[placeholder*='请输入文章标题']",
        "textarea[placeholder*='标题']",
        "input[placeholder*='标题']",
    ]:
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=1500):
                loc.click()
                loc.fill(clean_title)
                _log(f"已填入标题（{len(clean_title)} 字）：{clean_title}")
                return True
        except Exception:
            continue
    _log("⚠️ 未定位到标题输入框，请手动粘贴标题。")
    return False


def _import_docx(page: Any, docx_path: Path) -> bool:
    if not docx_path.is_file():
        return False

    # Try clicking the toolbar "文档导入" button (often has title/aria-label or tooltip containing 导入)
    import_triggers = [
        "[aria-label*='文档导入']",
        "[title*='文档导入']",
        "[data-tooltip*='文档导入']",
        "button:has-text('文档导入')",
        ".syl-toolbar-button[class*='import']",
        ".byte-tooltip-wrapper:has-text('导入')",
    ]
    opened_modal = False
    for sel in import_triggers:
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=1200):
                loc.click()
                time.sleep(1.0)
                if page.locator("text=文档导入").first.is_visible(timeout=1500):
                    opened_modal = True
                    break
        except Exception:
            continue

    # Fallback: try last toolbar button icon in Toutiao's top editor toolbar
    if not opened_modal:
        try:
            toolbar_btns = page.locator(".syl-toolbar button, .editor-toolbar button, [class*='toolbar'] button")
            cnt = toolbar_btns.count()
            for idx in range(max(0, cnt - 4), cnt):
                btn = toolbar_btns.nth(idx)
                try:
                    btn.hover(timeout=500)
                    time.sleep(0.25)
                    if page.locator("text=文档导入").first.is_visible(timeout=400):
                        btn.click()
                        time.sleep(1.0)
                        opened_modal = True
                        break
                except Exception:
                    continue
        except Exception:
            pass

    if opened_modal:
        try:
            choose_btn = page.locator("button:has-text('选择文档')").first
            if choose_btn.is_visible(timeout=2000):
                with page.expect_file_chooser(timeout=10000) as fc_info:
                    choose_btn.click()
                fc_info.value.set_files(str(docx_path))
                _log(f"已通过「文档导入」上传：{docx_path.name}（等待头条解析正文与配图...）")
                time.sleep(4.5)
                return True
        except Exception as exc:
            _log(f"通过选择文档弹窗上传失败（{exc}），尝试直接写入 file input...")

        try:
            file_input = page.locator("input[type='file'][accept*='docx'], input[type='file'][accept*='.doc']").first
            if file_input.count() > 0:
                file_input.set_input_files(str(docx_path))
                _log(f"已通过隐藏 file input 导入：{docx_path.name}")
                time.sleep(4.5)
                return True
        except Exception:
            pass

    return False


def _paste_clean_html(page: Any, html_content: str, plain_content: str) -> bool:
    """Fallback: dispatch a clean synthetic paste event with text/html into the ProseMirror editor."""
    editor_selectors = [
        ".ProseMirror[contenteditable='true']",
        "[contenteditable='true'].ProseMirror",
        "div[contenteditable='true']",
    ]
    for sel in editor_selectors:
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=1500):
                loc.click()
                time.sleep(0.3)
                page.evaluate(
                    """([selector, htmlStr, plainStr]) => {
                        const el = document.querySelector(selector);
                        if (!el) return;
                        el.focus();
                        const dt = new DataTransfer();
                        dt.setData('text/html', htmlStr);
                        dt.setData('text/plain', plainStr);
                        const evt = new ClipboardEvent('paste', {
                            bubbles: true,
                            cancelable: true,
                            clipboardData: dt,
                        });
                        el.dispatchEvent(evt);
                    }""",
                    [sel, html_content, plain_content],
                )
                _log("已通过干净 HTML 富文本事件填充正文（如含配图请在草稿页确认或改点「文档导入」）。")
                time.sleep(1.5)
                return True
        except Exception:
            continue
    _log("⚠️ 未定位到正文编辑器，请手动点「文档导入」上传 article_toutiao.docx。")
    return False


def _upload_cover(page: Any, cover_path: Path) -> bool:
    if not cover_path.is_file():
        return False
    try:
        # Scroll down to cover area
        cover_label = page.locator("text=展示封面").first
        if cover_label.is_visible(timeout=2000):
            cover_label.scroll_into_view_if_needed()
            time.sleep(0.5)

        # Ensure "单图" radio is selected
        single_radio = page.locator("label:has-text('单图')").first
        if single_radio.is_visible(timeout=1200):
            single_radio.click()
            time.sleep(0.4)

        # Click the '+' upload box in cover section
        upload_box = page.locator(".article-cover-add, [class*='cover'] [class*='add'], [class*='cover'] .byte-upload").first
        if upload_box.is_visible(timeout=1500):
            upload_box.click()
            time.sleep(1.0)
            # Toutiao opens a "选择封面" modal with "本地上传" tab or direct file input
            local_tab = page.locator("text=本地上传").first
            if local_tab.is_visible(timeout=1500):
                local_tab.click()
                time.sleep(0.4)
            img_input = page.locator("input[type='file'][accept*='image']").last
            if img_input.count() > 0:
                img_input.set_input_files(str(cover_path))
                time.sleep(2.5)
                confirm_btn = page.locator("button:has-text('确定')").last
                if confirm_btn.is_visible(timeout=3000):
                    confirm_btn.click()
                    time.sleep(1.0)
                _log(f"已上传 16:9 单图封面：{cover_path.name}")
                return True
    except Exception as exc:
        _log(f"⚠️ 封面自动上传未完成（{exc}），请手动点「展示封面 → +」上传 {cover_path.name}。")
    return False


def _ensure_checkbox_or_radio(page: Any, label_text: str, want_checked: bool) -> None:
    try:
        lbl = page.locator(f"label:has-text('{label_text}')").first
        if not lbl.is_visible(timeout=1500):
            return
        lbl.scroll_into_view_if_needed()
        inp = lbl.locator("input").first
        if inp.count() > 0:
            is_checked = inp.is_checked()
            if is_checked != want_checked:
                lbl.click()
                time.sleep(0.3)
        elif want_checked:
            lbl.click()
            time.sleep(0.3)
        _log(f"已确认选项「{label_text}」= {'勾选' if want_checked else '取消'}")
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="头条号本机半自动填草稿箱脚本（绝不自动点发布）")
    parser.add_argument("slug", nargs="?", default="", help="头条文章 slug")
    parser.add_argument("--login-only", action="store_true", help="仅打开头条后台供扫码登录并缓存登录态")
    parser.add_argument("--no-exclusive", action="store_true", help="不勾选「头条首发」")
    parser.add_argument("--no-ad", action="store_true", help="不勾选「投放广告赚收益」")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        _log(f"❌ 未检测到 Python Playwright：{exc}")
        return 1

    bundle: dict[str, Any] | None = None
    out_dir: Path | None = None
    if not args.login_only:
        if not args.slug:
            _log("❌ 请提供头条文章 slug，或使用 --login-only")
            return 1
        out_dir = OUT_TOUTIAO_DIR / args.slug
        bundle_path = out_dir / "publish_bundle.json"
        if not bundle_path.is_file():
            _log(f"未找到发布包，先自动执行导出：{args.slug}")
            bundle = export_toutiao_bundle(args.slug)
        else:
            bundle = json.loads(bundle_path.read_text(encoding="utf-8"))

    with sync_playwright() as p:
        ctx = _launch_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        _log(f"正在打开头条号发文页：{PUBLISH_URL}")
        page.goto(PUBLISH_URL, wait_until="domcontentloaded", timeout=45000)

        if not _wait_for_editor_ready(page, timeout_sec=180):
            _log("❌ 等待登录/编辑器加载超时，请手动操作后关闭浏览器。")
            return 1

        if args.login_only:
            _log("✅ 头条号已登录并缓存本地登录态（.cache/toutiao-browser-profile/）。你可以关闭窗口或直接发文。")
        elif bundle and out_dir:
            _fill_title(page, str(bundle.get("title") or args.slug))
            time.sleep(0.5)

            docx_path = out_dir / "article_toutiao.docx"
            imported = _import_docx(page, docx_path)
            if not imported:
                _log("未能自动触发「文档导入」弹窗，改用干净富文本 HTML 填充正文...")
                _paste_clean_html(
                    page,
                    str(bundle.get("articleHtml") or ""),
                    str(bundle.get("articlePlain") or ""),
                )

            cover_path = out_dir / "cover_16x9.png"
            if cover_path.is_file():
                _upload_cover(page, cover_path)

            _ensure_checkbox_or_radio(page, "投放广告赚收益", not args.no_ad)
            _ensure_checkbox_or_radio(page, "头条首发", not args.no_exclusive)

            _log("========================================================")
            _log("✅ 草稿自动填充已完成！脚本绝不自动点击「发布」。")
            _log("👉 请在浏览器中核对正文、配图、封面与开关，确认无误后手动点击「预览并发布」。")
            _log("========================================================")

        # Keep browser alive until user closes it manually
        try:
            while len(ctx.pages) > 0:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
