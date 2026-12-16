#!/usr/bin/env python3
"""
抖音创作者中心网页端（creator.douyin.com）Playwright 半自动投稿引擎

背景：
  抖音官方 douyin-open-cli 自 v1.0.10~1.0.12 起已下线 video upload / video publish / comment，
  本模块作为替代投稿引擎，复用本机持久化浏览器登录态（.cache/douyin-creator-profile）：
    1. 打开抖音创作者中心上传页（首次需抖音 App 扫码登录，后续自动复用登录态）
    2. 自动上传本地成片 MP4，等待转码/上传就绪
    3. 自动拆分并填入 30 字以内「作品标题」与「作品简介 + #话题标签」
    4. 可选：自动点击「选择封面 → 上传封面」上传自定义封面
    5. 自动设置可见范围（公开 / 仅自己可见 / 好友可见）
    6. 默认安全策略：填完后绝不自动点击「发布」，保持窗口打开供人工核对并手动点击发布；
       检测到页面跳转至作品管理/发布成功时，按需自动执行本地目录归档。

Usage:
    /opt/homebrew/bin/python3.13 scripts/douyin_web_publish.py --login-only
    /opt/homebrew/bin/python3.13 scripts/douyin_web_publish.py --slug pelican-evolution-gpt63
    /opt/homebrew/bin/python3.13 scripts/douyin_web_publish.py --slug pelican-evolution-gpt63 --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = ROOT_DIR / ".cache" / "douyin-creator-profile"
UPLOAD_URL = "https://creator.douyin.com/creator-micro/content/upload"

_TITLE_MAX_LEN = 30
_SECTION_RE = re.compile(
    r"^\s*【\s*(发布标题|标题|简介文案|正文文案|简介|置顶评论引导|置顶评论|首评)\s*】\s*$"
)


def _log(msg: str) -> None:
    print(f"[douyin-web] {msg}", flush=True)


def ensure_hashtag_spaces(text: str) -> str:
    """强制确保文本中每个 #话题标签 后面都紧跟一个半角空格（含末尾标签）。"""
    if not text:
        return ""
    normalized = re.sub(r"#([^\s#]+)", r"#\1 ", text)
    lines = []
    for line in normalized.splitlines():
        has_trailing_space = line.endswith(" ")
        collapsed = re.sub(r" {2,}", " ", line).strip()
        if has_trailing_space and collapsed:
            collapsed += " "
        lines.append(collapsed)
    result = "\n".join(lines).lstrip("\n")
    if re.search(r"#[^\s#]+$", result):
        result += " "
    return result


def _trim_douyin_title(raw_title: str, max_len: int = _TITLE_MAX_LEN) -> str:
    """将标题安全裁剪至抖音创作者中心 30 字上限，优先在标点处完整收口。"""
    clean = re.sub(r"\s+", " ", (raw_title or "").strip())
    if len(clean) <= max_len:
        return clean
    candidate = clean[:max_len]
    min_pos = max(10, max_len * 2 // 5)
    # 优先在句末标点（保留标点）或停顿标点（去尾部逗号/分隔符）处收口，避免半截词
    for sep in ("！", "？", "。", "!", "?"):
        idx = candidate.rfind(sep)
        if idx >= min_pos:
            return candidate[: idx + 1].strip()
    for sep in ("，", "；", "：", "|", "—", ","):
        idx = candidate.rfind(sep)
        if idx >= min_pos:
            return candidate[:idx].strip()
    return candidate.strip()


def parse_publish_info(raw_text: str) -> dict[str, str]:
    """
    解析标准 douyin_publish_info.txt（含【发布标题】【简介文案】【置顶评论引导】分段），
    若为普通文本则返回空分段标记以便按首行规则拆分。
    """
    sections: dict[str, list[str]] = {"title": [], "desc": [], "comment": []}
    current_key: str | None = None
    has_section = False

    for line in (raw_text or "").splitlines():
        m = _SECTION_RE.match(line)
        if m:
            has_section = True
            label = m.group(1)
            if label in ("发布标题", "标题"):
                current_key = "title"
            elif label in ("置顶评论引导", "置顶评论", "首评"):
                current_key = "comment"
            else:
                current_key = "desc"
            continue
        if current_key is not None:
            sections[current_key].append(line)

    if not has_section:
        return {"has_sections": "", "title": "", "desc": "", "comment": ""}

    return {
        "has_sections": "1",
        "title": "\n".join(sections["title"]).strip(),
        "desc": "\n".join(sections["desc"]).strip(),
        "comment": "\n".join(sections["comment"]).strip(),
    }


def split_title_and_desc(
    raw_text: str,
    explicit_title: str = "",
    explicit_comment: str = "",
) -> tuple[str, str, str]:
    """
    从输入文本中提取 (30字以内标题, 规范化简介+话题, 首评文案)。
    若原标题超过 30 字，标题框填入 30 字精简版，并保留完整原标题在简介首行避免信息丢失。
    """
    parsed = parse_publish_info(raw_text)
    comment_out = (explicit_comment or "").strip() or parsed["comment"]

    if parsed["has_sections"]:
        full_title = (explicit_title or "").strip() or parsed["title"]
        desc_body = parsed["desc"]
    else:
        lines = [ln.rstrip() for ln in (raw_text or "").splitlines()]
        first_idx = next((i for i, ln in enumerate(lines) if ln.strip()), None)
        if explicit_title.strip():
            full_title = explicit_title.strip()
            desc_body = (raw_text or "").strip()
        elif first_idx is not None:
            first_line = lines[first_idx].strip()
            rest = "\n".join(lines[first_idx + 1 :]).strip()
            if rest and not first_line.startswith("#"):
                full_title = first_line
                desc_body = rest
            else:
                # 仅有单行或全为话题时，标题取去掉话题的前 30 字
                no_tags = re.sub(r"#[^\s#]+", "", first_line).strip()
                full_title = no_tags or first_line
                desc_body = (raw_text or "").strip()
        else:
            full_title = ""
            desc_body = ""

    short_title = _trim_douyin_title(full_title, _TITLE_MAX_LEN)
    if full_title and len(full_title) > _TITLE_MAX_LEN and full_title not in desc_body:
        desc_body = f"{full_title}\n\n{desc_body}".strip() if desc_body else full_title

    final_desc = ensure_hashtag_spaces(desc_body)
    return short_title, final_desc, comment_out


def resolve_slug_assets(slug: str) -> tuple[Path | None, Path | None, Path | None]:
    """按 slug 自动定位 out/<slug> 下的成片 MP4、封面与 douyin_publish_info.txt。"""
    out_dir = ROOT_DIR / "out" / slug
    if not out_dir.is_dir():
        return None, None, None

    video_candidates = [
        out_dir / f"{slug}_final.mp4",
        out_dir / f"{slug}.mp4",
        out_dir / "video.mp4",
    ]
    video_path = next((p for p in video_candidates if p.is_file()), None)
    if video_path is None:
        mp4s = sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        video_path = mp4s[0] if mp4s else None

    cover_candidates = [
        out_dir / "cover.png",
        out_dir / "cover.jpg",
        out_dir / f"{slug}_cover.png",
        out_dir / "cover_9x16.png",
    ]
    cover_path = next((p for p in cover_candidates if p.is_file()), None)

    info_path = out_dir / "douyin_publish_info.txt"
    if not info_path.is_file():
        info_path = None

    return video_path, cover_path, info_path


def _launch_context(p: Any, profile_dir: Path):
    profile_dir.mkdir(parents=True, exist_ok=True)
    common_kwargs = {
        "user_data_dir": str(profile_dir),
        "headless": False,
        "viewport": {"width": 1440, "height": 920},
        "locale": "zh-CN",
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


def _is_login_page(page: Any) -> bool:
    url = (page.url or "").lower()
    if any(k in url for k in ("login", "passport", "sso.douyin")):
        return True
    try:
        # 创作者中心未登录时常见扫码登录提示或“我是创作者”落地页
        for sel in ("text=扫码登录", "text=手机号登录", "text=抖音扫码登录"):
            if page.locator(sel).first.is_visible(timeout=200):
                return True
    except Exception:
        pass
    return False


def _wait_for_upload_ready(page: Any, timeout_sec: int = 180) -> bool:
    """等待用户完成扫码登录（如需要）并进入创作者中心视频上传页。"""
    deadline = time.time() + max(30, timeout_sec)
    warned_login = False
    while time.time() < deadline:
        if page.is_closed():
            return False
        url = page.url or ""
        try:
            file_in = page.locator("input[type='file']").first
            if file_in.count() > 0 and not _is_login_page(page) and "/content/upload" in url:
                return True
        except Exception:
            pass

        if _is_login_page(page):
            if not warned_login:
                _log("📱 检测到尚未登录抖音创作者中心，请在弹出的浏览器中用抖音 App 扫码登录（最长等待 3 分钟）...")
                warned_login = True
        elif "creator.douyin.com" in url and "/content/upload" not in url and "/content/publish" not in url:
            # 登录后若停在首页，自动跳转到上传页
            try:
                page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
        time.sleep(1.5)
    return False


def _upload_video_file(page: Any, video_path: Path, wait_editor_sec: int = 180) -> bool:
    """通过上传页 file input 上传本地 MP4，并等待进入作品发布表单页。"""
    selectors = [
        "input[type='file'][accept*='video']",
        "input[type='file'][accept*='mp4']",
        "input[type='file']",
    ]
    uploaded = False
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() > 0:
                loc.set_input_files(str(video_path))
                uploaded = True
                _log(f"⬆️ 已选择视频文件开始上传：{video_path.name}")
                break
        except Exception:
            continue

    if not uploaded:
        _log("❌ 未定位到视频上传控件，请在浏览器中手动拖拽视频文件。")
        return False

    # 等待页面跳转到发布表单（出现标题框或简介编辑区）
    deadline = time.time() + max(60, wait_editor_sec)
    editor_selectors = (
        "input[placeholder*='填写作品标题']",
        "input[placeholder*='作品标题']",
        ".zone-container[contenteditable='true']",
        "div[contenteditable='true']",
    )
    while time.time() < deadline:
        if page.is_closed():
            return False
        for sel in editor_selectors:
            try:
                if page.locator(sel).first.is_visible(timeout=400):
                    _log("✅ 已进入抖音作品发布编辑页")
                    return True
            except Exception:
                pass
        time.sleep(1.0)

    _log("⚠️ 等待发布编辑页超时，请检查浏览器中视频上传状态。")
    return False


def _fill_title_and_desc(page: Any, title: str, desc: str) -> None:
    # 1. 填入作品标题（<= 30 字）
    if title:
        filled_title = False
        for sel in (
            "input[placeholder*='填写作品标题']",
            "input[placeholder*='作品标题']",
            "input[placeholder*='标题']",
        ):
            loc = page.locator(sel).first
            try:
                if loc.is_visible(timeout=1500):
                    loc.click()
                    loc.fill(title)
                    _log(f"✅ 已填入作品标题（{len(title)} 字）：{title}")
                    filled_title = True
                    break
            except Exception:
                continue
        if not filled_title:
            _log("⚠️ 未定位到作品标题输入框，请手动粘贴标题。")

    # 2. 填入作品简介与 #话题标签（逐个触发话题识别）
    if not desc:
        return
    editor = None
    for sel in (
        ".zone-container[contenteditable='true']",
        "[data-placeholder*='作品简介']",
        "[data-placeholder*='添加作品简介']",
        "div[contenteditable='true']",
    ):
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=1500):
                editor = loc
                break
        except Exception:
            continue

    if editor is None:
        _log("⚠️ 未定位到作品简介编辑器，请手动粘贴文案与话题。")
        return

    try:
        editor.click()
        time.sleep(0.25)
        # 清空可能存在的默认占位内容（如视频文件名）
        page.keyboard.press("Meta+A")
        page.keyboard.press("Backspace")
        time.sleep(0.15)

        # 按行写入：普通正文用 insert_text 快速写入；#话题 逐个输入后按空格触发话题胶囊
        token_re = re.compile(r"(#[^\s#]+)")
        lines = desc.splitlines()
        for line_idx, line in enumerate(lines):
            parts = token_re.split(line)
            for part_idx, part in enumerate(parts):
                if not part:
                    continue
                if part.startswith("#") and len(part) > 1:
                    page.keyboard.type(part, delay=25)
                    time.sleep(0.35)
                    page.keyboard.press("Space")
                    time.sleep(0.15)
                else:
                    # 去掉因上一步已按 Space 产生的前导多余空格
                    prev_is_tag = part_idx > 0 and parts[part_idx - 1].startswith("#")
                    text_chunk = part.lstrip(" ") if prev_is_tag else part
                    if text_chunk:
                        page.keyboard.insert_text(text_chunk)
            if line_idx < len(lines) - 1:
                page.keyboard.press("Enter")
                time.sleep(0.08)

        _log(f"✅ 已填入作品简介与话题标签（共 {len(desc)} 字）")
    except Exception as exc:
        _log(f"⚠️ 作品简介自动填充部分异常（{exc}），请在浏览器中检查并微调。")


def _wait_for_video_upload_done(page: Any, timeout_sec: int = 180) -> bool:
    """等待视频上传完成（例如出现「重新上传」或封面按钮可点击），避免封面弹窗尚未就绪。"""
    deadline = time.time() + max(30, timeout_sec)
    while time.time() < deadline:
        if page.is_closed():
            return False
        for marker in ("text=重新上传", "text=上传成功", "text=选择封面", "text=修改封面"):
            try:
                if page.locator(marker).first.is_visible(timeout=300):
                    return True
            except Exception:
                pass
        time.sleep(1.2)
    return False


def _upload_custom_cover(page: Any, cover_path: Path) -> bool:
    """点击「选择封面 / 修改封面」并在弹窗中上传本地自定义封面。"""
    if not cover_path.is_file():
        return False
    _log(f"🖼️ 准备上传自定义封面：{cover_path.name}（等待视频转码封面区就绪...）")
    _wait_for_video_upload_done(page, timeout_sec=120)
    time.sleep(1.0)

    try:
        opened = False
        for sel in (
            "text=选择封面",
            "text=修改封面",
            "text=更换封面",
            "[class*='cover'] button",
        ):
            loc = page.locator(sel).first
            try:
                if loc.is_visible(timeout=2000):
                    loc.scroll_into_view_if_needed()
                    loc.click()
                    opened = True
                    time.sleep(1.2)
                    break
            except Exception:
                continue

        if not opened:
            _log(f"⚠️ 未找到「选择封面」按钮，请在浏览器中手动上传封面：{cover_path.name}")
            return False

        # 切换到「上传封面」Tab
        for tab_sel in ("text=上传封面", "text=本地上传"):
            tab = page.locator(tab_sel).first
            try:
                if tab.is_visible(timeout=2000):
                    tab.click()
                    time.sleep(0.6)
                    break
            except Exception:
                continue

        img_input = page.locator("input[type='file'][accept*='image']").last
        if img_input.count() == 0:
            img_input = page.locator("input[type='file']").last
        if img_input.count() == 0:
            _log(f"⚠️ 封面弹窗未找到图片上传控件，请手动上传：{cover_path.name}")
            return False

        img_input.set_input_files(str(cover_path))
        time.sleep(2.5)

        for ok_sel in ("button:has-text('完成')", "button:has-text('确定')", "button:has-text('保存')"):
            ok_btn = page.locator(ok_sel).last
            try:
                if ok_btn.is_visible(timeout=2500):
                    ok_btn.click()
                    time.sleep(1.0)
                    _log(f"✅ 自定义封面已上传并确认：{cover_path.name}")
                    return True
            except Exception:
                continue

        _log(f"ℹ️ 封面图片已载入弹窗（{cover_path.name}），请在弹窗中确认裁剪并点击「完成」。")
        return True
    except Exception as exc:
        _log(f"⚠️ 封面自动上传未完成（{exc}），请在浏览器中手动上传：{cover_path.name}")
        return False


def _set_visibility(page: Any, private_status: int) -> None:
    """设置可见范围：0=公开/所有人可见（默认），1=仅自己可见，2=好友可见。"""
    if private_status == 0:
        return
    targets = {
        1: ("仅自己可见", "私密"),
        2: ("互相关注朋友可见", "好友可见"),
    }.get(private_status, ())
    for label in targets:
        try:
            loc = page.locator(f"label:has-text('{label}'), span:has-text('{label}')").first
            if loc.is_visible(timeout=1500):
                loc.scroll_into_view_if_needed()
                loc.click()
                _log(f"✅ 已设置可见范围：{label}")
                return
        except Exception:
            continue
    _log(f"⚠️ 未能自动切换可见范围（private_status={private_status}），请在发布前手动确认。")


def _detect_published_success(page: Any) -> bool:
    """检测用户是否已在浏览器中点击发布并跳转到作品管理或出现发布成功提示。"""
    try:
        url = (page.url or "").lower()
        if "/content/manage" in url or "/content/post/video" in url:
            return True
        if page.locator("text=发布成功").first.is_visible(timeout=150):
            return True
    except Exception:
        pass
    return False


def run_web_publish(
    *,
    slug: str = "",
    video_path: Path | None = None,
    cover_path: Path | None = None,
    title: str = "",
    desc: str = "",
    private_status: int = 0,
    comment_text: str = "",
    auto_publish: bool = False,
    auto_archive: bool = False,
    archive_fn: Callable[[str], str | None] | None = None,
    dry_run: bool = False,
    login_only: bool = False,
    no_wait: bool = False,
    profile_dir: Path = PROFILE_DIR,
    login_timeout_sec: int = 180,
) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(
            f"❌ 当前 Python ({sys.executable}) 未安装 Playwright：{exc}\n"
            "   请改用已安装 Playwright 的解释器运行：/opt/homebrew/bin/python3.13 scripts/douyin_cli_publish.py ...",
            flush=True,
        )
        return 1

    if dry_run and not login_only:
        profile_ready = (profile_dir / "Default").exists() or any(profile_dir.glob("*")) if profile_dir.is_dir() else False
        print("\n🧪 [Dry-Run · 网页端引擎] 本地参数校验通过：", flush=True)
        print(f"   - 浏览器登录态缓存目录: {profile_dir}（{'已有缓存' if profile_ready else '首次运行需扫码'}）", flush=True)
        print(f"   - 作品标题 ({len(title)}/{_TITLE_MAX_LEN} 字): {title or '(空)'}", flush=True)
        print(f"   - 作品简介 ({len(desc)} 字): {desc[:120]}{'...' if len(desc) > 120 else ''}", flush=True)
        if comment_text:
            print(f"   - 互动首评（审核通过后手动发）: {comment_text}", flush=True)
        print("   - 未启动浏览器，未上传视频。", flush=True)
        return 0

    if not login_only and (video_path is None or not video_path.is_file()):
        print(f"❌ 找不到视频文件: {video_path}", flush=True)
        return 1

    with sync_playwright() as p:
        ctx = _launch_context(p, profile_dir)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        _log(f"🌐 正在打开抖音创作者中心：{UPLOAD_URL}")
        page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=45000)

        if not _wait_for_upload_ready(page, timeout_sec=login_timeout_sec):
            _log("❌ 等待抖音创作者中心登录/上传页加载超时或窗口被关闭。")
            try:
                ctx.close()
            except Exception:
                pass
            return 1

        if login_only:
            _log(f"✅ 抖音创作者中心已登录并缓存至：{profile_dir}")
            _log("👉 后续投稿将直接复用该登录态；你可以直接关闭此浏览器窗口。")
        else:
            assert video_path is not None
            if _upload_video_file(page, video_path):
                time.sleep(1.5)
                _fill_title_and_desc(page, title, desc)
                if cover_path and cover_path.is_file():
                    _upload_custom_cover(page, cover_path)
                _set_visibility(page, private_status)

                if auto_publish:
                    _log("⏳ 正在等待视频上传彻底完成后自动点击「发布」...")
                    _wait_for_video_upload_done(page, timeout_sec=180)
                    time.sleep(1.5)
                    pub_btn = page.locator("button:has-text('发布')").last
                    try:
                        if pub_btn.is_visible(timeout=5000):
                            pub_btn.scroll_into_view_if_needed()
                            pub_btn.click()
                            _log("🚀 已点击「发布」按钮，等待发布结果...")
                            time.sleep(4.0)
                    except Exception as exc:
                        _log(f"⚠️ 自动点击「发布」失败（{exc}），请在浏览器中手动点击。")
                else:
                    _log("========================================================")
                    _log("✅ 抖音创作者中心内容已自动填充完成（默认绝不自动点击发布）！")
                    _log("👉 请在浏览器中核对视频、封面、标题与话题，确认无误后手动点击「发布」。")
                    if comment_text:
                        _log(f"💬 互动首评文案（作品发布后复制发送）：\n{comment_text}")
                    _log("========================================================")

        if no_wait:
            try:
                ctx.close()
            except Exception:
                pass
            return 0

        published_detected = False
        try:
            while len(ctx.pages) > 0:
                if not login_only and not published_detected:
                    for pg in list(ctx.pages):
                        if not pg.is_closed() and _detect_published_success(pg):
                            published_detected = True
                            _log("🎉 检测到作品已在抖音创作者中心提交发布！")
                            if auto_archive and slug and archive_fn is not None:
                                try:
                                    moved_to = archive_fn(slug)
                                    _log(f"📦 已自动标记抖音已发布{f'并归档至 {moved_to}' if moved_to else ''}")
                                except Exception as exc:
                                    _log(f"⚠️ 自动归档失败: {exc}")
                            break
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="抖音创作者中心网页端 Playwright 半自动投稿工具")
    parser.add_argument("--slug", default="", help="剧集 slug（传入后可自动定位 out/<slug> 下的视频/封面/文案）")
    parser.add_argument("--video", default="", help="成片 MP4 绝对路径")
    parser.add_argument("--cover", default="", help="可选：自定义封面图片绝对路径")
    parser.add_argument("--title", default="", help="可选：作品标题（<=30 字）")
    parser.add_argument("--text", default="", help="投稿文案（或 douyin_publish_info.txt 全文）")
    parser.add_argument("--text-file", default="", help="从 UTF-8 文件读取投稿文案")
    parser.add_argument("--private-status", type=int, default=0, choices=[0, 1, 2], help="0=公开 1=仅自己可见 2=好友可见")
    parser.add_argument("--comment", default="", help="可选：发布后提示复制的首评文案")
    parser.add_argument("--comment-file", default="", help="从 UTF-8 文件读取首评")
    parser.add_argument("--auto-publish", action="store_true", help="填完后自动点击发布（默认关闭，交由人工核对）")
    parser.add_argument("--auto-archive", action="store_true", help="检测到发布成功后自动归档 out/<slug>")
    parser.add_argument("--login-only", action="store_true", help="仅打开抖音创作者中心供扫码登录并缓存登录态")
    parser.add_argument("--dry-run", action="store_true", help="仅做本地参数与文案拆分校验，不启动浏览器")
    parser.add_argument("--no-wait", action="store_true", help="填充完后直接关闭浏览器退出")
    parser.add_argument("--profile-dir", default=str(PROFILE_DIR), help="持久化浏览器登录态目录")
    args = parser.parse_args()

    if args.login_only:
        return run_web_publish(
            login_only=True,
            no_wait=args.no_wait,
            profile_dir=Path(args.profile_dir).expanduser().resolve(),
        )

    auto_video, auto_cover, auto_info = resolve_slug_assets(args.slug) if args.slug else (None, None, None)
    video_path = Path(args.video).resolve() if args.video.strip() else auto_video
    cover_path = Path(args.cover).resolve() if args.cover.strip() else auto_cover

    raw_text = args.text
    if args.text_file:
        raw_text = Path(args.text_file).read_text(encoding="utf-8")
    elif not raw_text and auto_info:
        raw_text = auto_info.read_text(encoding="utf-8")

    comment_text = args.comment
    if args.comment_file:
        comment_text = Path(args.comment_file).read_text(encoding="utf-8")

    title, desc, comment_out = split_title_and_desc(
        raw_text,
        explicit_title=args.title,
        explicit_comment=comment_text,
    )

    archive_cb = None
    if args.auto_archive and args.slug:
        from douyin_cli_publish import archive_published_episode

        archive_cb = lambda s: archive_published_episode(s)

    return run_web_publish(
        slug=args.slug,
        video_path=video_path,
        cover_path=cover_path,
        title=title,
        desc=desc,
        private_status=args.private_status,
        comment_text=comment_out,
        auto_publish=args.auto_publish,
        auto_archive=args.auto_archive,
        archive_fn=archive_cb,
        dry_run=args.dry_run,
        no_wait=args.no_wait,
        profile_dir=Path(args.profile_dir).expanduser().resolve(),
    )


if __name__ == "__main__":
    sys.exit(main())
