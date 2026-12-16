#!/usr/bin/env python3
"""
抖音官方 CLI (douyin-open-cli) 自动投稿执行器
供本地终端和创作工作台后台任务队列调用：
  1. 校验 douyin-open-cli 登录态与 video.create 权限
  2. 可选：调用 video upload-image 上传自定义封面并提取 image_id
  3. 调用 video upload 上传本地成片 MP4 并提取加密 video_id
  4. 规范化话题标签（确保每个 #标签 后严格带一个半角空格）并调用 video publish --data @FILE --yes
  5. 可选：投稿成功后调用 comment create 发送互动首评
  6. 可选：投稿成功后自动标记已发布并归档 out/<slug> -> out/已发布/<slug>-已发布
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = ROOT_DIR / "workbench"


def resolve_cli_bin() -> str:
    env_bin = os.environ.get("DOUYIN_OPEN_CLI_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    home_bin = Path.home() / ".local" / "bin" / "douyin-open-cli"
    if home_bin.is_file():
        return str(home_bin)
    found = shutil.which("douyin-open-cli")
    if found:
        return found
    raise FileNotFoundError(
        "未找到 douyin-open-cli，请先安装至 ~/.local/bin/douyin-open-cli 或配置 PATH"
    )


def ensure_hashtag_spaces(text: str) -> str:
    """
    强制确保文本中每个 #话题标签 后面都紧跟一个半角空格（包括最后一个标签末尾），
    防止抖音发布后最后一个或粘连的话题标签不生效。
    """
    if not text:
        return ""
    # 先把形如 "#标签A#标签B" 拆开并确保每个 #标签 后都有空格
    normalized = re.sub(r"#([^\s#]+)", r"#\1 ", text)
    # 合并连续多个普通空格（保留换行符），但保留最后一个标签末尾的单个空格
    lines = []
    for line in normalized.splitlines():
        has_trailing_space = line.endswith(" ")
        collapsed = re.sub(r" {2,}", " ", line).strip()
        if has_trailing_space and collapsed:
            collapsed += " "
        lines.append(collapsed)
    result = "\n".join(lines).lstrip("\n")
    # 若整段以 #标签 结尾，确保末尾有一个半角空格
    if re.search(r"#[^\s#]+$", result):
        result += " "
    return result


def _find_key_recursive(obj: Any, target_keys: tuple[str, ...]) -> str:
    if isinstance(obj, dict):
        for k in target_keys:
            val = obj.get(k)
            if isinstance(val, (str, int)) and str(val).strip():
                return str(val).strip()
        for v in obj.values():
            hit = _find_key_recursive(v, target_keys)
            if hit:
                return hit
    elif isinstance(obj, list):
        for item in obj:
            hit = _find_key_recursive(item, target_keys)
            if hit:
                return hit
    return ""


def _parse_cli_json(stdout: str) -> dict[str, Any]:
    raw = (stdout or "").strip()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # 兼容前置升级提示行，尝试解析最后一行或最后一个 JSON 对象
        for line in reversed(raw.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    return json.loads(line)
                except Exception:
                    pass
        idx = raw.rfind("{")
        if idx != -1:
            try:
                return json.loads(raw[idx:])
            except Exception:
                pass
    return {"raw": raw}


def run_cli(cli_bin: str, args: list[str], timeout: int = 300) -> tuple[int, dict[str, Any], str]:
    cmd = [cli_bin, *args]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    parsed = _parse_cli_json(proc.stdout)
    stderr = (proc.stderr or "").strip()
    return proc.returncode, parsed, stderr


def _extract_error_msg(parsed: dict[str, Any], stderr: str) -> str:
    err = parsed.get("error")
    if isinstance(err, dict):
        parts = [str(err.get("code") or ""), str(err.get("message") or "")]
        details = err.get("details")
        if details:
            parts.append(json.dumps(details, ensure_ascii=False))
        return " | ".join(p for p in parts if p)
    data = parsed.get("data")
    if isinstance(data, dict):
        desc = _find_key_recursive(data, ("description", "error_msg", "message", "status_msg"))
        if desc:
            return desc
    return stderr or json.dumps(parsed, ensure_ascii=False)[:400]


def _parse_help_subcommands(help_text: str) -> set[str]:
    """提取 cobra/CLI `--help` 输出中的 Available Commands 子命令名集合。"""
    cmds: set[str] = set()
    in_cmds = False
    for line in (help_text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("Available Commands:"):
            in_cmds = True
            continue
        if in_cmds:
            if not stripped:
                in_cmds = False
                continue
            if stripped.startswith(("Flags:", "Global Flags:", "Use ")):
                in_cmds = False
                continue
            m = re.match(r"^\s+([a-zA-Z0-9_-]+)\b", line)
            if m:
                cmds.add(m.group(1))
    return cmds


def _check_cli_publish_support(cli_bin: str) -> tuple[bool, str]:
    """
    校验已安装的 douyin-open-cli 是否真实包含 video upload / video publish 等写操作子命令。
    部分只读版本（如 v1.0.12）仅含查询命令，缺少上传/发布/评论能力。
    """
    try:
        top_proc = subprocess.run(
            [cli_bin, "--help"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        vid_proc = subprocess.run(
            [cli_bin, "video", "--help"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except Exception as exc:
        return False, f"执行 {cli_bin} --help 探测子命令失败: {exc}"

    top_out = f"{top_proc.stdout or ''}\n{top_proc.stderr or ''}"
    vid_out = f"{vid_proc.stdout or ''}\n{vid_proc.stderr or ''}"
    top_cmds = _parse_help_subcommands(top_out)
    vid_cmds = _parse_help_subcommands(vid_out)

    missing: list[str] = []
    if "video" not in top_cmds and not re.search(r"^\s+video\b", top_out, re.MULTILINE):
        missing.append("video")
    if "upload" not in vid_cmds and not re.search(r"^\s+upload\b", vid_out, re.MULTILINE):
        missing.append("video upload")
    if "publish" not in vid_cmds and not re.search(r"^\s+publish\b", vid_out, re.MULTILINE):
        missing.append("video publish")

    if missing:
        version_str = ""
        try:
            ver_proc = subprocess.run(
                [cli_bin, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            version_str = (ver_proc.stdout or ver_proc.stderr or "").strip().splitlines()[0].strip()
        except Exception:
            version_str = ""

        if "comment" not in top_cmds and not re.search(r"^\s+comment\b", top_out, re.MULTILINE):
            missing.append("comment")

        ver_note = f" ({version_str})" if version_str else ""
        avail_vid = ", ".join(sorted(vid_cmds)) or "无"
        return (
            False,
            f"当前安装的 douyin-open-cli{ver_note} 为只读版本，缺少自动投稿所需子命令: {', '.join(missing)}"
            f"（当前 video 子命令仅支持: {avail_vid}）。\n"
            "   该版本不支持视频上传/投稿/评论，无法自动发布；请改用抖音创作者中心网页端手动上传成片、"
            "封面与 douyin_publish_info.txt 文案，或升级至支持 video upload / video publish 的版本。",
        )

    return True, ""


def archive_published_episode(slug: str, item_id: str = "") -> str | None:
    if str(WORKBENCH_DIR) not in sys.path:
        sys.path.insert(0, str(WORKBENCH_DIR))
    from services.storage import (  # noqa: E402
        PUBLISHED_ROOT,
        load_workspace_meta,
        resolve_out_dir,
        save_workspace_meta,
    )

    out_dir, _, _, _ = resolve_out_dir(slug)
    moved_to: str | None = None
    if out_dir.is_dir():
        PUBLISHED_ROOT.mkdir(parents=True, exist_ok=True)
        dest = PUBLISHED_ROOT / f"{slug}-已发布"
        if out_dir.resolve() != dest.resolve():
            if dest.exists():
                for item in out_dir.iterdir():
                    dst_item = dest / item.name
                    if dst_item.exists():
                        if dst_item.is_dir():
                            shutil.rmtree(dst_item)
                        else:
                            dst_item.unlink()
                    shutil.move(str(item), str(dst_item))
                shutil.rmtree(out_dir)
            else:
                shutil.move(str(out_dir), str(dest))
            moved_to = f"out/已发布/{dest.name}"

    ws_meta = load_workspace_meta()
    ep_meta = ws_meta.setdefault("episodes", {}).setdefault(slug, {})
    platforms = ep_meta.setdefault("platforms", {})
    dy = platforms.setdefault("douyin", {"published": False, "publishedAt": "", "url": ""})
    dy["published"] = True
    dy["publishedAt"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if item_id:
        dy["itemId"] = item_id
    save_workspace_meta(ws_meta)
    return moved_to


def main() -> int:
    parser = argparse.ArgumentParser(description="抖音投稿执行器（CLI 只读时自动回退至创作者中心 Playwright 网页端）")
    parser.add_argument("--slug", default="", help="剧集 slug")
    parser.add_argument("--video", default="", help="成片 MP4 绝对路径（省略时按 out/<slug> 自动定位）")
    parser.add_argument("--cover", default="", help="可选：自定义封面图片绝对路径")
    parser.add_argument("--title", default="", help="可选：作品标题（网页端 <=30 字）")
    parser.add_argument("--text", default="", help="完整投稿文案（标题 + 简介 + #话题 ）")
    parser.add_argument("--text-file", default="", help="从 UTF-8 文件读取投稿文案")
    parser.add_argument("--private-status", type=int, default=0, choices=[0, 1, 2], help="0=全部可见 1=仅自己可见 2=好友可见")
    parser.add_argument("--cover-tsp", type=float, default=None, help="未传自定义封面时的默认封面帧秒数")
    parser.add_argument("--comment", default="", help="可选：投稿成功后自动发送/提示复制的一级首评")
    parser.add_argument("--comment-file", default="", help="从 UTF-8 文件读取首评")
    parser.add_argument("--auto-archive", action="store_true", help="投稿成功后自动归档到 out/已发布/<slug>-已发布")
    parser.add_argument("--dry-run", action="store_true", help="仅做本地参数与鉴权预览，不执行远端上传投稿")
    parser.add_argument("--engine", default="auto", choices=["auto", "web", "cli"], help="投稿引擎：auto(默认，CLI只读时自动切网页端) / web / cli")
    parser.add_argument("--login-only", action="store_true", help="仅打开抖音创作者中心供扫码登录并缓存登录态")
    parser.add_argument("--auto-publish", action="store_true", help="网页端填完后自动点击发布（默认关闭，交由人工核对）")
    parser.add_argument("--no-wait", action="store_true", help="网页端填完后直接关闭浏览器退出")
    parser.add_argument("--profile-dir", default="", help="可选：自定义网页端浏览器持久化配置目录")
    args = parser.parse_args()

    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import douyin_web_publish as dwp

    profile_dir = Path(args.profile_dir).expanduser().resolve() if args.profile_dir.strip() else dwp.PROFILE_DIR

    if args.login_only:
        return dwp.run_web_publish(
            login_only=True,
            no_wait=args.no_wait,
            profile_dir=profile_dir,
        )

    if not args.slug and not args.video:
        print("❌ 请至少提供 --slug 或 --video 参数（或使用 --login-only 扫码登录）", flush=True)
        return 1

    auto_video, auto_cover, auto_info = dwp.resolve_slug_assets(args.slug) if args.slug else (None, None, None)
    video_path = Path(args.video).resolve() if args.video.strip() else auto_video
    if not video_path or not video_path.is_file():
        print(f"❌ 找不到视频文件: {video_path or args.video}", flush=True)
        return 1

    cover_path = Path(args.cover).resolve() if args.cover.strip() else auto_cover
    if cover_path and not cover_path.is_file():
        print(f"⚠️ 未找到自定义封面 {cover_path}，将跳过封面上传", flush=True)
        cover_path = None

    raw_text = args.text
    if args.text_file:
        raw_text = Path(args.text_file).read_text(encoding="utf-8")
    elif not raw_text and auto_info:
        raw_text = auto_info.read_text(encoding="utf-8")

    comment_text = args.comment
    if args.comment_file:
        comment_text = Path(args.comment_file).read_text(encoding="utf-8")
    comment_text = comment_text.strip()

    title_str, desc_str, parsed_comment = dwp.split_title_and_desc(
        raw_text,
        explicit_title=args.title,
        explicit_comment=comment_text,
    )
    comment_text = parsed_comment

    final_text = ensure_hashtag_spaces(raw_text)
    if not final_text.strip():
        print("❌ 投稿文案 text 不能为空", flush=True)
        return 1
    if len(final_text) > 1000:
        print(f"❌ 投稿文案长度为 {len(final_text)} 字，超出抖音 1000 字上限", flush=True)
        return 1

    # 决定执行引擎：web 直接走网页端；auto 探测 CLI 是否具备写能力，只读版自动回退网页端
    use_web = args.engine == "web"
    cli_bin = ""
    if not use_web:
        try:
            cli_bin = resolve_cli_bin()
            supported, support_err = _check_cli_publish_support(cli_bin)
        except FileNotFoundError as exc:
            supported, support_err = False, str(exc)

        if not supported:
            if args.engine == "cli":
                print("\n🔐 [1/4] 校验抖音 CLI 投稿能力与授权状态...", flush=True)
                print(f"❌ {support_err}", flush=True)
                return 1
            print("ℹ️ 检测到 douyin-open-cli 当前为只读版本（缺少 video upload/publish），已自动切换至「抖音创作者中心网页端 Playwright 半自动引擎」。", flush=True)
            use_web = True

    print(f"🔧 投稿引擎: {'抖音创作者中心网页端 (Playwright)' if use_web else cli_bin}", flush=True)
    print(f"📹 视频文件: {video_path.name} ({video_path.stat().st_size / (1024 * 1024):.1f} MB)", flush=True)
    print(f"🖼️ 自定义封面: {cover_path.name if cover_path else '不使用（沿用默认帧）'}", flush=True)
    vis_label = {0: "全部人可见", 1: "仅自己可见", 2: "好友可见"}[args.private_status]
    print(f"👁️ 可见范围: {vis_label} (private_status={args.private_status})", flush=True)
    hashtags_found = re.findall(r"#[^\s#]+ ", desc_str if use_web else final_text)
    print(f"🏷️ 已校验话题标签（每个标签后均带空格）: {''.join(hashtags_found) or '无'}", flush=True)

    if use_web:
        print(f"📌 作品标题 ({len(title_str)}/30 字): {title_str}", flush=True)
        print(f"📝 作品简介 ({len(desc_str)} 字):\n{desc_str}", flush=True)
        archive_cb = (lambda s: archive_published_episode(s)) if (args.auto_archive and args.slug) else None
        return dwp.run_web_publish(
            slug=args.slug,
            video_path=video_path,
            cover_path=cover_path,
            title=title_str,
            desc=desc_str,
            private_status=args.private_status,
            comment_text=comment_text,
            auto_publish=args.auto_publish,
            auto_archive=args.auto_archive,
            archive_fn=archive_cb,
            dry_run=args.dry_run,
            no_wait=args.no_wait,
            profile_dir=profile_dir,
        )

    print(f"📝 最终文案 ({len(final_text)} 字):\n{final_text}", flush=True)

    # Step 1: 校验 CLI 登录态（--dry-run 与真实投稿均执行）
    print("\n🔐 [1/4] 校验抖音 CLI 授权状态...", flush=True)
    rc, st_data, st_err = run_cli(cli_bin, ["auth", "status"], timeout=30)
    if rc != 0 or not st_data.get("ok"):
        print(f"❌ 授权状态查询失败: {_extract_error_msg(st_data, st_err)}", flush=True)
        return 1
    auth_info = st_data.get("data") or {}
    if not auth_info.get("logged_in"):
        print("❌ 当前尚未登录抖音 CLI，请先在工作台点击「扫码登录」完成抖音 App 扫码授权。", flush=True)
        return 1
    missing_scopes = auth_info.get("missing_scopes") or []
    if "video.create" in missing_scopes:
        print("❌ 当前授权缺少 video.create 权限，请重新扫码授权。", flush=True)
        return 1
    print(f"✅ 授权有效 (open_id: {auth_info.get('open_id', '已隐藏')})", flush=True)

    if args.dry_run:
        print("\n🧪 [Dry-Run] 本地校验通过，未向抖音发送真实上传/投稿请求。", flush=True)
        return 0

    # Step 2: 可选上传自定义封面
    image_id = ""
    if cover_path:
        print("\n🖼️ [2/4] 正在上传自定义封面 (video upload-image)...", flush=True)
        rc, img_res, img_err = run_cli(
            cli_bin, ["video", "upload-image", "--file", str(cover_path), "--yes"], timeout=180
        )
        if rc != 0 or not img_res.get("ok"):
            print(f"❌ 封面上传失败，已中止投稿: {_extract_error_msg(img_res, img_err)}", flush=True)
            return 1
        image_id = _find_key_recursive(img_res.get("data"), ("image_id",))
        if not image_id:
            print(f"❌ 封面上传未返回 image_id，已中止投稿。响应: {json.dumps(img_res, ensure_ascii=False)[:500]}", flush=True)
            return 1
        print(f"✅ 封面上传成功 (image_id={image_id})", flush=True)
    else:
        print("\n⏭️ [2/4] 跳过自定义封面上传", flush=True)

    # Step 3: 上传视频文件
    print("\n⬆️ [3/4] 正在上传本地视频到抖音 (video upload)...", flush=True)
    rc, up_res, up_err = run_cli(
        cli_bin, ["video", "upload", "--file", str(video_path), "--yes"], timeout=600
    )
    if rc != 0 or not up_res.get("ok"):
        print(f"❌ 视频上传失败: {_extract_error_msg(up_res, up_err)}", flush=True)
        return 1
    video_id = _find_key_recursive(up_res.get("data"), ("video_id",))
    if not video_id:
        print(f"❌ 视频上传未返回加密 video_id。响应: {json.dumps(up_res, ensure_ascii=False)[:500]}", flush=True)
        return 1
    print(f"✅ 视频上传成功 (加密 video_id={video_id[:28]}...)", flush=True)

    # Step 4: 提交投稿
    print("\n🚀 [4/4] 正在提交抖音投稿 (video publish)...", flush=True)
    payload: dict[str, Any] = {
        "video_id": video_id,
        "text": final_text,
        "private_status": args.private_status,
        "publish_way": 0,
    }
    if image_id:
        payload["custom_cover_image_url"] = image_id
    elif args.cover_tsp is not None:
        payload["cover_tsp"] = args.cover_tsp

    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump(payload, tf, ensure_ascii=False)
        payload_path = tf.name

    try:
        rc, pub_res, pub_err = run_cli(
            cli_bin, ["video", "publish", "--data", f"@{payload_path}", "--yes"], timeout=180
        )
    finally:
        if os.path.exists(payload_path):
            os.unlink(payload_path)

    if rc != 0 or not pub_res.get("ok"):
        print(f"❌ 投稿失败（已上传的 video_id={video_id}，请勿盲目重复上传）", flush=True)
        print(f"   错误详情: {_extract_error_msg(pub_res, pub_err)}", flush=True)
        return 1

    item_id = _find_key_recursive(pub_res.get("data"), ("item_id", "aweme_id"))
    print(f"🎉 运行成功，投稿已提交！{f' (item_id={item_id})' if item_id else ''}", flush=True)
    print("ℹ️ 提示：作品需等待抖音审核通过后才会公开可见。", flush=True)

    # 可选：自动发送互动首评
    if comment_text:
        if item_id:
            print("\n💬 正在提交互动首评 (comment create)...", flush=True)
            with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as cf:
                cf.write(comment_text)
                cpath = cf.name
            try:
                crc, cres, cerr = run_cli(
                    cli_bin,
                    ["comment", "create", "--video-id", item_id, "--text-file", cpath, "--yes"],
                    timeout=60,
                )
            finally:
                if os.path.exists(cpath):
                    os.unlink(cpath)
            if crc == 0 and cres.get("ok"):
                print(f"✅ 互动首评已提交：{comment_text}", flush=True)
            else:
                print(f"⚠️ 首评发送失败（视频可能仍在审核中，稍后可手动补发）：{_extract_error_msg(cres, cerr)}", flush=True)
        else:
            print("ℹ️ 本次投稿响应未返回 item_id，跳过自动首评（可在抖音审核后手动发送）。", flush=True)

    # 可选：自动归档目录
    if args.auto_archive:
        try:
            moved_to = archive_published_episode(args.slug, item_id=item_id)
            print(f"📦 已自动标记抖音已发布{f'并归档至 {moved_to}' if moved_to else ''}", flush=True)
        except Exception as exc:
            print(f"⚠️ 投稿成功，但自动归档目录时出错: {exc}", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
