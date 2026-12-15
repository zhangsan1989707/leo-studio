#!/usr/bin/env python3
"""
leo-studio 公众号图文与贴图全自动管线 (scripts/mp/pipeline.py)

与 scripts/pipeline.py (Remotion)、scripts/y2d/pipeline.py (海外复刻) 三足鼎立：
- check   : 静态红线质检（标题/字数/内部词泄漏/AI味/配图密度/北京日历防撞车）
- cover   : 合成 1800x766 (2.35:1) 居中 1:1 安全区真实实拍封面 + 766x766 裁切预览图
- build   : 将 article.md 渲染为现代极简风微信合规 HTML（零 ul/li、内联浅灰 th、表格代码块）+ 可选 DOCX / Obsidian 镜像
- push    : 幂等推送微信公众号草稿箱（自动查重、上传封面与正文图、写入阅读原文与评论开关、回写 workspace_meta.json）
- derive  : 双向一题多吃派生（episode -> article / article -> episode）
- migrate : 将旧草稿目录一次性迁入标准 articles/<slug>/ 结构
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import mimetypes
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ARTICLES_DIR = ROOT_DIR / "articles"
EPISODES_DIR = ROOT_DIR / "episodes"
OUT_ARTICLES_DIR = ROOT_DIR / "out" / "articles"
PUBLIC_DIR = ROOT_DIR / "public"
SHARED_ASSETS_DIR = PUBLIC_DIR / "shared"
MP_ENV_PATH = ROOT_DIR / "config" / "mp" / ".env"
LEGACY_ENV_PATH = Path("/Users/USER/Desktop/My-Vault/07-文章/草稿/.env")
META_FILE = EPISODES_DIR / "workspace_meta.json"

BJT_TZ = timezone(timedelta(hours=8))
PST_TZ = timezone(timedelta(hours=-8))

WIKI_HEADERS = {
    "User-Agent": "WeChatArticleBot/2.0 (https://commons.wikimedia.org; educational editorial use)"
}

FORBIDDEN_LEAK_PATTERNS = [
    (r"资料来源[：:]", "正文中包含「资料来源：」，请移至 sources.md"),
    (r"发布前核验", "正文中包含「发布前核验」内部备注"),
    (r"内部备注", "正文中包含「内部备注」"),
    (r"/Users/[A-Za-z0-9_.-]+/", "正文中泄漏本地绝对路径"),
    (r"\bTODO\b", "正文中残留 TODO 占位符"),
]

AI_FLAVOR_WORDS = [
    "综上所述",
    "值得注意的是",
    "本质上",
    "这意味着",
    "总而言之",
    "不言而喻",
    "不可否认",
    "显而易见",
    "归根结底",
]

DEFAULT_COLLECTION_BY_TRACK = {
    "bigtech_capital": "#AI与硅谷算力深度",
    "ai_tools_config": "#Claude Code 实战",
}


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        if not path.is_file():
            return env
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return env
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def resolve_mp_env() -> tuple[dict[str, str], Path | None]:
    if MP_ENV_PATH.is_file():
        return load_env_file(MP_ENV_PATH), MP_ENV_PATH
    try:
        if LEGACY_ENV_PATH.is_file():
            return load_env_file(LEGACY_ENV_PATH), LEGACY_ENV_PATH
    except PermissionError:
        pass
    return {}, None


def load_article_bundle(slug: str) -> tuple[Path, dict[str, Any], str]:
    art_dir = ARTICLES_DIR / slug
    meta_path = art_dir / "article.json"
    md_path = art_dir / "article.md"
    if not meta_path.is_file():
        raise FileNotFoundError(f"找不到文章配置: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    return art_dir, meta, md


def count_chinese_and_words(md: str) -> int:
    # 去掉 markdown 语法符号、图片链接与代码块围栏后统计阅读字数
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", md)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*", "", cleaned)
    cleaned = re.sub(r"[#>*`~|_\\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)
    return len(cleaned)


def extract_md_images(md: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", md)]


def resolve_image_path(art_dir: Path, rel_or_abs: str, topic_id: str = "") -> Path | None:
    if not rel_or_abs or rel_or_abs.startswith(("http://", "https://", "data:")):
        return None
    p = Path(rel_or_abs)
    if p.is_absolute() and p.is_file():
        return p
    cand = (art_dir / rel_or_abs).resolve()
    if cand.is_file():
        return cand
    cand2 = (art_dir / "assets" / rel_or_abs).resolve()
    if cand2.is_file():
        return cand2
    if topic_id:
        cand3 = (SHARED_ASSETS_DIR / topic_id / Path(rel_or_abs).name).resolve()
        if cand3.is_file():
            return cand3
    cand4 = (PUBLIC_DIR / rel_or_abs).resolve()
    if cand4.is_file():
        return cand4
    return None


def today_bjt_str() -> str:
    return datetime.now(BJT_TZ).strftime("%Y-%m-%d")


def _bjt_weekday_cn(date_str: str) -> str:
    try:
        wd = datetime.strptime(date_str, "%Y-%m-%d").weekday()
        return "周" + "一二三四五六日"[wd]
    except Exception:
        return ""


def collect_scheduled_dates(exclude_slug: str = "") -> dict[str, list[str]]:
    """收集所有文章的北京日历排期（YYYY-MM-DD -> [slugs]），用于单日防撞车检测。"""
    by_date: dict[str, list[str]] = {}
    if ARTICLES_DIR.is_dir():
        for aj in sorted(ARTICLES_DIR.glob("*/article.json")):
            s = aj.parent.name
            if s == exclude_slug:
                continue
            try:
                data = json.loads(aj.read_text(encoding="utf-8"))
                d = str(data.get("scheduleDateBjt") or "").strip()
                if d:
                    by_date.setdefault(d, []).append(s)
            except Exception:
                continue
    return by_date


def collect_pushed_dates(exclude_slug: str = "") -> dict[str, list[dict[str, str]]]:
    """从 workspace_meta.json 收集各北京自然日已推送草稿箱的记录，防止漏填 scheduleDateBjt 导致同日超发。"""
    by_date: dict[str, list[dict[str, str]]] = {}
    if not META_FILE.is_file():
        return by_date
    try:
        ws_meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        articles_map = ws_meta.get("articles") if isinstance(ws_meta, dict) else {}
        if not isinstance(articles_map, dict):
            return by_date
        for s, info in articles_map.items():
            if s == exclude_slug or not isinstance(info, dict):
                continue
            pushed_at = str(info.get("pushedAtBjt") or "").strip()
            m = re.match(r"(\d{4}-\d{2}-\d{2})", pushed_at)
            if m:
                by_date.setdefault(m.group(1), []).append(
                    {"slug": s, "title": str(info.get("pushedTitle") or s), "pushedAtBjt": pushed_at}
                )
    except Exception:
        pass
    return by_date


def validate_article(
    slug: str,
    meta: dict[str, Any] | None = None,
    md: str | None = None,
    art_dir: Path | None = None,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """
    静态红线质检，返回 (errors, warnings, stats)。
    可被 CLI 与工作台后端实时草稿预检直接复用。
    """
    if art_dir is None:
        art_dir = ARTICLES_DIR / slug
    if meta is None or md is None:
        art_dir, loaded_meta, loaded_md = load_article_bundle(slug)
        if meta is None:
            meta = loaded_meta
        if md is None:
            md = loaded_md

    errors: list[str] = []
    warnings: list[str] = []

    title = str(meta.get("title") or "").strip()
    kind = str(meta.get("kind") or "article").strip()
    tier = str(meta.get("tier") or "A").strip().upper()
    track = str(meta.get("track") or "bigtech_capital").strip()
    template = str(meta.get("template") or "modern_minimal").strip()
    sched_date = str(meta.get("scheduleDateBjt") or "").strip()
    topic_id = str(meta.get("topicId") or "").strip()
    has_real_person = bool(meta.get("hasRealPersonOrEvent", False))

    # 1. 标题红线
    if not title:
        errors.append("缺少文章标题 (title)")
    elif kind == "sticker_post":
        if len(title) > 20:
            errors.append(f"贴图/小绿书标题 {len(title)} 字，超出 20 字硬上限")
    else:
        if len(title) > 32:
            errors.append(f"文章标题 {len(title)} 字，超出微信 32 字硬上限")
        elif len(title) > 28:
            warnings.append(f"文章标题 {len(title)} 字，建议压缩至 28 字以内防信息流截断")

    # 2. 模板安全（禁用暗夜全局模板）
    if any(k in template.lower() for k in ("dark", "night", "暗黑", "暗夜")):
        errors.append(f"禁止使用全局深色暗夜模板 ({template})，请改用 modern_minimal")

    # 3. 正文字数与分级匹配
    word_count = count_chinese_and_words(md)
    if kind == "article":
        if word_count < 600:
            errors.append(f"正文字数过短（当前 {word_count} 字），无法满足流量主广告位与完读要求")
        elif tier == "A" and word_count < 2000:
            warnings.append(f"A 级深度文当前 {word_count} 字，建议 2500–4000 字以放满文中广告位")
        elif tier == "A" and word_count > 4500:
            warnings.append(f"A 级深度文当前 {word_count} 字，偏长，建议精简至 4000 字以内")
        elif tier == "B" and (word_count < 1200 or word_count > 3000):
            warnings.append(f"B 级搜索常青文当前 {word_count} 字，建议 1500–2500 字")

    # 4. 内部词/路径泄漏拦截
    for pat, msg in FORBIDDEN_LEAK_PATTERNS:
        if re.search(pat, md):
            errors.append(msg)

    # 5. 去 AI 味扫描
    ai_hits: dict[str, int] = {}
    for w in AI_FLAVOR_WORDS:
        c = md.count(w)
        if c > 0:
            ai_hits[w] = c
    total_ai_hits = sum(ai_hits.values())
    if total_ai_hits >= 5:
        hit_desc = "、".join(f"{k}×{v}" for k, v in ai_hits.items())
        warnings.append(f"AI 味高频词偏多（共 {total_ai_hits} 次：{hit_desc}），建议去 AI 味润色")
    elif total_ai_hits > 0:
        hit_desc = "、".join(f"{k}×{v}" for k, v in ai_hits.items())
        warnings.append(f"检测到少量 AI 味表达（{hit_desc}），可酌情口语化")

    # 6. 配图密度与文件存在性校验
    md_imgs = extract_md_images(md)
    missing_imgs: list[str] = []
    valid_imgs = 0
    for img_ref in md_imgs:
        if img_ref.startswith(("http://", "https://")):
            valid_imgs += 1
        else:
            p = resolve_image_path(art_dir, img_ref, topic_id=topic_id)
            if p is None:
                missing_imgs.append(img_ref)
            else:
                valid_imgs += 1
    if missing_imgs:
        errors.append(f"正文引用了缺失的本地图片：{', '.join(missing_imgs[:5])}")

    if kind == "article":
        min_imgs = 5 if has_real_person else (3 if tier in ("A", "B") else 1)
        if valid_imgs < min_imgs:
            msg = f"正文实景配图仅 {valid_imgs} 张（当前要求 ≥{min_imgs} 张）"
            if valid_imgs == 0:
                errors.append(msg)
            else:
                warnings.append(msg)

    # 7. 封面底图检查（支持 cover.bgUrl 自动拉取官方主视觉图）
    cover_cfg = meta.get("cover") if isinstance(meta.get("cover"), dict) else {}
    cover_bg = str(cover_cfg.get("bgImage") or "").strip()
    cover_bg_url = str(cover_cfg.get("bgUrl") or "").strip()
    out_cover = OUT_ARTICLES_DIR / slug / "cover_235x1.png"
    legacy_cover = art_dir / "cover.png"
    if not cover_bg and not cover_bg_url and not out_cover.is_file() and not legacy_cover.is_file():
        warnings.append("未配置封面底图 (cover.bgImage / cover.bgUrl)，且尚未生成封面图")
    elif cover_bg and not cover_bg_url and resolve_image_path(art_dir, cover_bg, topic_id=topic_id) is None:
        errors.append(f"封面底图不存在：{cover_bg}")

    # 8. 北京日历「一天只发一篇」防撞车硬校验（article.json 排期 + workspace_meta.json 推送记录双源核对）
    date_collisions: list[str] = []
    if not sched_date:
        warnings.append(
            "未填写北京排期日 (scheduleDateBjt)，推送时将默认按今日北京日校验「一天只发一篇」；建议明确填写 YYYY-MM-DD"
        )
    else:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", sched_date):
            errors.append(f"北京排期格式错误：{sched_date}（应为 YYYY-MM-DD）")
        else:
            all_sched = collect_scheduled_dates(exclude_slug=slug)
            if sched_date in all_sched:
                date_collisions = all_sched[sched_date]
                errors.append(
                    f"【一天只发一篇拦截】北京日历 {sched_date}({_bjt_weekday_cn(sched_date)}) 撞车！"
                    f"当日已排期：{', '.join(date_collisions)}（严禁同日发 ≥2 篇）"
                )
            pushed_map = collect_pushed_dates(exclude_slug=slug)
            if sched_date == today_bjt_str() and sched_date in pushed_map:
                pushed_others = [f"{x['slug']}({x['pushedAtBjt']})" for x in pushed_map[sched_date]]
                if not date_collisions:
                    date_collisions = [x["slug"] for x in pushed_map[sched_date]]
                errors.append(
                    f"【一天只发一篇拦截】今日({sched_date} BJT) 已推送过其他文章：{', '.join(pushed_others)}，"
                    "严禁同日发第 2 篇！若为提前备稿，请把 scheduleDateBjt 设为未来空闲日期"
                )

    # 9. 选题评分与 10x 爆款标题/收藏钩子提示
    score = meta.get("score")
    if isinstance(score, (int, float)) and score < 60:
        errors.append(f"选题评分 {score} 分低于 60 分门槛，不建议投入写作")
    if track == "ai_tools_config" and kind == "article":
        if "附" not in title and "配置" not in title and "清单" not in title and "速查" not in title:
            warnings.append("工具实测类文章建议标题末尾增加「（附配置）」或「（附速查表）」提升搜一搜与收藏率")
    elif track == "bigtech_capital" and kind == "article" and title:
        crisis_cues = ("！", "？", "比", "突发", "警报", "暴跌", "蒸发", "叫停", "重磅", "惊现", "突砍", "连夜", "紧急", "反超")
        if not any(c in title for c in crisis_cues):
            warnings.append("科技深度类标题偏平淡，建议采用「权威主体紧急动作 + 递进危机悬念」结构以拉升看一看推荐点击")

    # 10. 75% 位置清单/代码块检查（启发式）
    if kind == "article" and word_count >= 1200:
        tail_half = md[len(md) // 2 :]
        if "```" not in tail_half and "| ---" not in tail_half and "|---" not in tail_half and "清单" not in tail_half:
            warnings.append("正文后半段（75%位置）未检测到表格/代码块/速查清单，建议补一块「一屏可抄」收藏模块")

    stats = {
        "wordCount": word_count,
        "imageCount": valid_imgs,
        "missingImages": missing_imgs,
        "aiFlavorHits": total_ai_hits,
        "dateCollisions": date_collisions,
    }
    return errors, warnings, stats


def download_wiki_photos(art_dir: Path, photos: list[dict[str, Any]]) -> list[str]:
    """按 article.json 中的 photos[] 自动从 Wikimedia Commons 下载无版权实拍图。"""
    assets_dir = art_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[str] = []
    for item in photos:
        local_name = str(item.get("localName") or "").strip()
        wiki_file = str(item.get("wikiFile") or "").strip()
        if not local_name or not wiki_file:
            continue
        dst = assets_dir / local_name
        if dst.is_file() and dst.stat().st_size > 15_000:
            print(f"  [已有实拍图] {local_name}", flush=True)
            continue
        encoded = urllib.parse.quote(wiki_file, safe="(),'")
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=1400"
        print(f"  [下载无版权实拍图] {local_name} <- {wiki_file}", flush=True)
        req = urllib.request.Request(url, headers=WIKI_HEADERS)
        data = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = resp.read()
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                print(f"    重试 ({attempt + 1}/3): {exc}", flush=True)
                time.sleep(2 * (attempt + 1))
        assert data is not None
        dst.write_bytes(data)
        try:
            from PIL import Image

            im = Image.open(dst).convert("RGB")
            if im.width > 1400:
                im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            im.save(dst, "JPEG", quality=90, optimize=True)
        except Exception:
            pass
        downloaded.append(local_name)
    return downloaded


def _load_font(size: int, bold: bool = True, style: str = "sans"):
    from PIL import ImageFont

    if style == "news_heavy":
        ali = ROOT_DIR / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf"
        if ali.is_file():
            try:
                return ImageFont.truetype(str(ali), size)
            except Exception:
                pass
    elif style == "display":
        smiley = PUBLIC_DIR / "y2d" / "fonts" / "SmileySans-Oblique.ttf"
        if smiley.is_file():
            try:
                return ImageFont.truetype(str(smiley), size)
            except Exception:
                pass
    elif style == "serif":
        songti = "/System/Library/Fonts/Supplemental/Songti.ttc"
        if os.path.isfile(songti):
            try:
                return ImageFont.truetype(songti, size, index=0 if bold else 1)
            except Exception:
                pass

    candidates: list[tuple[str, int]] = (
        [
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),  # 冬青黑体简 W6（现代粗黑，优于旧 STHeiti）
            ("/System/Library/Fonts/PingFang.ttc", 0),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ]
        if bold
        else [
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),  # 冬青黑体简 W3
            ("/System/Library/Fonts/PingFang.ttc", 0),
            ("/System/Library/Fonts/STHeiti Light.ttc", 0),
        ]
    )
    for fp, idx in candidates:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(fp, size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _download_cover_url(url: str, dst: Path) -> Path | None:
    """自动下载官方发布主视觉图到本地 assets/（离线/沙盒时平滑回退）。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size > 15_000:
        return dst
    print(f"  [下载官方封面底图] {dst.name} <- {url}", flush=True)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        },
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            dst.write_bytes(data)
            return dst
        except Exception as exc:
            if attempt == 2:
                print(f"  ⚠️ 下载官方封面底图失败，将回退使用本地图: {exc}", flush=True)
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _fit_bold_font(draw: Any, text: str, max_width: int, start_size: int, min_size: int = 52):
    size = start_size
    while size >= min_size:
        fn = _load_font(size, bold=True)
        bbox = draw.textbbox((0, 0), text, font=fn, stroke_width=5)
        if (bbox[2] - bbox[0]) <= max_width:
            return fn
        size -= 4
    return _load_font(min_size, bold=True)


def generate_cover(slug: str) -> tuple[Path, Path]:
    """
    合成 1800x766 (2.35:1) 居中 1:1 安全区真实实拍/官方主视觉封面，并输出 766x766 1:1 裁切预览图。
    按文章类型自动区分视觉风格（model_review / bigtech_editorial / pitfall_guide），
    全部采用大字号 + 粗黑描边 + 强投影，确保微信 1:1 信息流小图 1 秒抓眼。
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    art_dir, meta, _ = load_article_bundle(slug)
    out_dir = OUT_ARTICLES_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    topic_id = str(meta.get("topicId") or "").strip()

    photos = meta.get("photos") or []
    if isinstance(photos, list) and photos:
        download_wiki_photos(art_dir, photos)

    cfg = meta.get("cover") if isinstance(meta.get("cover"), dict) else {}
    track = str(meta.get("track") or "bigtech_capital").strip()
    style = str(cfg.get("style") or ("model_review" if track == "ai_tools_config" else "bigtech_editorial")).strip()
    W, H = 1800, 766

    # 1. 定位背景图（优先支持 cover.bgUrl 自动拉取官方主视觉图）
    bg_ref = str(cfg.get("bgImage") or "").strip()
    bg_url = str(cfg.get("bgUrl") or "").strip()
    bg_path = resolve_image_path(art_dir, bg_ref, topic_id=topic_id) if bg_ref else None
    if bg_path is None and bg_url:
        target_rel = bg_ref if bg_ref else "assets/official-cover-bg.png"
        target_dst = (art_dir / target_rel).resolve()
        bg_path = _download_cover_url(bg_url, target_dst)

    if bg_path is None:
        assets_dir = art_dir / "assets"
        if assets_dir.is_dir():
            imgs = sorted(
                [p for p in assets_dir.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
            )
            if imgs:
                bg_path = imgs[0]

    # 按风格决定底图构图：
    # - ai_tools_config / model_review 默认「方案一：满版 2.35:1 极简蓝白峰会风」(canva_minimal_blue_white)
    # - bigtech_capital / 新闻线默认「V2 路透/财新权威快讯风」(reuters_editorial)：全幅实拍 + 左侧深石板渐变 + 阿里巴巴普惠体 Heavy
    layout = str(cfg.get("layout") or "").strip()
    if not layout:
        layout = "canva_minimal_blue_white" if style == "model_review" else "reuters_editorial"

    if layout in ("reuters_editorial", "news_red_gold_headline"):
        from PIL import ImageOps

        fg_ref = str(cfg.get("fgImage") or "").strip()
        fg_path = resolve_image_path(art_dir, fg_ref, topic_id=topic_id) if fg_ref else None
        hero_path = fg_path or bg_path
        focus_x = float(cfg.get("focusX") if cfg.get("focusX") is not None else 0.65)
        focus_y = float(cfg.get("focusY") if cfg.get("focusY") is not None else 0.45)

        if hero_path is not None:
            raw_hero = Image.open(hero_path).convert("RGB")
            bg_v2 = ImageOps.fit(raw_hero, (W, H), method=Image.Resampling.LANCZOS, centering=(focus_x, focus_y))
            bg_v2 = ImageEnhance.Contrast(bg_v2).enhance(1.08)
            bg_v2 = ImageEnhance.Brightness(bg_v2).enhance(0.92)
        else:
            bg_v2 = Image.new("RGB", (W, H), (14, 18, 28))

        c_v2 = bg_v2.convert("RGBA")
        ov_v2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od_v2 = ImageDraw.Draw(ov_v2)
        for x in range(0, 1220):
            t = 1 - x / 1220
            od_v2.line([(x, 0), (x, H)], fill=(12, 16, 24, int(242 * (t ** 1.25))))
        od_v2.rectangle([0, 0, 420, 10], fill=(239, 68, 68, 255))
        c_v2 = Image.alpha_composite(c_v2, ov_v2).convert("RGB")
        d2 = ImageDraw.Draw(c_v2)

        title = str(meta.get("title") or slug).strip()
        h1 = str(cfg.get("h1") or title[:10]).strip()
        h2 = str(cfg.get("h2") or title[10:20]).strip()
        sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()
        badge = str(cfg.get("badge") or "突发深度 · 科技前线").strip()
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FBBF24")
        brand = str(cfg.get("brand") or "BREAKING DEPTH  ·  我用AI做事 · 深度观察").strip()

        def _fit_news_heavy(txt: str, max_w: int, start_sz: int, min_sz: int = 56):
            sz = start_sz
            while sz >= min_sz:
                fn = _load_font(sz, bold=True, style="news_heavy")
                bb = d2.textbbox((0, 0), txt, font=fn)
                if (bb[2] - bb[0]) <= max_w:
                    return fn
                sz -= 4
            return _load_font(min_sz, bold=True, style="news_heavy")

        f_kicker = _load_font(26, bold=True, style="news_heavy")
        d2.rectangle([88, 98, 100, 134], fill="#EF4444")
        d2.text((116, 98), badge[:22], font=f_kicker, fill="#FCA5A5")

        fh1 = _fit_news_heavy(h1[:14], 960, 102)
        d2.text((91, 190), h1[:14], font=fh1, fill="#000000")
        d2.text((88, 186), h1[:14], font=fh1, fill=h1_col)
        if h2:
            fh2 = _fit_news_heavy(h2[:14], 960, 114)
            d2.text((91, 330), h2[:14], font=fh2, fill="#000000")
            d2.text((88, 326), h2[:14], font=fh2, fill=h2_col)

        d2.rectangle([88, 490, 220, 496], fill="#EF4444")
        if sub:
            f_sub = _load_font(34, bold=True, style="sans")
            d2.text((88, 524), sub[:26], font=f_sub, fill="#E2E8F0")
        if brand:
            f_brand = _load_font(23, bold=False, style="sans")
            d2.text((88, 668), brand[:34], font=f_brand, fill="#94A3B8")

        cover_full = out_dir / "cover_235x1.png"
        c_v2.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c_v2.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/reuters_editorial): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 裁切预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if layout == "canva_minimal_blue_white":
        # 方案一（标准模板）：极简蓝白峰会风（满版 1800×766，得意黑 + 冬青黑体 W6）
        def _grad_h(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]):
            g = Image.new("RGB", (w, h))
            px = g.load()
            for yy in range(h):
                for xx in range(w):
                    t = xx / max(1, w - 1)
                    px[xx, yy] = (
                        int(c1[0] + (c2[0] - c1[0]) * t),
                        int(c1[1] + (c2[1] - c1[1]) * t),
                        int(c1[2] + (c2[2] - c1[2]) * t),
                    )
            return g

        def _pill(dr, x: int, y: int, text: str, fn, bg_col, fg_col, pad_x: int = 26, pad_y: int = 12):
            bb = dr.textbbox((0, 0), text, font=fn)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            rw, rh = tw + pad_x * 2, th + pad_y * 2
            dr.rounded_rectangle([x, y, x + rw, y + rh], radius=rh // 2, fill=bg_col)
            dr.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=fn, fill=fg_col)
            return rw, rh

        c1_img = _grad_h(W, H, (244, 248, 255), (222, 236, 255)).convert("RGBA")
        ov1 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od1 = ImageDraw.Draw(ov1)
        od1.ellipse([-140, 480, 380, 1000], fill=(37, 99, 235, 16))
        od1.ellipse([680, -160, 1180, 340], fill=(59, 130, 246, 18))
        for gx in range(72, 260, 22):
            for gy in range(48, 120, 22):
                od1.ellipse([gx, gy, gx + 4, gy + 4], fill=(37, 99, 235, 45))
        c1_img = Image.alpha_composite(c1_img, ov1)

        if bg_path is not None:
            raw_h = Image.open(bg_path).convert("RGB")
            hw, hh = raw_h.size
            tw, th = 700, 626
            zoom = float(cfg.get("bgScale") or 1.22)
            cw = int(hw / zoom)
            ch = int(cw * th / tw)
            if ch > hh:
                ch = hh
                cw = int(ch * tw / th)
            x0 = max(0, min(hw - cw, int(hw * 0.48 - cw / 2)))
            y0 = max(0, min(hh - ch, int(hh * 0.50 - ch / 2)))
            hero_fit = raw_h.crop((x0, y0, x0 + cw, y0 + ch)).resize((tw, th), Image.Resampling.LANCZOS)

            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle([1030, 90, 1030 + tw, 90 + th], radius=32, fill=(10, 22, 55, 75))
            sh = sh.filter(ImageFilter.GaussianBlur(30))
            c1_img = Image.alpha_composite(c1_img, sh)

            mk = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(mk).rounded_rectangle([0, 0, tw, th], radius=32, fill=255)
            card = hero_fit.convert("RGBA")
            card.putalpha(mk)
            c1_img.paste(card, (1030, 70), card)
            ImageDraw.Draw(c1_img).rounded_rectangle([1030, 70, 1030 + tw, 70 + th], radius=32, outline=(255, 255, 255, 230), width=6)

        d1 = ImageDraw.Draw(c1_img)
        title = str(meta.get("title") or slug).strip()
        h1 = str(cfg.get("h1") or title[:14]).strip()
        h2 = str(cfg.get("h2") or title[14:22]).strip()
        sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()
        badge = str(cfg.get("badge") or "AI 深度实测").strip()
        cta = str(cfg.get("cta") or "附实战提示词清单  →").strip()
        brand = str(cfg.get("brand") or "我用AI做事 · 2026实测报告").strip()

        _pill(d1, 88, 106, badge[:18], _load_font(26, bold=True, style="sans"), (219, 234, 254), (29, 78, 216), pad_x=24, pad_y=11)

        def _fit_display(txt: str, max_w: int, start_sz: int, min_sz: int = 64):
            sz = start_sz
            while sz >= min_sz:
                fn = _load_font(sz, bold=True, style="display")
                bb = d1.textbbox((0, 0), txt, font=fn)
                if (bb[2] - bb[0]) <= max_w:
                    return fn
                sz -= 4
            return _load_font(min_sz, bold=True, style="display")

        d1.text((88, 178), h1[:16], font=_fit_display(h1[:16], 900, 112), fill=(15, 23, 42))
        if h2:
            d1.text((88, 318), h2[:12], font=_fit_display(h2[:12], 900, 124), fill=(29, 78, 216))

        d1.rounded_rectangle([88, 480, 198, 490], radius=5, fill=(37, 99, 235))
        if sub:
            d1.text((88, 514), sub[:26], font=_load_font(36, bold=True, style="sans"), fill=(51, 65, 85))
        if cta:
            _pill(d1, 88, 594, cta[:22], _load_font(28, bold=True, style="sans"), (29, 78, 216), (255, 255, 255), pad_x=30, pad_y=15)
        if brand:
            d1.text((88, 696), brand[:26], font=_load_font(22, bold=False, style="sans"), fill=(100, 116, 139))

        cover_full = out_dir / "cover_235x1.png"
        c1_rgb = c1_img.convert("RGB")
        c1_rgb.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c1_rgb.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 裁切预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if bg_path is not None:
        raw_bg = Image.open(bg_path).convert("RGB")
        # 自动检测浅色官方发布图（平均亮度 > 165 且未手动指定 layout）
        if not layout and style == "model_review":
            small = raw_bg.resize((64, 36)).convert("L")
            pixels = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
            avg_luma = sum(pixels) / len(pixels)
            if avg_luma > 165:
                layout = "official_showcase"

        if layout == "official_showcase":
            # 保持官方图高亮度与原色彩，按宽度适配并上移构图，让官方主标题/Logo完整露在上半区
            scale_factor = float(cfg.get("bgScale") or 1.0)
            sc = max(W / raw_bg.width, H / raw_bg.height) * scale_factor
            rw, rh = max(W, int(raw_bg.width * sc)), max(H, int(raw_bg.height * sc))
            resized = raw_bg.resize((rw, rh), Image.Resampling.LANCZOS)
            crop_x = (rw - W) // 2
            offset_y_px = int(cfg.get("bgOffsetY") or 0)
            crop_y = max(0, min(rh - H, int((rh - H) * 0.90) + offset_y_px))
            bg = resized.crop((crop_x, crop_y, crop_x + W, crop_y + H))
        else:
            sc = max(W / raw_bg.width, H / raw_bg.height)
            bg = raw_bg.resize((int(raw_bg.width * sc), int(raw_bg.height * sc)), Image.Resampling.LANCZOS)
            bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width + W) // 2, (bg.height + H) // 2))
            if style == "model_review":
                bg = ImageEnhance.Contrast(ImageEnhance.Brightness(bg).enhance(0.66)).enhance(1.08)
            else:
                bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=2))).enhance(0.42)
    else:
        bg = Image.new("RGB", (W, H), (14, 18, 28))

    canvas = bg.convert("RGBA")

    # 2. 前景人物/主体实拍（仅配置了 fgImage 且非 official_showcase 时叠加）
    fg_ref = str(cfg.get("fgImage") or "").strip()
    fg_path = resolve_image_path(art_dir, fg_ref, topic_id=topic_id) if fg_ref else None
    if fg_path is not None and layout != "official_showcase":
        fg = Image.open(fg_path).convert("RGB")
        fw, fh = fg.size
        fg = fg.crop((0, 0, fw, int(fh * 0.88)))
        tw = int(fg.width * (H / fg.height))
        fg = fg.resize((tw, H), Image.Resampling.LANCZOS)
        mask = Image.new("L", (tw, H), 255)
        md = ImageDraw.Draw(mask)
        fl, fr = max(1, int(tw * 0.34)), max(1, int(tw * 0.25))
        for x in range(fl):
            md.line([(x, 0), (x, H)], fill=int(255 * (x / fl) ** 1.4))
        for x in range(tw - fr, tw):
            md.line([(x, 0), (x, H)], fill=int(255 * ((tw - x) / fr) ** 1.4))
        canvas.paste(fg.convert("RGBA"), (860, 0), mask)

    title = str(meta.get("title") or slug).strip()
    h1 = str(cfg.get("h1") or title[:8]).strip()
    h2 = str(cfg.get("h2") or title[8:16]).strip()
    sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()

    if layout == "tech_blue_card":
        # 方案 D：科技蓝渐变卡片风（少数派 / 谷歌发布风：深蓝科技渐变 + 上方官方主视觉白卡 + 亮青胶囊标签 + 纯白/天蓝超大字）
        from PIL import ImageOps

        c_d = Image.new("RGB", (W, H), (15, 23, 42))
        dd_bg = ImageDraw.Draw(c_d)
        for y in range(H):
            r = y / H
            col = (int(18 - 8 * r), int(52 - 34 * r), int(120 - 88 * r))
            dd_bg.line([(0, y), (W, y)], fill=col)

        if bg_path is not None:
            raw_hero = Image.open(bg_path).convert("RGB")
            rw, rh = raw_hero.size
            # 截取官方主视觉中段（含官方主标题与核心功能卡片）
            top_crop = raw_hero.crop((int(rw * 0.07), int(rh * 0.18), int(rw * 0.93), int(rh * 0.78)))
            top_fit = ImageOps.fit(top_crop, (710, 290), method=Image.Resampling.LANCZOS).convert("RGBA")
            mask = Image.new("L", (710, 290), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 710, 290], radius=22, fill=255)
            dd = ImageDraw.Draw(c_d)
            dd.rounded_rectangle([541, 34, 1259, 332], radius=26, fill="#FFFFFF", outline="#60A5FA", width=3)
            c_d.paste(top_fit, (545, 38), mask)
        else:
            dd = ImageDraw.Draw(c_d)

        badge_left = str(cfg.get("badge") or "像素级深度实测").strip()
        badge_right = str(cfg.get("badgeRight") or "含6套可抄模板").strip()
        f_b1 = _load_font(24, bold=True)
        f_b2 = _load_font(23, bold=True)
        tb1 = dd.textbbox((0, 0), badge_left[:14], font=f_b1)
        w1 = (tb1[2] - tb1[0]) + 44
        dd.rounded_rectangle([545, 358, 545 + w1, 404], radius=23, fill="#22D3EE")
        dd.text((567, 368), badge_left[:14], font=f_b1, fill="#0F172A")
        if badge_right:
            x2 = 545 + w1 + 16
            tb2 = dd.textbbox((0, 0), badge_right[:14], font=f_b2)
            w2 = (tb2[2] - tb2[0]) + 44
            if x2 + w2 <= 1258:
                dd.rounded_rectangle([x2, 358, x2 + w2, 404], radius=23, fill="#1E3A8A", outline="#60A5FA", width=2)
                dd.text((x2 + 22, 368), badge_right[:14], font=f_b2, fill="#E0F2FE")

        fh1 = _fit_bold_font(dd, h1[:11], 708, 90)
        dd.text((545, 426), h1[:11], font=fh1, fill=str(cfg.get("h1Color") or "#FFFFFF"))
        if h2:
            fh2 = _fit_bold_font(dd, h2[:11], 708, 90)
            dd.text((545, 534), h2[:11], font=fh2, fill=str(cfg.get("h2Color") or "#38BDF8"))
        if sub:
            fsub = _load_font(25, bold=True)
            dd.text((548, 662), sub[:28], font=fsub, fill="#CBD5E1")

        cover_full = out_dir / "cover_235x1.png"
        c_d.save(cover_full, "PNG")
        left = (W - H) // 2
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        c_d.crop((left, 0, left + H, H)).save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    if layout == "official_showcase":
        # 上半区 100% 保持官方原图清透明亮，下半区居中 1:1 安全区内绘制深色高对比标题卡片（留足呼吸间距，绝不遮挡官方 Logo）
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for y in range(int(H * 0.58), H):
            ratio = (y - int(H * 0.58)) / (H - int(H * 0.58))
            od.line([(0, y), (W, y)], fill=(10, 15, 28, int(125 * (ratio ** 1.3))))
        card_box = [536, 412, 1264, 738]
        od.rounded_rectangle([card_box[0] + 6, card_box[1] + 8, card_box[2] + 6, card_box[3] + 8], radius=24, fill=(0, 0, 0, 110))
        od.rounded_rectangle(card_box, radius=24, fill=(11, 18, 32, 242), outline=(255, 230, 0, 255), width=4)
        canvas = Image.alpha_composite(canvas, ov).convert("RGB")
        d = ImageDraw.Draw(canvas)

        badge = str(cfg.get("badge") or "深度实测 · 附防重绘清单").strip()
        badge_bg = str(cfg.get("badgeBg") or "#FFE600")
        badge_fg = str(cfg.get("badgeFg") or "#111827")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = str(cfg.get("accentColor") or "#FFE600")

        # 骑跨卡片顶边的荧光黄实心标签（与上方官方 Logo 留足呼吸间距）
        ftag = _load_font(25, bold=True)
        tb = d.textbbox((0, 0), badge[:20], font=ftag)
        tw_badge = (tb[2] - tb[0]) + 42
        d.rounded_rectangle([562, 386, min(1238, 562 + tw_badge), 434], radius=24, fill=badge_bg, outline="#0B1220", width=3)
        d.text((583, 397), badge[:20], font=ftag, fill=badge_fg)

        # 左侧竖向荧光黄强调条
        d.rounded_rectangle([562, 454, 574, 646], radius=6, fill=accent_col)

        text_x = 594
        max_text_w = 648
        fh1 = _fit_bold_font(d, h1[:11], max_text_w, 84)
        d.text((text_x, 450), h1[:11], font=fh1, fill=h1_col)
        if h2:
            fh2 = _fit_bold_font(d, h2[:11], max_text_w, 84)
            d.text((text_x, 550), h2[:11], font=fh2, fill=h2_col)
        if sub:
            fsub = _load_font(25, bold=True)
            d.text((564, 676), sub[:26], font=fsub, fill="#CBD5E1")

        cover_full = out_dir / "cover_235x1.png"
        canvas.save(cover_full, "PNG")
        left = (W - H) // 2
        crop_1x1 = canvas.crop((left, 0, left + H, H))
        cover_1x1 = out_dir / "cover_1x1_preview.png"
        crop_1x1.save(cover_1x1, "PNG")
        print(f"✅ 已生成 2.35:1 封面 ({style}/{layout}): {cover_full}", flush=True)
        print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
        return cover_full, cover_1x1

    # 3. 局部暗角渐变（只压文字区域，保证官方主视觉清晰透出且文字超高对比度）
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(int(H * 0.36), H):
        ratio = (y - int(H * 0.36)) / (H - int(H * 0.36))
        alpha = int((225 if style == "model_review" else 210) * (ratio ** 1.25))
        od.line([(0, y), (W, y)], fill=(8, 12, 20, alpha))
    for y in range(0, 175):
        alpha = int(140 * (1 - y / 175))
        od.line([(0, y), (W, y)], fill=(8, 12, 20, alpha))
    if style != "model_review":
        for x in range(0, 980):
            od.line([(x, 0), (x, H)], fill=(10, 14, 22, int(145 * (1 - x / 980))))
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")

    d = ImageDraw.Draw(canvas)
    title = str(meta.get("title") or slug).strip()
    h1 = str(cfg.get("h1") or title[:8]).strip()
    h2 = str(cfg.get("h2") or title[8:16]).strip()
    sub = str(cfg.get("sub") or str(meta.get("digest") or "")[:24]).strip()

    # 4. 分类型配色与醒目排版系统（所有核心文字严格锁死在 1:1 安全区 x: 540..1260 内）
    if style == "model_review":
        badge = str(cfg.get("badge") or "官方实测 · AI 新模型").strip()
        badge_bg = str(cfg.get("badgeBg") or "#FFE600")
        badge_border = str(cfg.get("badgeBorder") or "#FEF08A")
        badge_fg = str(cfg.get("badgeFg") or "#111827")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = str(cfg.get("accentColor") or "#FFE600")
        sub_bg = "#090D16"
        sub_border = "#FFE600"
        stroke_w = 6
        start_sz = 84
    elif style == "pitfall_guide":
        badge = str(cfg.get("badge") or "硬核避坑 · 实测清单").strip()
        badge_bg = str(cfg.get("badgeBg") or "#EF4444")
        badge_border = str(cfg.get("badgeBorder") or "#FCA5A5")
        badge_fg = str(cfg.get("badgeFg") or "#FFFFFF")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = "#EF4444"
        sub_bg = "#18090B"
        sub_border = "#F87171"
        stroke_w = 6
        start_sz = 82
    else:
        badge = str(cfg.get("badge") or "AI 算力深度").strip()
        badge_bg = str(cfg.get("badgeBg") or "#0C4A6E")
        badge_border = str(cfg.get("badgeBorder") or "#38BDF8")
        badge_fg = str(cfg.get("badgeFg") or "#E0F2FE")
        h1_col = str(cfg.get("h1Color") or "#FFFFFF")
        h2_col = str(cfg.get("h2Color") or "#FFE600")
        accent_col = "#38BDF8"
        sub_bg = "#0F172A"
        sub_border = badge_border
        stroke_w = 5
        start_sz = 78

    ftag = _load_font(28, bold=True)
    fsub = _load_font(26, bold=True)

    # 顶部高对比胶囊标签（自适应宽度）
    tb = d.textbbox((0, 0), badge[:20], font=ftag)
    tw_badge = (tb[2] - tb[0]) + 46
    d.rounded_rectangle([545, 58, min(1255, 545 + tw_badge), 114], radius=28, fill=badge_bg, outline=badge_border, width=3)
    d.text((568, 71), badge[:20], font=ftag, fill=badge_fg)

    # 左侧醒目竖向强调色条（拉升视觉聚焦感）
    d.rounded_rectangle([545, 368, 557, 566], radius=6, fill=accent_col)

    def draw_bold_headline(xy: tuple[int, int], txt: str, fn: Any, col: str) -> None:
        # 双层投影 + 粗黑描边，保证复杂官方底图上依然一秒看清
        d.text((xy[0] + 5, xy[1] + 6), txt, font=fn, fill="#000000", stroke_width=stroke_w, stroke_fill="#000000")
        d.text(xy, txt, font=fn, fill=col, stroke_width=stroke_w, stroke_fill="#000000")

    text_x = 576
    max_text_w = 678  # 576 + 678 = 1254，严格留在 1:1 安全区 x: 517..1283 内
    fh1 = _fit_bold_font(d, h1[:11], max_text_w, start_sz)
    draw_bold_headline((text_x, 366), h1[:11], fh1, h1_col)
    if h2:
        fh2 = _fit_bold_font(d, h2[:11], max_text_w, start_sz)
        draw_bold_headline((text_x, 472), h2[:11], fh2, h2_col)
    if sub:
        d.rounded_rectangle([545, 606, 1255, 676], radius=16, fill=sub_bg, outline=sub_border, width=3)
        d.text((574, 626), sub[:26], font=fsub, fill="#FFFFFF")

    cover_full = out_dir / "cover_235x1.png"
    canvas.save(cover_full, "PNG")

    # 裁切正中间 1:1 安全区预览图 (766x766)
    left = (W - H) // 2
    crop_1x1 = canvas.crop((left, 0, left + H, H))
    cover_1x1 = out_dir / "cover_1x1_preview.png"
    crop_1x1.save(cover_1x1, "PNG")

    print(f"✅ 已生成 2.35:1 封面 ({style}): {cover_full}", flush=True)
    print(f"✅ 已生成 1:1 安全区预览: {cover_1x1}", flush=True)
    return cover_full, cover_1x1


# ---------- 现代极简风 Markdown -> 微信合规 HTML 渲染器 ----------

def _render_inline_md(text: str) -> str:
    escaped = html_lib.escape(text)
    # inline code
    escaped = re.sub(
        r"`([^`]+)`",
        r'<code style="background-color:#f3f4f6;color:#111827;padding:2px 6px;border-radius:4px;font-family:Menlo,Consolas,monospace;font-size:13px;">\1</code>',
        escaped,
    )
    # bold
    escaped = re.sub(r"\*\*([^*]+)\*\*", r'<strong style="color:#111827;font-weight:700;">\1</strong>', escaped)
    # italic
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    # links -> 微信正文外链不可点击，保留锚文本与浅灰域名提示
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<span style="color:#1d4ed8;border-bottom:1px solid #bfdbfe;">\1</span>',
        escaped,
    )
    return escaped


def render_wechat_html(md: str, meta: dict[str, Any]) -> str:
    """
    将 Markdown 转为微信「现代极简风」合规 HTML：
    - 白底 #ffffff + 深炭灰 #2c2c2c + 舒适行距 1.85
    - 零 <ul>/<ol>/<li>（列表自动转为卡片式段落防微信拆乱）
    - 所有 <th> 内联浅灰底 #f3f4f6 + 深黑字 #111827
    - 代码块使用浅灰细边框 <table> 卡片
    """
    lines = md.splitlines()
    blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 跳过顶层 H1（微信后台独立填写标题，正文不重复）
        if stripped.startswith("# ") and not stripped.startswith("## "):
            i += 1
            continue

        # 围栏代码块 -> 浅灰细边框 <table> 卡片（用 <br/> 与 &nbsp; 防止微信剥离 white-space:pre-wrap 导致换行坍缩）
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            rendered_lines: list[str] = []
            for cl in code_lines:
                esc = html_lib.escape(cl)
                m_lead = re.match(r"^( +)", esc)
                if m_lead:
                    esc = "&nbsp;" * len(m_lead.group(1)) + esc[len(m_lead.group(1)) :]
                rendered_lines.append(esc)
            code_html = "<br/>".join(rendered_lines)
            is_prose_box = lang.lower() in ("text", "prompt", "txt") or bool(re.search(r"[\u4e00-\u9fff]", lang))
            body_font = (
                "-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif"
                if is_prose_box
                else "Menlo,Consolas,monospace"
            )
            header_html = (
                f'<tr><td style="background-color:#f3f4f6;color:#374151;font-size:12px;font-weight:700;padding:7px 12px;'
                f'border-bottom:1px solid #e5e7eb;font-family:{body_font};">{html_lib.escape(lang or "code")}</td></tr>'
            )
            blocks.append(
                f'<table style="width:100%;border-collapse:collapse;margin:14px 0;background-color:#f9fafb;'
                f'border:1px solid #e5e7eb;border-radius:6px;">{header_html}'
                f'<tr><td style="padding:12px 14px;font-family:{body_font};font-size:14px;'
                f'line-height:1.75;color:#1f2937;word-break:break-word;">{code_html}</td></tr></table>'
            )
            continue

        # 标题 H2 / H3
        if stripped.startswith("## "):
            h_text = _render_inline_md(stripped[3:].strip())
            blocks.append(
                f'<h2 style="font-size:19px;font-weight:700;color:#111827;margin:28px 0 14px;'
                f'padding-left:10px;border-left:3px solid #111827;line-height:1.4;">{h_text}</h2>'
            )
            i += 1
            continue
        if stripped.startswith("### "):
            h_text = _render_inline_md(stripped[4:].strip())
            blocks.append(
                f'<h3 style="font-size:16px;font-weight:700;color:#1f2937;margin:20px 0 10px;line-height:1.45;">{h_text}</h3>'
            )
            i += 1
            continue

        # 水平分隔线 -> 克制细线
        if re.fullmatch(r"[-*_]{3,}", stripped):
            blocks.append('<section style="border-top:1px solid #e5e7eb;margin:24px 0;"></section>')
            i += 1
            continue

        # 图片 ![alt](src)
        m_img = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
        if m_img:
            alt, src = m_img.group(1).strip(), m_img.group(2).strip()
            cap_html = (
                f'<p style="font-size:12px;color:#6b7280;text-align:center;margin:6px 0 0;">{html_lib.escape(alt)}</p>'
                if alt
                else ""
            )
            blocks.append(
                f'<section style="margin:18px 0;text-align:center;">'
                f'<img src="{html_lib.escape(src)}" alt="{html_lib.escape(alt)}" '
                f'style="max-width:100%;height:auto;border-radius:6px;display:block;margin:0 auto;" />'
                f"{cap_html}</section>"
            )
            i += 1
            continue

        # 引用块 >
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            q_html = "<br/>".join(_render_inline_md(x) for x in q_lines if x)
            blocks.append(
                f'<section style="margin:16px 0;padding:12px 14px;background-color:#f9fafb;'
                f'border-left:3px solid #9ca3af;color:#4b5563;font-size:14px;line-height:1.75;">{q_html}</section>'
            )
            continue

        # Markdown 表格
        if "|" in stripped and i + 1 < n and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            body_rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip():
                body_rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            ths = "".join(
                f'<th style="background-color:#f3f4f6;color:#111827;font-weight:700;text-align:left;'
                f'padding:8px 10px;border:1px solid #e5e7eb;font-size:13px;">{_render_inline_md(c)}</th>'
                for c in header_cells
            )
            trs = []
            for r_idx, row in enumerate(body_rows):
                bg = "#ffffff" if r_idx % 2 == 0 else "#f9fafb"
                tds = "".join(
                    f'<td style="background-color:{bg};color:#2c2c2c;padding:8px 10px;'
                    f'border:1px solid #e5e7eb;font-size:13px;line-height:1.6;">{_render_inline_md(c)}</td>'
                    for c in row
                )
                trs.append(f"<tr>{tds}</tr>")
            blocks.append(
                f'<table style="width:100%;border-collapse:collapse;margin:18px 0;">'
                f"<thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"
            )
            continue

        # 列表项（严禁输出 ul/li，统一转为卡片式段落）
        m_ul = re.match(r"^[-*+]\s+(.+)$", stripped)
        m_ol = re.match(r"^(\d+)[.、]\s+(.+)$", stripped)
        if m_ul or m_ol:
            item_htmls: list[str] = []
            while i < n:
                s = lines[i].strip()
                mu = re.match(r"^[-*+]\s+(.+)$", s)
                mo = re.match(r"^(\d+)[.、]\s+(.+)$", s)
                if mu:
                    item_htmls.append(
                        f'<p style="margin:6px 0;padding-left:2px;font-size:15px;line-height:1.8;color:#2c2c2c;">'
                        f'<span style="color:#111827;font-weight:700;margin-right:6px;">▪</span>{_render_inline_md(mu.group(1))}</p>'
                    )
                    i += 1
                elif mo:
                    item_htmls.append(
                        f'<p style="margin:6px 0;padding-left:2px;font-size:15px;line-height:1.8;color:#2c2c2c;">'
                        f'<span style="color:#111827;font-weight:700;margin-right:6px;">{mo.group(1)}.</span>{_render_inline_md(mo.group(2))}</p>'
                    )
                    i += 1
                else:
                    break
            blocks.append(
                f'<section style="margin:14px 0;padding:10px 14px;background-color:#fafafa;'
                f'border:1px solid #f0f0f0;border-radius:6px;">{"".join(item_htmls)}</section>'
            )
            continue

        # 普通段落
        para_lines = [stripped]
        i += 1
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith(("#", ">", "```", "![", "- ", "* ", "+ "))
            and not re.match(r"^\d+[.、]\s+", lines[i].strip())
            and not ("|" in lines[i] and i + 1 < n and "---" in lines[i + 1])
        ):
            para_lines.append(lines[i].strip())
            i += 1
        p_html = "<br/>".join(_render_inline_md(x) for x in para_lines)
        blocks.append(
            f'<p style="font-size:15px;line-height:1.85;color:#2c2c2c;margin:0 0 16px;letter-spacing:0.3px;">{p_html}</p>'
        )

    wrapper = (
        '<section style="background-color:#ffffff;color:#2c2c2c;padding:12px 6px;'
        'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Helvetica Neue\',sans-serif;">'
        f'{"".join(blocks)}'
        "</section>"
    )
    return wrapper


def build_article(slug: str, also_cover: bool = False) -> Path:
    art_dir, meta, md = load_article_bundle(slug)
    out_dir = OUT_ARTICLES_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    # 先确保已配置的 Wikimedia 照片落盘
    photos = meta.get("photos") or []
    if isinstance(photos, list) and photos:
        download_wiki_photos(art_dir, photos)

    html_content = render_wechat_html(md, meta)
    out_html = out_dir / "formatted.html"
    out_html.write_text(html_content, encoding="utf-8")
    print(f"✅ 已构建现代极简风微信 HTML: {out_html}", flush=True)

    if also_cover or not (out_dir / "cover_235x1.png").is_file():
        try:
            generate_cover(slug)
        except Exception as exc:
            print(f"⚠️ 封面合成跳过: {exc}", flush=True)

    # 可选：单向同步干净 Markdown 到 Obsidian 归档目录
    env, _ = resolve_mp_env()
    mirror_dir = env.get("OBSIDIAN_MIRROR_DIR")
    if mirror_dir:
        mdir = Path(mirror_dir)
        mdir.mkdir(parents=True, exist_ok=True)
        safe_title = re.sub(r'[\\/:*?"<>|]', "_", str(meta.get("title") or slug))[:48]
        mirror_file = mdir / f"{slug}-{safe_title}.md"
        mirror_file.write_text(md, encoding="utf-8")
        print(f"🪞 已单向同步 Obsidian 镜像: {mirror_file}", flush=True)

    return out_html


# ---------- 微信公众号草稿箱 API（纯标准库，零外部依赖） ----------

def _http_get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_file(url: str, field_name: str, filepath: Path) -> dict[str, Any]:
    boundary = "----WebKitFormBoundary" + uuid.uuid4().hex[:16]
    ctype = mimetypes.guess_type(str(filepath))[0] or "application/octet-stream"
    file_bytes = filepath.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filepath.name}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _update_article_meta_after_push(slug: str, media_id: str, title: str) -> None:
    if META_FILE.is_file():
        try:
            ws_meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        except Exception:
            ws_meta = {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
    else:
        ws_meta = {"version": 2, "episodes": {}, "articles": {}, "customIdeas": []}
    ws_meta["version"] = max(2, int(ws_meta.get("version") or 1))
    articles_map = ws_meta.setdefault("articles", {})
    now_utc = datetime.now(timezone.utc)
    cur = articles_map.get(slug) if isinstance(articles_map.get(slug), dict) else {}
    cur["status"] = "draft_pushed"
    cur["draftMediaId"] = media_id
    cur["pushedTitle"] = title
    cur["pushedAtBjt"] = now_utc.astimezone(BJT_TZ).strftime("%Y-%m-%d %H:%M BJT")
    cur["pushedAtPst"] = now_utc.astimezone(PST_TZ).strftime("%Y-%m-%d %H:%M PST")
    articles_map[slug] = cur
    atomic_write_json(META_FILE, ws_meta)


def _print_daily_guard_banner(target_bjt: str, slot_bjt: str, today_bjt: str) -> None:
    wd = _bjt_weekday_cn(target_bjt)
    print("=" * 66, flush=True)
    if target_bjt > today_bjt:
        print(f"🛡️ 【一天只发一篇提醒】本篇排期为未来日期：{target_bjt} ({wd}) {slot_bjt} BJT", flush=True)
        print(f"⚠️ 推送到草稿箱后，请务必在微信后台设置【定时发表：{target_bjt}】！", flush=True)
        print("🚫 严禁点击「立即发表」，以免与今日或已定时文章撞车导致权重归零！", flush=True)
    else:
        print(f"🛡️ 【一天只发一篇安检通过】今日({target_bjt} {wd} BJT) 第 1/1 篇，今日额度将满！", flush=True)
        print("📌 发表后今日严禁再发第 2 篇；30 分钟内转 1-2 个群做 48h 推荐冷启动。", flush=True)
    print("=" * 66, flush=True)


def show_schedule(days_back: int = 3, days_ahead: int = 14, check_wechat: bool = False) -> int:
    """打印近 N 天北京日历排期与「一天只发一篇」防撞车看板。"""
    now_utc = datetime.now(timezone.utc)
    now_bjt = now_utc.astimezone(BJT_TZ)
    now_pst = now_utc.astimezone(PST_TZ)
    today_str = now_bjt.strftime("%Y-%m-%d")

    by_date: dict[str, list[dict[str, str]]] = {}
    unscheduled: list[dict[str, str]] = []
    if ARTICLES_DIR.is_dir():
        for aj in sorted(ARTICLES_DIR.glob("*/article.json")):
            slug = aj.parent.name
            try:
                d = json.loads(aj.read_text(encoding="utf-8"))
            except Exception:
                continue
            sd = str(d.get("scheduleDateBjt") or "").strip()
            item = {
                "slug": slug,
                "slot": str(d.get("scheduleSlotBjt") or "--:--").strip(),
                "track": str(d.get("track") or "").strip(),
                "title": str(d.get("title") or slug).strip(),
            }
            if sd:
                by_date.setdefault(sd, []).append(item)
            else:
                unscheduled.append(item)

    pushed_map = collect_pushed_dates()

    print("=" * 78, flush=True)
    print(
        f"📅 公众号「一天只发一篇」北京日历排期看板  |  当前: {now_bjt.strftime('%Y-%m-%d %H:%M BJT')} "
        f"({now_pst.strftime('%m-%d %H:%M PST')})",
        flush=True,
    )
    today_items = by_date.get(today_str, [])
    today_pushed = pushed_map.get(today_str, [])
    if len(today_items) >= 2:
        print(f"🚨 今日({today_str} BJT) 严重撞车！已排 {len(today_items)} 篇，请立即错峰！", flush=True)
    elif len(today_items) == 1 or today_pushed:
        print(f"🔒 今日({today_str} BJT) 限额已满 (1/1)，今日严禁再群发第 2 篇！", flush=True)
    else:
        print(f"✅ 今日({today_str} BJT) 尚有 1 个空档，可安排今日唯一一篇。", flush=True)
    print("=" * 78, flush=True)

    has_collision = False
    for offset in range(-days_back, days_ahead + 1):
        dt = (now_bjt + timedelta(days=offset)).strftime("%Y-%m-%d")
        wd = _bjt_weekday_cn(dt)
        marker = "◀ 今天" if dt == today_str else "      "
        items = by_date.get(dt, [])
        if len(items) >= 2:
            if dt >= today_str:
                has_collision = True
                print(f"🚨 {dt} ({wd}) {marker} | 撞车 ({len(items)} 篇！必须移走多余篇目)：", flush=True)
            else:
                print(f"⚠️ {dt} ({wd}) {marker} | 历史双发 ({len(items)} 篇，已过去)：", flush=True)
            for it in items:
                print(f"      - [{it['slot']}] {it['slug']} — {it['title'][:30]}", flush=True)
        elif len(items) == 1:
            it = items[0]
            print(f"🔒 {dt} ({wd}) {marker} | [{it['slot']}] {it['slug']} — {it['title'][:30]}", flush=True)
        else:
            print(f"🟢 {dt} ({wd}) {marker} | 空档（可排 1 篇）", flush=True)

    if unscheduled:
        print("-" * 78, flush=True)
        print(f"📝 未填写 scheduleDateBjt 的本地文章 ({len(unscheduled)} 篇，推送前建议补齐排期)：", flush=True)
        for it in unscheduled[:10]:
            print(f"   - {it['slug']} — {it['title'][:32]}", flush=True)

    if check_wechat:
        print("-" * 78, flush=True)
        env, _ = resolve_mp_env()
        appid, secret = env.get("WECHAT_APPID"), env.get("WECHAT_SECRET")
        if not appid or not secret:
            print("⚠️ 未配置 WECHAT_APPID / WECHAT_SECRET，跳过微信草稿箱实时核对", flush=True)
        else:
            try:
                tok = _http_get_json(
                    f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
                )
                token = tok.get("access_token")
                if not token:
                    print(f"⚠️ 获取微信 access_token 失败: {tok}", flush=True)
                else:
                    bg = _http_post_json(
                        f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}",
                        {"offset": 0, "count": 20, "no_content": 1},
                    )
                    drafts = bg.get("item", [])
                    print(f"☁️ 微信草稿箱实时待发 ({len(drafts)} 条，按更新时间倒序)：", flush=True)
                    for it in drafts[:10]:
                        ut = int(it.get("update_time") or 0)
                        ut_bjt = datetime.fromtimestamp(ut, BJT_TZ).strftime("%Y-%m-%d %H:%M BJT") if ut else "未知"
                        titles = [ni.get("title", "") for ni in it.get("content", {}).get("news_item", [])]
                        flag = " 🔥[今日写入]" if ut_bjt.startswith(today_str) else ""
                        print(f"   - [{ut_bjt}]{flag} {' / '.join(titles)}", flush=True)
            except Exception as exc:
                print(f"⚠️ 拉取微信草稿箱失败: {exc}", flush=True)

    print("=" * 78, flush=True)
    return 1 if has_collision else 0


def push_article_to_draft(slug: str, dry_run: bool = False, force: bool = False) -> dict[str, Any]:
    art_dir, meta, md = load_article_bundle(slug)
    errors, warnings, _ = validate_article(slug, meta=meta, md=md, art_dir=art_dir)

    # 单日限发 1 篇实时安检（即使 scheduleDateBjt 留空也强制按今日北京日校验）
    today_bjt = today_bjt_str()
    sched_date = str(meta.get("scheduleDateBjt") or "").strip()
    sched_slot = str(meta.get("scheduleSlotBjt") or "20:30").strip()
    target_bjt = sched_date or today_bjt
    if not sched_date:
        all_sched = collect_scheduled_dates(exclude_slug=slug)
        if today_bjt in all_sched:
            errors.append(
                f"【一天只发一篇拦截】本篇未设排期日，而今日({today_bjt} BJT) 已有排期文章："
                f"{', '.join(all_sched[today_bjt])}！请先设置未来空闲的 scheduleDateBjt 再推送"
            )
        pushed_map = collect_pushed_dates(exclude_slug=slug)
        if today_bjt in pushed_map:
            others = [x["slug"] for x in pushed_map[today_bjt]]
            errors.append(
                f"【一天只发一篇拦截】本篇未设排期日，而今日({today_bjt} BJT) 已推送过："
                f"{', '.join(others)}！若为提前备稿，请设置未来空闲的 scheduleDateBjt"
            )

    if errors and not force:
        raise RuntimeError("红线质检未通过，已阻断推送：\n" + "\n".join(f"- {e}" for e in errors))
    for w in warnings:
        print(f"⚠️ {w}", flush=True)

    out_dir = OUT_ARTICLES_DIR / slug
    html_path = out_dir / "formatted.html"
    if not html_path.is_file():
        html_path = build_article(slug, also_cover=True)
    cover_path = out_dir / "cover_235x1.png"
    if not cover_path.is_file():
        legacy_cov = art_dir / "cover.png"
        if legacy_cov.is_file():
            cover_path = legacy_cov
        else:
            cover_path, _ = generate_cover(slug)

    html = html_path.read_text(encoding="utf-8")
    title = str(meta.get("title") or slug).strip()
    author = str(meta.get("author") or "Leohang").strip()
    source_url = str(meta.get("sourceUrl") or "").strip()
    topic_id = str(meta.get("topicId") or "").strip()

    local_imgs = sorted(
        {
            m
            for m in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html)
            if not m.startswith(("http://", "https://", "data:"))
        }
    )

    if dry_run:
        _print_daily_guard_banner(target_bjt, sched_slot, today_bjt)
        print(f"[DRY-RUN] 标题: {title}", flush=True)
        print(f"[DRY-RUN] 封面: {cover_path}", flush=True)
        print(f"[DRY-RUN] 待上传正文图片 ({len(local_imgs)} 张): {local_imgs}", flush=True)
        print(f"[DRY-RUN] 阅读原文: {source_url or '(无)'}", flush=True)
        return {"ok": True, "dryRun": True, "title": title, "images": len(local_imgs), "targetBjt": target_bjt}

    env, env_src = resolve_mp_env()
    appid = env.get("WECHAT_APPID")
    secret = env.get("WECHAT_SECRET")
    if not appid or not secret:
        raise RuntimeError(
            f"未配置 WECHAT_APPID / WECHAT_SECRET。请在 {MP_ENV_PATH} 中填写凭证。"
        )
    print(f"🔑 使用凭证源: {env_src}", flush=True)

    tok = _http_get_json(
        f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    )
    if "access_token" not in tok:
        raise RuntimeError(f"获取 access_token 失败（请检查公众号后台 IP 白名单）: {tok}")
    token = tok["access_token"]

    # 幂等查重 + 微信草稿箱「今日单日限额 1 篇」实时核对
    if not force:
        try:
            bg = _http_post_json(
                f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}",
                {"offset": 0, "count": 20, "no_content": 1},
            )
            today_other_drafts: list[str] = []
            for it in bg.get("item", []):
                ut = int(it.get("update_time") or 0)
                ut_bjt_day = datetime.fromtimestamp(ut, BJT_TZ).strftime("%Y-%m-%d") if ut else ""
                for ni in it.get("content", {}).get("news_item", []):
                    nt = str(ni.get("title") or "").strip()
                    if nt == title:
                        print(f"⏭️ 草稿箱已存在同名文章《{title}》，跳过重复推送（加 --force 可强制推送）", flush=True)
                        return {"ok": True, "skipped": True, "title": title}
                    if ut_bjt_day == today_bjt and nt:
                        today_other_drafts.append(nt)
            if today_other_drafts:
                if target_bjt == today_bjt:
                    raise RuntimeError(
                        f"🚨【一天只发一篇硬门禁】微信草稿箱今日({today_bjt} BJT) 已有其他草稿："
                        f"{' / '.join(today_other_drafts)}。严禁同一北京自然日发 ≥2 篇！"
                        "若本篇是提前备稿，请先将 article.json 的 scheduleDateBjt 设为未来空闲日期再推（或加 --force）。"
                    )
                else:
                    print(
                        f"⚠️ 提示：微信草稿箱今日({today_bjt} BJT) 已有草稿：{' / '.join(today_other_drafts)}；"
                        f"本篇排期为未来 {target_bjt}，允许提前入箱但切勿今日群发！",
                        flush=True,
                    )
        except RuntimeError:
            raise
        except Exception as exc:
            print(f"⚠️ 拉取草稿箱列表失败，继续执行: {exc}", flush=True)

    _print_daily_guard_banner(target_bjt, sched_slot, today_bjt)

    # 1. 上传封面
    print(f"📤 上传封面: {cover_path.name}", flush=True)
    cov_res = _http_post_file(
        f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image",
        "media",
        cover_path,
    )
    if "media_id" not in cov_res:
        raise RuntimeError(f"封面上传失败: {cov_res}")
    thumb_media_id = cov_res["media_id"]

    # 2. 上传正文配图并替换路径
    for img_rel in local_imgs:
        img_abs = resolve_image_path(art_dir, img_rel, topic_id=topic_id)
        if img_abs is None:
            raise FileNotFoundError(f"找不到正文图片: {img_rel}")
        print(f"📤 上传正文图: {img_abs.name}", flush=True)
        up = _http_post_file(
            f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={token}",
            "media",
            img_abs,
        )
        if "url" not in up:
            raise RuntimeError(f"正文图片上传失败 ({img_rel}): {up}")
        html = html.replace(img_rel, up["url"])

    # 3. 推送草稿箱
    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
    digest = str(meta.get("digest") or plain[:90]).strip()[:110]
    res = _http_post_json(
        f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}",
        {
            "articles": [
                {
                    "title": title,
                    "author": author,
                    "digest": digest,
                    "content": html,
                    "content_source_url": source_url,
                    "thumb_media_id": thumb_media_id,
                    "need_open_comment": 1,
                    "only_fans_can_comment": 0,
                }
            ]
        },
    )
    if "media_id" not in res:
        raise RuntimeError(f"写入草稿箱失败: {res}")

    media_id = res["media_id"]
    _update_article_meta_after_push(slug, media_id, title)
    print(f"✅ 推送草稿箱成功！media_id={media_id}", flush=True)
    return {"ok": True, "mediaId": media_id, "title": title}


# ---------- 双向一题多吃派生器 ----------

def derive_article_from_episode(ep_slug: str, target_slug: str | None = None) -> Path:
    sp = EPISODES_DIR / ep_slug / "script.json"
    if not sp.is_file():
        raise FileNotFoundError(f"找不到视频脚本: {sp}")
    ep = json.loads(sp.read_text(encoding="utf-8"))
    art_slug = target_slug or ep_slug
    art_dir = ARTICLES_DIR / art_slug
    if (art_dir / "article.json").exists():
        raise FileExistsError(f"公众号文章 {art_slug} 已存在")

    (art_dir / "assets").mkdir(parents=True, exist_ok=True)
    ep_track = str(ep.get("contentTrack") or "ai_tools")
    mp_track = "ai_tools_config" if ep_track == "ai_tools" else "bigtech_capital"
    title = str(ep.get("title") or art_slug).strip()
    if mp_track == "ai_tools_config" and "附" not in title and len(title) <= 23:
        title = f"{title}（附配置）"

    # 复制视频现有实证图片到文章 assets/
    copied_imgs: list[str] = []
    ep_media_dir = PUBLIC_DIR / "episodes" / ep_slug / "media"
    if ep_media_dir.is_dir():
        for img in sorted(ep_media_dir.iterdir()):
            if img.is_file() and img.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                dst = art_dir / "assets" / img.name
                shutil.copy2(img, dst)
                copied_imgs.append(f"assets/{img.name}")

    article_json = {
        "slug": art_slug,
        "topicId": ep_slug,
        "linkedEpisode": ep_slug,
        "kind": "article",
        "tier": "B" if mp_track == "ai_tools_config" else "A",
        "track": mp_track,
        "title": title[:28],
        "author": "Leohang",
        "digest": str(ep.get("topic") or title)[:90],
        "template": "modern_minimal",
        "collectionTag": DEFAULT_COLLECTION_BY_TRACK[mp_track],
        "ctaKeyword": art_slug.split("-")[0],
        "sourceUrl": "",
        "score": 80,
        "scheduleDateBjt": "",
        "scheduleSlotBjt": "20:30",
        "hasRealPersonOrEvent": mp_track == "bigtech_capital",
        "cover": {
            "bgImage": copied_imgs[0] if copied_imgs else "",
            "fgImage": "",
            "badge": "AI 工具实测 · 附配置" if mp_track == "ai_tools_config" else "科技深度拆解",
            "badgeBg": "#134E4A" if mp_track == "ai_tools_config" else "#0C4A6E",
            "badgeBorder": "#2DD4BF" if mp_track == "ai_tools_config" else "#38BDF8",
            "badgeFg": "#CCFBF1" if mp_track == "ai_tools_config" else "#BAE6FD",
            "h1": (ep.get("coverTitle") or [title[:8], ""])[0],
            "h2": (ep.get("coverTitle") or ["", title[8:16]])[1] if len(ep.get("coverTitle") or []) > 1 else title[8:16],
            "h2Color": "#34D399" if mp_track == "ai_tools_config" else "#FBBF24",
            "sub": str(ep.get("topic") or "")[:24],
        },
        "photos": [],
    }
    atomic_write_json(art_dir / "article.json", article_json)

    # 从分镜口播生成文章初稿骨架
    scene_lines: list[str] = [f"# {title}\n", f"{ep.get('topic') or ''}\n"]
    for idx, sc in enumerate(ep.get("scenes") or [], 1):
        nar = str(sc.get("narration") or "").strip()
        kicker = str((sc.get("visual") or {}).get("kicker") or f"第 {idx} 部分").strip()
        scene_lines.append(f"## {kicker}\n")
        if idx - 1 < len(copied_imgs):
            scene_lines.append(f"![{kicker}]({copied_imgs[idx - 1]})\n")
        scene_lines.append(f"{nar}\n")
    scene_lines.append("## 一屏可抄速查清单\n\n| 项目 | 建议做法 | 避坑提醒 |\n| --- | --- | --- |\n| 核心配置 | 补充实测命令/参数 | 补充真实边界 |\n")
    (art_dir / "article.md").write_text("\n".join(scene_lines), encoding="utf-8")
    (art_dir / "sources.md").write_text(f"# 资料来源（不进正文）\n\n- 同源视频：`episodes/{ep_slug}/script.json`\n", encoding="utf-8")
    print(f"✅ 已从视频 {ep_slug} 派生公众号文章骨架: {art_dir}", flush=True)
    return art_dir


def derive_episode_from_article(art_slug: str, target_slug: str | None = None) -> Path:
    art_dir, meta, md = load_article_bundle(art_slug)
    ep_slug = target_slug or art_slug
    ep_dir = EPISODES_DIR / ep_slug
    sp = ep_dir / "script.json"
    if sp.exists():
        raise FileExistsError(f"视频剧集 {ep_slug} 已存在")

    # 共享图片复制到 public/episodes/<ep_slug>/media/
    dst_media = PUBLIC_DIR / "episodes" / ep_slug / "media"
    dst_media.mkdir(parents=True, exist_ok=True)
    copied_rels: list[str] = []
    src_assets = art_dir / "assets"
    if src_assets.is_dir():
        for img in sorted(src_assets.iterdir()):
            if img.is_file() and img.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                shutil.copy2(img, dst_media / img.name)
                copied_rels.append(f"episodes/{ep_slug}/media/{img.name}")

    mp_track = str(meta.get("track") or "bigtech_capital")
    ep_track = "ai_tools" if mp_track == "ai_tools_config" else "ai_frontier"
    title = str(meta.get("title") or ep_slug).strip()
    short_title = re.sub(r"[，,！!？?。.]", " ", title)[:14].strip()
    if len(short_title) < 6:
        short_title = (short_title + " 深度拆解")[:14]

    cover = meta.get("cover") if isinstance(meta.get("cover"), dict) else {}
    h1 = str(cover.get("h1") or title[:5])[:6]
    h2 = str(cover.get("h2") or title[5:11])[:6]

    script = {
        "slug": ep_slug,
        "topicId": str(meta.get("topicId") or art_slug),
        "linkedArticle": art_slug,
        "title": title[:28],
        "shortTitle": short_title,
        "coverTitle": [h1, h2],
        "topic": str(meta.get("digest") or title)[:60],
        "tags": ["GitHub", "开源项目", "AI工具", "效率神器"] if ep_track == "ai_tools" else ["AI前沿", "科技热点", "硬核科普", "人工智能"],
        "pinQuestion": "你怎么看这件事？评论区扣 1 支持，扣 2 反对！",
        "contentTrack": ep_track,
        "contentFormat": "short",
        "accountName": "AI风向标",
        "accountTag": "AI TRENDS",
        "theme": "dark_yellow",
        "voice": "zh-CN-YunxiNeural",
        "rate": "+21%",
        "bgm": "tech_pulse",
        "bgmVolume": 0.24,
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "scenes": [
            {
                "id": "scene-1-video-hook",
                "type": "video",
                "narration": f"刚刚刷屏！{short_title}，背后藏着三个普通人必须看懂的关键变化。",
                "visual": {
                    "kicker": "突发热点",
                    "emphasis": ["刚刚刷屏", "关键变化"],
                    "video": {
                        "src": "",
                        "fallbackImages": copied_rels[:3],
                        "motion": "cinematic",
                        "layout": "fullscreen",
                        "badge": "⚡ 现场实证",
                    },
                    "sfxCues": [{"at": "刚刚", "sfx": "hit"}],
                },
            },
            {
                "id": "scene-2-media-proof",
                "type": "media",
                "narration": "直接看一手实证图和核心数据，这一轮洗牌比所有人想象的都来得更猛。",
                "visual": {
                    "kicker": "一手实证",
                    "emphasis": ["核心数据", "更猛"],
                    "media": {
                        "src": copied_rels[0] if copied_rels else f"episodes/{ep_slug}/media/proof.png",
                        "caption": title[:20],
                    },
                    "sfxCues": [{"at": "实证", "sfx": "pop"}],
                },
            },
            {
                "id": "scene-3-diagram-arch",
                "type": "diagram",
                "narration": "拆开底层逻辑其实就两条线，旧打法还在拼堆料，新打法已经换了赛道。",
                "visual": {
                    "kicker": "底层逻辑",
                    "emphasis": ["底层逻辑", "换了赛道"],
                    "diagram": {
                        "stageTag": "新旧格局对比",
                        "lanes": [
                            {"label": "旧路径", "nodes": ["传统模式", "成本高企"], "tone": "muted"},
                            {"label": "新路径", "nodes": ["架构重构", "效率跃迁"], "tone": "accent", "at": "换了赛道"},
                        ],
                        "summary": {"text": "核心胜负手已切换", "at": "换了赛道"},
                    },
                    "sfxCues": [{"at": "换了赛道", "sfx": "ding"}],
                },
            },
            {
                "id": "scene-4-outro",
                "type": "outro",
                "narration": "你更看好哪一边？评论区扣一或二，关注 AI风向标，每天看透一个科技真相！",
                "visual": {
                    "kicker": "互动投票",
                    "question": "你看好哪一边？评论区扣 1 或 2",
                    "cta": "关注 AI风向标 · 每天看透一个科技真相",
                    "sfxCues": [{"at": "关注", "sfx": "ding"}],
                },
            },
        ],
    }
    atomic_write_json(sp, script)

    # 反向把 linkedEpisode 写回 article.json
    meta["linkedEpisode"] = ep_slug
    if not meta.get("topicId"):
        meta["topicId"] = art_slug
    atomic_write_json(art_dir / "article.json", meta)
    print(f"✅ 已从公众号文章 {art_slug} 派生视频脚本: {sp}", flush=True)
    return sp


# ---------- 旧草稿目录迁移工具 ----------

def migrate_legacy_dir(source_dir: Path, slug: str, track: str = "bigtech_capital", schedule_date: str = "") -> Path:
    if not source_dir.is_dir():
        raise FileNotFoundError(f"找不到源目录: {source_dir}")
    art_dir = ARTICLES_DIR / slug
    if (art_dir / "article.json").exists():
        raise FileExistsError(f"目标文章 {slug} 已存在")
    (art_dir / "assets").mkdir(parents=True, exist_ok=True)

    # 定位主 Markdown
    md_files = [
        p
        for p in sorted(source_dir.glob("*.md"))
        if p.name.lower() not in ("readme.md", "sources.md") and "checklist" not in p.name.lower()
    ]
    if not md_files:
        raise FileNotFoundError(f"源目录中未找到正文 .md 文件: {source_dir}")
    md_src = md_files[0]
    md_text = md_src.read_text(encoding="utf-8")

    # 提取标题（优先 H1，否则文件名）
    h1_m = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
    title = (h1_m.group(1).strip() if h1_m else md_src.stem).strip()

    # 复制 assets/
    src_assets = source_dir / "assets"
    copied_imgs: list[str] = []
    if src_assets.is_dir():
        for f in sorted(src_assets.iterdir()):
            if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                shutil.copy2(f, art_dir / "assets" / f.name)
                copied_imgs.append(f"assets/{f.name}")

    # 如果已有 cover.png，顺手复制到 out/articles/<slug>/cover_235x1.png
    out_dir = OUT_ARTICLES_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    legacy_cov = source_dir / "cover.png"
    if legacy_cov.is_file():
        shutil.copy2(legacy_cov, out_dir / "cover_235x1.png")
        try:
            from PIL import Image

            im = Image.open(legacy_cov).convert("RGB")
            W, H = im.size
            if W > H:
                left = (W - H) // 2
                im.crop((left, 0, left + H, H)).save(out_dir / "cover_1x1_preview.png", "PNG")
        except Exception:
            pass

    # 复制 sources.md
    if (source_dir / "sources.md").is_file():
        shutil.copy2(source_dir / "sources.md", art_dir / "sources.md")
    else:
        (art_dir / "sources.md").write_text(f"# 资料来源（不进正文）\n\n- 迁移自：{source_dir.name}\n", encoding="utf-8")

    plain = re.sub(r"[#>*`!\[\]()\-_]+", " ", md_text)
    plain = re.sub(r"\s+", " ", plain).strip()
    article_json = {
        "slug": slug,
        "topicId": slug,
        "linkedEpisode": "",
        "kind": "article",
        "tier": "A" if track == "bigtech_capital" else "B",
        "track": track,
        "title": title[:32],
        "author": "Leohang",
        "digest": plain[:90],
        "template": "modern_minimal",
        "collectionTag": DEFAULT_COLLECTION_BY_TRACK.get(track, "#AI与硅谷算力深度"),
        "ctaKeyword": "",
        "sourceUrl": "",
        "score": 85,
        "scheduleDateBjt": schedule_date,
        "scheduleSlotBjt": "20:30",
        "hasRealPersonOrEvent": track == "bigtech_capital",
        "cover": {
            "bgImage": copied_imgs[0] if copied_imgs else "",
            "fgImage": copied_imgs[1] if len(copied_imgs) > 1 and track == "bigtech_capital" else "",
            "badge": "AI 算力深度" if track == "bigtech_capital" else "GitHub 开源实测",
            "badgeBg": "#0C4A6E" if track == "bigtech_capital" else "#134E4A",
            "badgeBorder": "#38BDF8" if track == "bigtech_capital" else "#2DD4BF",
            "badgeFg": "#BAE6FD" if track == "bigtech_capital" else "#CCFBF1",
            "h1": title[:9],
            "h2": title[9:18],
            "h2Color": "#FBBF24" if track == "bigtech_capital" else "#34D399",
            "sub": plain[:24],
        },
        "photos": [],
    }
    atomic_write_json(art_dir / "article.json", article_json)
    (art_dir / "article.md").write_text(md_text, encoding="utf-8")
    print(f"✅ 已迁移旧草稿至标准目录: {art_dir}（含 {len(copied_imgs)} 张配图）", flush=True)
    return art_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="leo-studio 公众号图文与贴图全自动管线 (mp)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sched = sub.add_parser("schedule", help="查看近 14 天北京日历排期与「一天只发一篇」防撞车看板")
    p_sched.add_argument("--days-back", type=int, default=3, help="向前展示天数（默认 3）")
    p_sched.add_argument("--days-ahead", type=int, default=14, help="向后展示天数（默认 14）")
    p_sched.add_argument("--check-wechat", action="store_true", help="同步拉取微信草稿箱实时核对")

    p_check = sub.add_parser("check", help="红线质检（单篇或 --all）")
    p_check.add_argument("slug", nargs="?", help="文章 slug")
    p_check.add_argument("--all", action="store_true", help="校验 articles/ 下全部文章")

    p_cover = sub.add_parser("cover", help="合成 2.35:1 + 1:1 安全区双封面")
    p_cover.add_argument("slug", help="文章 slug")

    p_build = sub.add_parser("build", help="构建现代极简风微信合规 HTML")
    p_build.add_argument("slug", help="文章 slug")
    p_build.add_argument("--cover", action="store_true", help="同时重渲封面")

    p_push = sub.add_parser("push", help="推送到微信公众号草稿箱")
    p_push.add_argument("slug", help="文章 slug")
    p_push.add_argument("--dry-run", action="store_true", help="仅预演不实际推送")
    p_push.add_argument("--force", action="store_true", help="忽略告警/查重强制推送")

    p_derive = sub.add_parser("derive", help="一题多吃双向派生")
    p_derive.add_argument("--from-episode", help="从视频剧集 slug 派生公众号文章")
    p_derive.add_argument("--from-article", help="从公众号文章 slug 派生视频脚本")
    p_derive.add_argument("--slug", help="指定目标 slug（可选）")

    p_mig = sub.add_parser("migrate", help="迁移旧草稿目录到 articles/<slug>/")
    p_mig.add_argument("--source", required=True, help="旧文章目录绝对路径")
    p_mig.add_argument("--slug", required=True, help="目标英文 slug")
    p_mig.add_argument("--track", default="bigtech_capital", choices=["bigtech_capital", "ai_tools_config"])
    p_mig.add_argument("--schedule", default="", help="北京排期 YYYY-MM-DD")

    args = parser.parse_args()

    if args.cmd == "schedule":
        return show_schedule(
            days_back=args.days_back,
            days_ahead=args.days_ahead,
            check_wechat=args.check_wechat,
        )

    if args.cmd == "check":
        slugs = (
            sorted(p.parent.name for p in ARTICLES_DIR.glob("*/article.json"))
            if args.all
            else ([args.slug] if args.slug else [])
        )
        if not slugs:
            print("未找到待检文章（请传 slug 或 --all）")
            return 1
        has_err = False
        for s in slugs:
            errs, warns, stats = validate_article(s)
            icon = "❌" if errs else ("⚠️" if warns else "✅")
            print(f"{icon} [{s}] {stats['wordCount']} 字 · {stats['imageCount']} 图")
            for e in errs:
                has_err = True
                print(f"   ERROR: {e}")
            for w in warns:
                print(f"   WARN:  {w}")
        return 1 if has_err else 0

    if args.cmd == "cover":
        generate_cover(args.slug)
        return 0

    if args.cmd == "build":
        build_article(args.slug, also_cover=args.cover)
        return 0

    if args.cmd == "push":
        push_article_to_draft(args.slug, dry_run=args.dry_run, force=args.force)
        return 0

    if args.cmd == "derive":
        if args.from_episode:
            derive_article_from_episode(args.from_episode, target_slug=args.slug)
            return 0
        if args.from_article:
            derive_episode_from_article(args.from_article, target_slug=args.slug)
            return 0
        print("请指定 --from-episode 或 --from-article")
        return 1

    if args.cmd == "migrate":
        migrate_legacy_dir(Path(args.source), args.slug, track=args.track, schedule_date=args.schedule)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
