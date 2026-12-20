#!/usr/bin/env python3
"""
leo-studio 公众号图文与贴图全自动管线入口 (scripts/mp/pipeline.py)

已模块化拆分为：
- scripts/mp/common.py        : 路径常量、环境变量、文章加载与排期日历统计
- scripts/mp/cover_builder.py : 2.35:1 + 1:1 安全区双封面合成与实拍图下载
- scripts/mp/html_builder.py  : 现代极简风微信合规 HTML 渲染与文章构建
- scripts/mp/wechat_api.py    : 微信草稿箱 API、14 天防撞车看板与幂等推送
- scripts/mp/pipeline.py      : 红线质检 (validate_article)、双向派生、旧稿迁移与 CLI 入口
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from mp.common import *  # noqa: F401,F403,E402
from mp.common import _bjt_weekday_cn  # noqa: E402
from core.writing_audit import (  # noqa: E402
    audit_writing,
    load_writing_strategy,
    resolve_writing_profile,
)
from mp.cover_builder import (  # noqa: F401,E402
    _download_cover_url,
    _fit_bold_font,
    _load_font,
    download_wiki_photos,
    generate_cover,
)
from mp.html_builder import (  # noqa: F401,E402
    _render_inline_md,
    build_article,
    render_wechat_html,
)
from mp.wechat_api import (  # noqa: F401,E402
    _http_get_json,
    _http_post_file,
    _http_post_json,
    _print_daily_guard_banner,
    _update_article_meta_after_push,
    push_article_to_draft,
    show_schedule,
)

def validate_article(
    slug: str,
    meta: dict[str, Any] | None = None,
    md: str | None = None,
    art_dir: Path | None = None,
    writing_strategy: dict[str, Any] | None = None,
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

    # 3. 正文字数与高完读/高收益甜蜜区匹配（2026-12-17 30天数据固化：1800–2600 字）
    word_count = count_chinese_and_words(md)
    if kind == "article":
        if word_count < 600:
            errors.append(f"正文字数过短（当前 {word_count} 字），无法满足流量主广告位与完读要求")
        elif word_count > 2800:
            warnings.append(
                f"正文当前 {word_count} 字，超出 1800–2600 字高完读甜蜜区（>2800 字易拉低完读率与底部/留言区广告曝光，拖累流量主收益），建议精简压缩"
            )
        elif tier == "A" and word_count < 1600:
            warnings.append(f"A 级深度文当前 {word_count} 字，建议控制在 1800–2600 字以兼顾文中/底部广告曝光与高完读率")
        elif tier == "B" and word_count < 1400:
            warnings.append(f"B 级图文当前 {word_count} 字，建议控制在 1500–2200 字")

    # 4. 内部词/路径泄漏拦截
    for pat, msg in FORBIDDEN_LEAK_PATTERNS:
        if re.search(pat, md):
            errors.append(msg)

    # 5. 共享人性化写作审查（开启时走 scripts/core/writing_audit.py；关闭总开关时无缝回退原有 9 词检查）
    strategy_cfg = writing_strategy if writing_strategy is not None else load_writing_strategy()
    sources_md_path = art_dir / "sources.md"
    has_sources_file = sources_md_path.is_file() and bool(sources_md_path.read_text(encoding="utf-8").strip())
    writing_audit = audit_writing(
        "wechat",
        title=title,
        body_md=md,
        meta=meta,
        strategy=strategy_cfg,
        has_sources_file=has_sources_file,
    )
    writing_profile = writing_audit.get("profile") or resolve_writing_profile("wechat", meta, strategy_cfg)
    if writing_audit.get("enabled"):
        errors.extend(writing_audit.get("errors") or [])
        warnings.extend(writing_audit.get("warnings") or [])
        total_ai_hits = int((writing_audit.get("metrics") or {}).get("aiFlavorHits", 0))
    else:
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
                if sched_date >= today_bjt_str():
                    errors.append(
                        f"【一天只发一篇拦截】北京日历 {sched_date}({_bjt_weekday_cn(sched_date)}) 撞车！"
                        f"当日已排期：{', '.join(date_collisions)}（严禁同日发 ≥2 篇）"
                    )
                else:
                    warnings.append(
                        f"【历史排期记录】北京日历 {sched_date}({_bjt_weekday_cn(sched_date)}) 存在历史同日排期："
                        f"{', '.join(date_collisions)}（已过去，不阻断当前校验）"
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
        warnings.append(
            "【30天数据红线】纯开发工具/配置实测类近30天仅占公众号 4.5% 流量（中位 36–40 读、0 篇破圈），建议改发抖音 50 秒开源平替短视频；公众号仅保留大众零代码避坑/省钱指南（占比 ≤10%）"
        )
        if "附" not in title and "配置" not in title and "清单" not in title and "速查" not in title:
            warnings.append("若确需发大众实用指南，建议标题末尾增加「（附清单）」或「（附速查表）」提升收藏率")
    elif track == "bigtech_capital" and kind == "article" and title:
        crisis_cues = ("！", "？", "比", "突发", "警报", "暴跌", "蒸发", "叫停", "重磅", "惊现", "突砍", "连夜", "紧急", "反超")
        if not any(c in title for c in crisis_cues):
            warnings.append("科技深度类标题偏平淡，建议采用「权威主体紧急动作 + 递进危机悬念」结构以拉升看一看推荐点击")

    # 10. 75% 位置清单/代码块/时间线检查（启发式）
    if kind == "article" and word_count >= 1200:
        tail_half = md[len(md) // 2 :]
        if (
            "```" not in tail_half
            and "| ---" not in tail_half
            and "|---" not in tail_half
            and "清单" not in tail_half
            and "时间线" not in tail_half
        ):
            warnings.append("正文后半段（75%位置）未检测到表格/时间线/代码块/速查清单，建议补一块「一屏可抄或一屏时间线」收藏模块")

    # 11. 热点四法：结尾「争议站队 / 二选一投票」闭环检查（启发式）
    if kind == "article" and word_count >= 1000:
        tail_end = md[-450:]
        stance_cues = ("扣1", "扣 1", "扣2", "扣 2", "站哪边", "站队", "选A", "选 A", "二选一", "A还是B", "评论区", "留言区")
        if not any(c in tail_end for c in stance_cues):
            warnings.append(
                "结尾未检测到「二选一站队 / 扣1扣2」互动钩子，建议结合文章核心争议点补 1 个 5 秒可回复的站队投票，拉高评论率与留言区广告曝光"
            )

    # 12. 热点四法：大咖原话 / 高赞观点佐证提示（仅针对大厂热点深度文）
    if kind == "article" and track == "bigtech_capital" and word_count >= 1000:
        has_quote = any(q in md for q in ("“", "「", "\n> "))
        has_voice_cue = any(v in md for v in ("原话", "直言", "反驳", "高赞", "网友", "争议", "一派", "另一派"))
        if not has_quote and not has_voice_cue:
            warnings.append(
                "大厂热点文未检测到明显大咖原话/高赞神评引用，建议采 2–3 条跨平台高赞原话或神比喻（占比 ≤20%）嵌入开场第一拍与中段划线金句"
            )

    stats = {
        "wordCount": word_count,
        "imageCount": valid_imgs,
        "missingImages": missing_imgs,
        "aiFlavorHits": total_ai_hits,
        "dateCollisions": date_collisions,
        "writingProfile": writing_profile,
        "writingAuditEnabled": bool(writing_audit.get("enabled")),
        "writingScore": writing_audit.get("score"),
        "writingGrade": writing_audit.get("grade"),
        "writingAudit": writing_audit,
    }
    return errors, warnings, stats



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
        "writingProfile": resolve_writing_profile("wechat"),
        "collectionTag": DEFAULT_COLLECTION_BY_TRACK[mp_track],
        "ctaKeyword": art_slug.split("-")[0],
        "sourceUrl": "",
        "score": 80,
        "scheduleDateBjt": "",
        "scheduleSlotBjt": "08:30",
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
                    "sfxCues": [{"at": "刚刚", "kind": "hit"}],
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
                    "sfxCues": [{"at": "实证", "kind": "pop"}],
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
                    "sfxCues": [{"at": "换了赛道", "kind": "ding"}],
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
                    "sfxCues": [{"at": "关注", "kind": "ding"}],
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
        "writingProfile": resolve_writing_profile("wechat"),
        "collectionTag": DEFAULT_COLLECTION_BY_TRACK.get(track, "#AI与硅谷算力深度"),
        "ctaKeyword": "",
        "sourceUrl": "",
        "score": 85,
        "scheduleDateBjt": schedule_date,
        "scheduleSlotBjt": "08:30",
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
            w_tag = (
                f" · 写作 {stats['writingScore']}/{stats['writingGrade']} ({stats['writingProfile']})"
                if stats.get("writingAuditEnabled") and stats.get("writingScore") is not None
                else ""
            )
            print(f"{icon} [{s}] {stats['wordCount']} 字 · {stats['imageCount']} 图{w_tag}")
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
