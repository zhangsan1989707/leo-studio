#!/usr/bin/env python3
"""Export a leo-studio Toutiao (头条号) article into a high-quality publish bundle.

Aligned with WeChat MP's cover_builder.py workflow:
- Reuses scripts/mp/cover_builder.py (`download_wiki_photos`, `_download_cover_url`) for Wikimedia Commons & official hero visuals
- Supports all 5 editorial 16:9 (1280x720) cover layouts + foreground portrait compositing (`cover.fgImage`)
- Enforces multi-dimension article & visual quality gates (image density/resolution, anti-PR lead, pacing, structure, compliance)

Usage:
    /opt/homebrew/bin/python3.13 scripts/toutiao/export.py <slug>
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

TOUTIAO_ARTICLES_DIR = ROOT_DIR / "toutiao_articles"
ARTICLES_DIR = ROOT_DIR / "articles"
OUT_TOUTIAO_DIR = ROOT_DIR / "out" / "toutiao"
BJT_TZ = timezone(timedelta(hours=8))

# 合规红线检测词表（对应 config/toutiao/PROJECT_RULES.md）
DIVERSION_PATTERNS: list[tuple[str, str]] = [
    (r"(加我?微信|私信我|扫码关注|长按二维码|关注公众号|回复关键词|后台回复|私聊领取|加群|微信群|V我|vx[:：\s]*[a-zA-Z0-9_-]+)", "疑似站外导流/公众号口吻"),
    (r"(点击.{0,4}阅读原文|点个?在看|设为星标|转发到朋友圈)", "微信生态专属话术（需清除）"),
]

FINANCE_ADVICE_PATTERNS: list[tuple[str, str]] = [
    (r"(建议买入|强烈推荐买入|抄底.{0,6}股|目标价|稳赚不赔|必涨|翻倍牛股|满仓干|明天涨停|荐股)", "无财经资质红线：疑似股票买卖/投资指导"),
]

MEDICAL_ADVICE_PATTERNS: list[tuple[str, str]] = [
    (r"(根治|包治百病|疗效百分百|代替药物|停药|处方药推荐)", "无健康资质红线：疑似医疗/用药指导"),
]

ABSOLUTE_WORD_PATTERNS: list[tuple[str, str]] = [
    (r"(全网最强|史上第一|绝对碾压|100%有效|稳赚|永久免费无限制)", "绝对化/夸大用词提醒"),
]

INTERNAL_LEAK_PATTERNS: list[tuple[str, str]] = [
    (r"(?m)^(?:#+\s*)?资料来源[:：]?", "疑似残留内部「资料来源」段落"),
    (r"(/Users/[a-zA-Z0-9_.-]+|toutiao_articles/|out/toutiao/)", "疑似残留本地文件路径"),
    (r"\b(TODO|TBD|FIXME)\b", "疑似残留未完成占位符"),
]

PR_OPENING_PATTERNS: list[str] = [
    r"^\s*(近日|日前|据悉|据了解|近年来|随着人工智能|随着AI|随着科技的发展)",
]

# 去 AI 味硬检词表（命中多条会拉低可读性并触发平台 AI 低质识别）
AI_FLAVOR_PATTERNS: list[tuple[str, str]] = [
    (r"(消息一出|圈子直接炸了|吵成了两派|引发了广泛关注|掀起了轩然大波)", "AI 热点通稿套话"),
    (r"(藏着.{0,8}个.{0,6}(硬伤|坑|真相|秘密))", "AI 悬念模板句"),
    (r"(不可否认的是|值得注意的是|总而言之|综上所述|换句话说|显而易见|毋庸置疑)", "AI 书面过渡腔"),
    (r"(说到底[，,].{0,8}就像|是一把双刃剑|彻底改写了|重新定义了|风向变了|时代变了)", "AI 升华/比喻套话"),
    (r"(不仅.{1,14}[，,]更.{1,14}|不是.{1,10}[，,]?而是)", "AI 对仗/转折八股"),
]

AI_IMAGE_NAME_RE = re.compile(r"(^|[-_/])(ai|gen|midjourney|dalle|flux|nanobanana|sdxl|generated)([-_.]|$)", re.IGNORECASE)

GEEK_JARGON_WORDS = ["kubernetes", "k8s", "graphql", "orm", "微服务", "sdk"]

WECHAT_LINE_STRIP_RE = re.compile(
    r"(点击.{0,6}阅读原文|回复关键词【.*?】|关注.{0,6}公众号|点个?.?在看|设为星标|顺手转给.{0,12}群|长按.{0,8}二维码)"
)


def _now_bjt_str() -> str:
    return datetime.now(BJT_TZ).strftime("%Y-%m-%d %H:%M:%S BJT")


def _strip_markdown_syntax(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`{1,3}[^`]*`{1,3}", "", text)
    text = re.sub(r"[#>*_~]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _count_cn_words(md: str) -> int:
    clean = _strip_markdown_syntax(md)
    cn = len(re.findall(r"[\u4e00-\u9fff]", clean))
    en = len(re.findall(r"[A-Za-z0-9]+", clean))
    return cn + en


def _sync_real_photos(art_dir: Path, photos: list[dict[str, Any]]) -> list[str]:
    """复用公众号 scripts/mp/cover_builder.py 下载 Wikimedia Commons / 官方高清图（离线时平滑降级）。"""
    downloaded: list[str] = []
    wiki_items = [p for p in photos if isinstance(p, dict) and str(p.get("wikiFile") or "").strip()]
    url_items = [
        p
        for p in photos
        if isinstance(p, dict) and not str(p.get("wikiFile") or "").strip() and str(p.get("url") or "").strip()
    ]

    try:
        from mp.cover_builder import _download_cover_url, download_wiki_photos  # type: ignore
    except Exception:
        return downloaded

    if wiki_items:
        try:
            downloaded.extend(download_wiki_photos(art_dir, wiki_items))
        except Exception as exc:
            print(f"  ⚠️ Wikimedia 实拍图下载部分失败（离线或网络受限，继续导出）: {exc}", flush=True)

    for item in url_items:
        local_name = str(item.get("localName") or "").strip()
        url = str(item.get("url") or "").strip()
        if not local_name or not url:
            continue
        dst = (art_dir / "assets" / local_name).resolve()
        if dst.is_file() and dst.stat().st_size > 15_000:
            continue
        res = _download_cover_url(url, dst)
        if res is not None:
            downloaded.append(local_name)

    return downloaded


def _fetch_cover_url(url: str, dst: Path) -> Path | None:
    """复用公众号 scripts/mp/cover_builder.py 拉取官方主视觉封面图。"""
    try:
        from mp.cover_builder import _download_cover_url  # type: ignore

        return _download_cover_url(url, dst)
    except Exception:
        return None


def _clean_markdown_for_toutiao(
    md: str, title: str, slug: str, custom_comment_hook: str = ""
) -> tuple[str, list[str], str]:
    """Strip WeChat-specific phrasing & produce Toutiao-clean Markdown + plain text."""
    lines = md.splitlines()
    cleaned_lines: list[str] = []
    images: list[str] = []

    first_non_empty_seen = False
    for raw in lines:
        line = raw
        if not first_non_empty_seen and line.strip():
            first_non_empty_seen = True
            if line.lstrip().startswith("# "):
                continue

        for m in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", line):
            img_path = m.group(2).strip()
            if img_path not in images:
                images.append(img_path)

        if WECHAT_LINE_STRIP_RE.search(line):
            continue

        cleaned_lines.append(line)

    body_md = "\n".join(cleaned_lines).strip()
    body_md = re.sub(r"\n{3,}", "\n\n", body_md)

    comment_hook = custom_comment_hook.strip() or _build_comment_hook(title, body_md)
    footer_md = (
        f"\n\n---\n\n"
        f"**你怎么看？**\n\n"
        f"{comment_hook}\n\n"
        f"*Leohang · AI 实战科普*"
    )
    final_md = body_md + footer_md

    plain_lines: list[str] = []
    for line in final_md.splitlines():
        if line.strip() == "---":
            continue
        img_match = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
        if img_match:
            alt = img_match.group(1).strip() or Path(img_match.group(2)).name
            plain_lines.append(f"【插入配图：{img_match.group(2).strip()}（{alt}）】")
            continue
        l = re.sub(r"^#{1,6}\s+", "", line)
        l = re.sub(r"\*\*([^*]+)\*\*", r"\1", l)
        l = re.sub(r"\*([^*]+)\*", r"\1", l)
        plain_lines.append(l)
    plain_text = re.sub(r"\n{3,}", "\n\n", "\n".join(plain_lines)).strip()

    return final_md, images, plain_text


def _build_comment_hook(title: str, body_md: str) -> str:
    combined = f"{title} {body_md[:400]}"
    if any(k in combined for k in ("开源", "闭源", "开放权重", "开源协议")):
        return "你觉得国产大模型接下来该继续押注开源生态，还是转向闭源商业化？评论区聊聊你的判断。"
    if any(k in combined for k in ("智能体", "Agent", "操控电脑", "桌面", "语音操控", "Skydive")):
        return "如果 AI 可以直接接管你的电脑屏幕和鼠标帮你干活，你会放心让它操作哪些软件，哪些绝不放权？欢迎在评论区聊聊。"
    if any(k in combined for k in ("苹果", "iPhone", "iOS", "国行", "升级", "存储")):
        return "你的手机目前还剩多少可用空间？这波端侧 AI 更新，你打算先尝鲜还是继续观望？评论区说说你的机型和体验。"
    if any(k in combined for k in ("裁员", "岗位", "职场", "打工人", "工资", "效率")):
        return "你现在日常工作里已经把 AI 用成主力工具了吗？最想让它帮你省掉哪块重复活，评论区聊聊。"
    if any(k in combined for k in ("算力", "芯片", "英伟达", "电力", "数据中心", "巨头")):
        return "这波 AI 算力与硬件投入，你觉得是长期真刚需还是阶段性过热？欢迎在评论区留下你的看法。"
    return "看完这篇实测拆解，你觉得这项技术对普通人的日常工作真的实用吗？欢迎在评论区聊聊你的真实想法。"


def _generate_alt_titles(title: str, digest: str) -> list[str]:
    base = title.strip()
    alts: list[str] = []
    if base:
        alts.append(base)
    short_core = re.split(r"[！!？?：:，,]", base)[0].strip()
    if short_core and len(short_core) >= 6:
        v2 = f"{short_core}背后：普通人和开发者最该看清的3个变化"
        if len(v2) <= 30 and v2 not in alts:
            alts.append(v2)
        v3 = f"实话实说：{short_core}，到底谁赚了、谁慌了？"
        if len(v3) <= 30 and v3 not in alts:
            alts.append(v3)
    if len(alts) < 2 and digest:
        d_short = digest[:26].rstrip("，。；： ")
        alts.append(f"{d_short}，普通人怎么应对？")
    return alts[:3]


def _build_weitoutiao_note(title: str, digest: str, body_md: str, images: list[str], comment_hook: str) -> str:
    """Derive a 150-300 char micro-toutiao / 优质笔记观点 draft for daily tasks."""
    headings = [
        re.sub(r"^[一二三四五六七八九十0-9]+[.、\s]*", "", m.group(1).strip())
        for m in re.finditer(r"^#{2,3}\s+(.+)$", body_md, flags=re.MULTILINE)
    ]
    headings = [h for h in headings if h and "怎么看" not in h][:3]

    lead = digest.strip() if digest.strip() else title.strip()
    parts = [f"{title.strip()}", "", lead]
    if headings:
        parts.append("")
        parts.append("核心看这 3 点：")
        for idx, h in enumerate(headings, 1):
            parts.append(f"{idx}、{h}")
    parts.append("")
    parts.append(comment_hook)
    parts.append("")
    parts.append("#AI人工智能 #科技前沿 #职场效率")
    if images:
        rec_imgs = ", ".join(images[:3])
        parts.append(f"\n[建议配图 1-3 张（满足优质笔记观点要求）：{rec_imgs}]")
    return "\n".join(parts).strip()


def _audit_images(art_dir: Path, images: list[str], cover_path: str | None) -> dict[str, Any]:
    """Audit in-article images & cover for existence, resolution (>=800px), and mobile aspect ratio."""
    from PIL import Image  # type: ignore

    details: list[dict[str, Any]] = []
    missing: list[str] = []
    low_res: list[str] = []
    extreme_vertical: list[str] = []

    for rel in images:
        p = (art_dir / rel).resolve()
        if not p.is_file():
            missing.append(rel)
            details.append({"src": rel, "exists": False})
            continue
        try:
            with Image.open(p) as im:
                w, h = im.size
            ratio = round(h / max(1, w), 2)
            details.append({"src": rel, "exists": True, "width": w, "height": h, "hOverW": ratio})
            if w < 800:
                low_res.append(f"{rel} ({w}x{h})")
            if ratio > 2.2:
                extreme_vertical.append(f"{rel} ({w}x{h})")
        except Exception:
            missing.append(rel)
            details.append({"src": rel, "exists": False})

    cover_ok = False
    cover_size = None
    if cover_path and Path(cover_path).is_file():
        try:
            with Image.open(cover_path) as cim:
                cover_size = f"{cim.width}x{cim.height}"
                cover_ok = cim.width >= 1200 and cim.height >= 675
        except Exception:
            cover_ok = False

    return {
        "count": len(images),
        "details": details,
        "missing": missing,
        "lowRes": low_res,
        "extremeVertical": extreme_vertical,
        "coverOk": cover_ok,
        "coverSize": cover_size,
    }


def _audit_compliance(
    title: str,
    body_md: str,
    word_count: int,
    art_data: dict[str, Any],
    image_audit: dict[str, Any],
    cover_layout: str,
    writing_strategy: dict[str, Any] | None = None,
    has_sources_file: bool = False,
) -> dict[str, Any]:
    """Multi-dimension Toutiao compliance + editorial + visual quality gate (0-100 score)."""
    errors: list[str] = []
    warnings: list[str] = []
    score = 100
    full_text = f"{title}\n{body_md}"

    # 1. 合规红线（阻断级 Error）
    for pat, label in DIVERSION_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")
            score -= 25

    for pat, label in FINANCE_ADVICE_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")
            score -= 25

    for pat, label in MEDICAL_ADVICE_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            errors.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")
            score -= 25

    for pat, label in INTERNAL_LEAK_PATTERNS:
        hits = re.findall(pat, body_md)
        if hits:
            errors.append(f"{label}")
            score -= 15

    if word_count < 100:
        errors.append(f"正文字数仅 {word_count} 字，不满足头条首发最低 100 字要求")
        score -= 30

    if image_audit["missing"]:
        errors.append(f"正文引用了不存在的配图文件：{', '.join(image_audit['missing'][:3])}")
        score -= 20

    # 2. 标题与 CTR 门禁
    t_len = len(title.strip())
    if t_len > 30:
        warnings.append(f"标题 {t_len} 字，头条信息流建议 ≤30 字以免截断")
        score -= 6
    has_hook_signal = bool(re.search(r"[0-9！？!?：“”\"%万亿倍]", title))
    if not has_hook_signal:
        warnings.append("标题缺少数字反差或强冲突标点，头条信息流 CTR 偏弱，建议强化痛点/数字钩子")
        score -= 6

    # 3. 精炼字数、首屏钩子与移动端短段节奏门禁（2026-12-19 精炼去AI味标准）
    if 100 <= word_count < 700:
        warnings.append(f"正文字数 {word_count} 字偏短，头条图文建议控制在 900–1,400 字（上限 ≤1,500 字）")
        score -= 6
    elif word_count > 1500:
        warnings.append(f"正文字数 {word_count} 字偏多，头条建议精简到 900–1,400 字以拉高移动端完读率")
        score -= (10 if word_count > 1900 else 6)

    # 3.5 & 4 & 5. 共享人性化写作审查（开启时走 scripts/core/writing_audit.py；关闭总开关时无缝回退原有内联逻辑）
    from core.writing_audit import audit_writing, load_writing_strategy, resolve_writing_profile  # type: ignore

    strategy_cfg = writing_strategy if writing_strategy is not None else load_writing_strategy()
    writing_audit = audit_writing(
        "toutiao",
        title=title,
        body_md=body_md,
        meta=art_data,
        strategy=strategy_cfg,
        has_sources_file=has_sources_file,
    )
    writing_profile = writing_audit.get("profile") or resolve_writing_profile("toutiao", art_data, strategy_cfg)
    if writing_audit.get("enabled"):
        errors.extend(writing_audit.get("errors") or [])
        warnings.extend(writing_audit.get("warnings") or [])
        score -= int(writing_audit.get("deductions") or 0)
    else:
        body_paragraphs = [
            p.strip()
            for p in re.split(r"\n\s*\n", body_md)
            if p.strip()
            and not p.strip().startswith("#")
            and not p.strip().startswith("!")
            and not p.strip().startswith("|")
            and not re.match(r"^([-*]|\d+[.、])\s+", p.strip())
            and p.strip() != "---"
        ]
        if body_paragraphs:
            first_para = _strip_markdown_syntax(body_paragraphs[0])
            if any(re.search(pat, first_para) for pat in PR_OPENING_PATTERNS):
                warnings.append("首段疑似「近日/日前/随着AI发展」式通稿开头，建议改为直给事实或真人聊天口吻")
                score -= 7

        long_paras = [p for p in body_paragraphs if len(_strip_markdown_syntax(p)) > 160]
        if long_paras:
            warnings.append(f"有 {len(long_paras)} 个自然段超过 160 字，建议拆成 2–3 句短段，手机刷起来更轻松")
            score -= 5

        # 4. 去 AI 味硬门禁（八股套话 / 机械排比 / 过度加粗）
        ai_hits: list[str] = []
        for pat, label in AI_FLAVOR_PATTERNS:
            found = re.findall(pat, body_md)
            if found:
                sample = found[0] if isinstance(found[0], str) else found[0][0]
                ai_hits.append(f"{label}「{sample[:14]}」")
        if "首先" in body_md and "其次" in body_md and "最后" in body_md:
            ai_hits.append("机械排比「首先/其次/最后」")
        if "一方面" in body_md and "另一方面" in body_md:
            ai_hits.append("机械对称「一方面/另一方面」")
        if ai_hits:
            warnings.append(f"去AI味提醒：命中 {len(ai_hits)} 处典型AI腔（{'、'.join(ai_hits[:4])}），建议改成口语大白话")
            score -= min(18, 5 * len(ai_hits))

        bold_spans = re.findall(r"\*\*[^*\n]+\*\*", body_md)
        if len(bold_spans) > 8:
            warnings.append(f"正文加粗达 {len(bold_spans)} 处（AI 排版味偏重），建议精简到 ≤8 处，只加粗最关键数字或结论")
            score -= 6

        # 5. 信息密度与信源门禁
        if not str(art_data.get("sourceUrl") or "").strip():
            warnings.append("article.json 未填写 sourceUrl 一手信源链接，建议补齐以便核验事实")
            score -= 4

    if not str(art_data.get("commentHook") or "").strip():
        warnings.append("article.json 未手写专属 commentHook（将回退通用模板），建议写带立场的口语化互动问句")
        score -= 6

    # 6. 全网搜索实图与数量门禁（强制 ≥4 张互联网实图，禁用 AI 绘图）
    img_count = int(image_audit["count"])
    if img_count < 4:
        warnings.append(
            f"正文仅 {img_count} 张配图（硬标准 ≥4 张，需使用互联网搜索的真实官网图/新闻实拍/界面截图，禁用 AI 绘图）"
        )
        score -= (18 if img_count < 2 else 12)

    photos_cfg = art_data.get("photos") if isinstance(art_data.get("photos"), list) else []
    web_photo_names = {
        str(p.get("localName") or "").strip()
        for p in photos_cfg
        if isinstance(p, dict) and (str(p.get("url") or "").strip() or str(p.get("wikiFile") or "").strip())
    }
    if len(web_photo_names) < 4:
        warnings.append(
            f"article.json 的 photos[] 仅登记了 {len(web_photo_names)} 张联网来源实图（建议 ≥4 张写明 url/wikiFile 以便核验无 AI 绘图）"
        )
        score -= 6

    suspected_ai_imgs = [
        d["src"]
        for d in image_audit["details"]
        if d.get("exists")
        and Path(d["src"]).name not in web_photo_names
        and AI_IMAGE_NAME_RE.search(Path(d["src"]).name)
    ]
    if suspected_ai_imgs:
        warnings.append(f"疑似含 AI 生成配图（{', '.join(suspected_ai_imgs[:3])}），头条流程已切换为全网搜索真实图片")
        score -= 10

    if image_audit["lowRes"]:
        warnings.append(f"存在低清配图（宽 <800px）：{', '.join(image_audit['lowRes'][:3])}")
        score -= 8
    if image_audit["extremeVertical"]:
        warnings.append(f"存在超长竖图（高宽比 >2.2，头条信息流易裁残）：{', '.join(image_audit['extremeVertical'][:3])}")
        score -= 6
    if not image_audit["coverOk"]:
        warnings.append("未生成达标 16:9 封面（cover_16x9.png），请配置 cover.bgImage 或 cover.bgUrl")
        score -= 12
    elif cover_layout == "raw_crop":
        warnings.append("当前封面仅做了基础裁切（无主视觉排版），建议配置 cover.h1/h2 或 toutiao_closeup 特写实图")
        score -= 8

    # 7. 语气与术语提醒
    for pat, label in ABSOLUTE_WORD_PATTERNS:
        hits = re.findall(pat, full_text, flags=re.IGNORECASE)
        if hits:
            warnings.append(f"{label}（命中：{', '.join(sorted(set(hits))[:3])}）")
            score -= 4

    jargon_hits = [w for w in GEEK_JARGON_WORDS if re.search(rf"\b{re.escape(w)}\b", full_text, flags=re.IGNORECASE)]
    if jargon_hits:
        warnings.append(f"含偏极客术语（{', '.join(jargon_hits[:4])}），建议头条版补充大白话解释以保完读率")
        score -= 3

    score = max(0, min(100, score))
    if errors:
        grade = "C"
    elif score >= 90:
        grade = "S"
    elif score >= 80:
        grade = "A"
    elif score >= 68:
        grade = "B"
    else:
        grade = "C"

    status = "error" if errors else ("warn" if warnings else "ok")
    return {
        "status": status,
        "qualityScore": score,
        "qualityGrade": grade,
        "errors": errors,
        "warnings": warnings,
        "eligibleForExclusive": len(errors) == 0 and word_count >= 100,
        "writingProfile": writing_profile,
        "writingAuditEnabled": bool(writing_audit.get("enabled")),
        "writingAudit": writing_audit,
    }


def _load_cover_font(kind: str, size: int) -> Any:
    """Load WeChat MP editorial cover fonts (AlibabaPuHuiTi-Heavy / SmileySans / Hiragino)."""
    from PIL import ImageFont  # type: ignore

    candidates: list[tuple[Path, int]] = []
    if kind == "news_heavy":
        candidates = [
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]
    elif kind == "display":
        candidates = [
            (ROOT_DIR / "public/y2d/fonts/SmileySans-Oblique.ttf", 0),
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
        ]
    elif kind == "sans_bold":
        candidates = [
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 2),
            (ROOT_DIR / "scripts/cover/fonts/AlibabaPuHuiTi-Heavy.ttf", 0),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]
    else:
        candidates = [
            (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"), 0),
            (Path("/System/Library/Fonts/PingFang.ttc"), 0),
        ]

    for font_path, idx in candidates:
        if font_path.is_file():
            try:
                return ImageFont.truetype(str(font_path), size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(str(font_path), size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _fit_cover_font(
    draw: Any, text: str, kind: str, max_w: int, start_size: int, min_size: int = 32, stroke_width: int = 0
) -> Any:
    size = start_size
    while size >= min_size:
        font = _load_cover_font(kind, size)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
        if (bbox[2] - bbox[0]) <= max_w:
            return font
        size -= 4
    return _load_cover_font(kind, min_size)


def _composite_fg_portrait(canvas: Any, fg_path: Path, right_x: int = 640) -> None:
    """Composite a foreground portrait/subject onto the right half with soft horizontal feathering."""
    from PIL import Image, ImageDraw  # type: ignore

    W, H = canvas.size
    with Image.open(fg_path) as raw_fg:
        fg = raw_fg.convert("RGB")
        fw, fh = fg.size
        fg = fg.crop((0, 0, fw, int(fh * 0.90)))
        tw = int(fg.width * (H / max(1, fg.height)))
        fg = fg.resize((tw, H), Image.Resampling.LANCZOS)
    mask = Image.new("L", (tw, H), 255)
    md = ImageDraw.Draw(mask)
    fl = max(1, int(tw * 0.36))
    fr = max(1, int(tw * 0.18))
    for x in range(fl):
        md.line([(x, 0), (x, H)], fill=int(255 * (x / fl) ** 1.4))
    for x in range(tw - fr, tw):
        md.line([(x, 0), (x, H)], fill=int(255 * ((tw - x) / fr) ** 1.4))
    paste_x = min(max(right_x, W - tw), W - int(tw * 0.55))
    canvas.paste(fg.convert("RGBA"), (paste_x, 0), mask)


def _render_reuters_editorial_16x9(
    src_path: Path | None, fg_path: Path | None, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """WeChat MP's proven reuters_editorial style natively at 1280x720 (16:9), with optional fgImage portrait."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps  # type: ignore

    W, H = 1280, 720
    focus_x = float(cover_cfg.get("focusX", 0.72))
    focus_y = float(cover_cfg.get("focusY", 0.45))

    hero_bg = src_path or fg_path
    if hero_bg and hero_bg.is_file():
        with Image.open(hero_bg) as raw:
            bg = ImageOps.fit(
                raw.convert("RGB"),
                (W, H),
                method=Image.Resampling.LANCZOS,
                centering=(focus_x, focus_y),
            )
        bg = ImageEnhance.Contrast(bg).enhance(1.10)
        bg = ImageEnhance.Brightness(bg).enhance(0.88)
        bg = ImageEnhance.Color(bg).enhance(1.06)
    else:
        bg = Image.new("RGB", (W, H), (14, 18, 28))

    canvas = bg.convert("RGBA")
    if fg_path and fg_path.is_file() and src_path and fg_path.resolve() != src_path.resolve():
        _composite_fg_portrait(canvas, fg_path, right_x=680)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    grad_w = int(W * 0.82)
    for x in range(grad_w):
        t = 1.0 - (x / float(grad_w))
        alpha = int(244 * (t ** 1.15))
        odraw.line([(x, 0), (x, H)], fill=(11, 15, 25, alpha))
    canvas = Image.alpha_composite(canvas, overlay)

    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vig)
    vig_top = int(H * 0.72)
    for y in range(vig_top, H):
        t = (y - vig_top) / float(H - vig_top)
        alpha = int(145 * (t ** 1.4))
        vdraw.line([(0, y), (W, y)], fill=(8, 12, 22, alpha))
    vdraw.rectangle([0, 0, 480, 10], fill=(239, 68, 68, 255))
    canvas = Image.alpha_composite(canvas, vig)
    draw = ImageDraw.Draw(canvas)

    px = 68
    badge = str(cover_cfg.get("badge") or "深度拆解 · AI 实战科普").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or title[10:20]).strip()
    h1_color = str(cover_cfg.get("h1Color") or "#FFFFFF").strip()
    h2_color = str(cover_cfg.get("h2Color") or "#FBBF24").strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    ky = 78
    draw.rectangle([px, ky, px + 8, ky + 36], fill=(239, 68, 68, 255))
    f_badge = _fit_cover_font(draw, badge, "news_heavy", 820, 28, 20)
    draw.text((px + 22, ky + 2), badge, font=f_badge, fill="#FCA5A5")

    y_cur = 150
    f_h1 = _fit_cover_font(draw, h1, "news_heavy", 900, 104, 58)
    draw.text((px + 4, y_cur + 5), h1, font=f_h1, fill=(0, 0, 0, 215))
    draw.text((px, y_cur), h1, font=f_h1, fill=h1_color)
    b1 = draw.textbbox((px, y_cur), h1, font=f_h1)
    y_cur = b1[3] + 24

    if h2:
        f_h2 = _fit_cover_font(draw, h2, "news_heavy", 920, 110, 62)
        draw.text((px + 4, y_cur + 5), h2, font=f_h2, fill=(0, 0, 0, 225))
        draw.text((px, y_cur), h2, font=f_h2, fill=h2_color)
        b2 = draw.textbbox((px, y_cur), h2, font=f_h2)
        y_cur = b2[3] + 34
    else:
        y_cur += 20

    draw.rectangle([px, y_cur, px + 100, y_cur + 6], fill=(239, 68, 68, 255))
    y_cur += 28

    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 900, 34, 24)
        draw.text((px + 2, y_cur + 3), sub, font=f_sub, fill=(0, 0, 0, 185))
        draw.text((px, y_cur), sub, font=f_sub, fill="#E2E8F0")

    f_brand = _load_cover_font("sans_reg", 24)
    draw.text((px, H - 58), brand, font=f_brand, fill="#94A3B8")

    canvas.convert("RGB").save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_canva_blue_white_16x9(
    src_path: Path | None, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """WeChat MP's canva_minimal_blue_white style natively at 1280x720 (16:9)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps  # type: ignore

    W, H = 1280, 720
    canvas = Image.new("RGBA", (W, H), (244, 248, 255, 255))
    draw = ImageDraw.Draw(canvas)
    for x in range(W):
        t = x / float(W)
        r = int(244 - 24 * t)
        g = int(248 - 13 * t)
        b = 255
        draw.line([(x, 0), (x, H)], fill=(r, g, b, 255))

    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    dd.ellipse([W - 360, -140, W + 120, 340], fill=(59, 130, 246, 26))
    dd.ellipse([-120, H - 220, 240, H + 140], fill=(96, 165, 250, 24))
    for gx in range(64, 210, 20):
        for gy in range(38, 86, 20):
            dd.ellipse([gx, gy, gx + 4, gy + 4], fill=(37, 99, 235, 45))
    canvas = Image.alpha_composite(canvas, deco)

    card_x, card_y, card_w, card_h = 720, 92, 496, 536
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [card_x + 8, card_y + 14, card_x + card_w + 8, card_y + card_h + 14],
        radius=26,
        fill=(15, 23, 42, 45),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    canvas = Image.alpha_composite(canvas, shadow)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [card_x, card_y, card_x + card_w, card_y + card_h],
        radius=24,
        fill=(255, 255, 255, 255),
    )
    if src_path and src_path.is_file():
        pad = 12
        inner_w, inner_h = card_w - pad * 2, card_h - pad * 2
        with Image.open(src_path) as raw:
            photo = ImageOps.fit(raw.convert("RGB"), (inner_w, inner_h), method=Image.Resampling.LANCZOS)
        mask = Image.new("L", (inner_w, inner_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, inner_w, inner_h], radius=16, fill=255)
        canvas.paste(photo, (card_x + pad, card_y + pad), mask)

    px = 64
    badge = str(cover_cfg.get("badge") or "AI 实战拆解").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or title[10:20]).strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    cta = str(cover_cfg.get("cta") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    f_badge = _load_cover_font("sans_bold", 24)
    bb = draw.textbbox((0, 0), badge, font=f_badge)
    bw = bb[2] - bb[0]
    draw.rounded_rectangle([px, 96, px + bw + 36, 144], radius=24, fill=(37, 99, 235, 255))
    draw.text((px + 18, 108), badge, font=f_badge, fill="#FFFFFF")

    y_cur = 182
    f_h1 = _fit_cover_font(draw, h1, "display", 620, 88, 52)
    draw.text((px, y_cur), h1, font=f_h1, fill="#0F172A")
    y_cur = draw.textbbox((px, y_cur), h1, font=f_h1)[3] + 20

    if h2:
        f_h2 = _fit_cover_font(draw, h2, "display", 620, 92, 54)
        draw.text((px, y_cur), h2, font=f_h2, fill="#2563EB")
        y_cur = draw.textbbox((px, y_cur), h2, font=f_h2)[3] + 30

    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 620, 30, 22)
        draw.text((px, y_cur), sub, font=f_sub, fill="#475569")
        y_cur += 54

    if cta:
        f_cta = _load_cover_font("sans_bold", 24)
        cb = draw.textbbox((0, 0), cta[:20], font=f_cta)
        cw = cb[2] - cb[0]
        draw.rounded_rectangle(
            [px, min(y_cur + 8, H - 134), px + cw + 44, min(y_cur + 56, H - 86)],
            radius=24,
            fill=(29, 78, 216, 255),
        )
        draw.text((px + 22, min(y_cur + 20, H - 122)), cta[:20], font=f_cta, fill="#FFFFFF")

    f_brand = _load_cover_font("sans_reg", 22)
    draw.text((px, H - 56), brand, font=f_brand, fill="#64748B")

    canvas.convert("RGB").save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_tech_blue_card_16x9(
    src_path: Path | None, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """WeChat MP's tech_blue_card style (deep tech-blue gradient + crisp screenshot card + cyan pills) at 1280x720."""
    from PIL import Image, ImageDraw, ImageOps  # type: ignore

    W, H = 1280, 720
    canvas = Image.new("RGB", (W, H), (15, 23, 42))
    draw = ImageDraw.Draw(canvas)
    for y in range(H):
        r = y / float(H)
        col = (int(18 - 8 * r), int(52 - 34 * r), int(120 - 88 * r))
        draw.line([(0, y), (W, y)], fill=col)

    card_x, card_y, card_w, card_h = 668, 86, 554, 548
    draw.rounded_rectangle(
        [card_x - 4, card_y - 4, card_x + card_w + 4, card_y + card_h + 4],
        radius=26,
        fill="#FFFFFF",
        outline="#60A5FA",
        width=3,
    )
    if src_path and src_path.is_file():
        with Image.open(src_path) as raw:
            fit_img = ImageOps.fit(raw.convert("RGB"), (card_w, card_h), method=Image.Resampling.LANCZOS).convert("RGBA")
        mask = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, card_w, card_h], radius=22, fill=255)
        canvas.paste(fit_img, (card_x, card_y), mask)

    px = 60
    badge_l = str(cover_cfg.get("badge") or "像素级深度实测").strip()
    badge_r = str(cover_cfg.get("badgeRight") or "真实跑分对比").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or title[10:20]).strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    f_b1 = _load_cover_font("sans_bold", 23)
    tb1 = draw.textbbox((0, 0), badge_l[:14], font=f_b1)
    w1 = (tb1[2] - tb1[0]) + 36
    draw.rounded_rectangle([px, 98, px + w1, 144], radius=23, fill="#22D3EE")
    draw.text((px + 18, 108), badge_l[:14], font=f_b1, fill="#0F172A")

    if badge_r:
        x2 = px + w1 + 14
        tb2 = draw.textbbox((0, 0), badge_r[:14], font=f_b1)
        w2 = (tb2[2] - tb2[0]) + 34
        if x2 + w2 <= 640:
            draw.rounded_rectangle([x2, 98, x2 + w2, 144], radius=23, fill="#1E3A8A", outline="#60A5FA", width=2)
            draw.text((x2 + 17, 108), badge_r[:14], font=f_b1, fill="#E0F2FE")

    y_cur = 186
    f_h1 = _fit_cover_font(draw, h1, "news_heavy", 580, 92, 52)
    draw.text((px, y_cur), h1, font=f_h1, fill=str(cover_cfg.get("h1Color") or "#FFFFFF"))
    y_cur = draw.textbbox((px, y_cur), h1, font=f_h1)[3] + 22

    if h2:
        f_h2 = _fit_cover_font(draw, h2, "news_heavy", 580, 92, 52)
        draw.text((px, y_cur), h2, font=f_h2, fill=str(cover_cfg.get("h2Color") or "#38BDF8"))
        y_cur = draw.textbbox((px, y_cur), h2, font=f_h2)[3] + 34

    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 580, 30, 22)
        draw.text((px, y_cur), sub, font=f_sub, fill="#CBD5E1")

    f_brand = _load_cover_font("sans_reg", 22)
    draw.text((px, H - 56), brand, font=f_brand, fill="#94A3B8")

    canvas.save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_official_showcase_16x9(
    src_path: Path | None, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """Keep bright official press visual clear at top, overlay high-contrast dark card + neon-yellow accents below."""
    from PIL import Image, ImageDraw, ImageOps  # type: ignore

    W, H = 1280, 720
    if src_path and src_path.is_file():
        with Image.open(src_path) as raw:
            bg = ImageOps.fit(raw.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS, centering=(0.5, 0.25))
    else:
        bg = Image.new("RGB", (W, H), (241, 245, 249))

    canvas = bg.convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(int(H * 0.52), H):
        ratio = (y - int(H * 0.52)) / float(H - int(H * 0.52))
        od.line([(0, y), (W, y)], fill=(10, 15, 28, int(145 * (ratio ** 1.25))))

    card_box = [56, 368, 920, 682]
    od.rounded_rectangle([card_box[0] + 6, card_box[1] + 8, card_box[2] + 6, card_box[3] + 8], radius=24, fill=(0, 0, 0, 115))
    od.rounded_rectangle(card_box, radius=24, fill=(11, 18, 32, 242), outline=(255, 230, 0, 255), width=4)
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    badge = str(cover_cfg.get("badge") or "官方实测 · 核心亮点").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or title[10:20]).strip()
    sub = str(cover_cfg.get("sub") or "").strip()

    f_tag = _load_cover_font("sans_bold", 24)
    tb = draw.textbbox((0, 0), badge[:22], font=f_tag)
    tw_badge = (tb[2] - tb[0]) + 40
    draw.rounded_rectangle([84, 342, min(880, 84 + tw_badge), 390], radius=24, fill="#FFE600", outline="#0B1220", width=3)
    draw.text((104, 353), badge[:22], font=f_tag, fill="#111827")

    draw.rounded_rectangle([84, 412, 96, 598], radius=6, fill="#FFE600")
    f_h1 = _fit_cover_font(draw, h1, "news_heavy", 770, 78, 48)
    draw.text((116, 408), h1, font=f_h1, fill=str(cover_cfg.get("h1Color") or "#FFFFFF"))
    if h2:
        f_h2 = _fit_cover_font(draw, h2, "news_heavy", 770, 78, 48)
        draw.text((116, 502), h2, font=f_h2, fill=str(cover_cfg.get("h2Color") or "#FFE600"))
    if sub:
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 780, 26, 20)
        draw.text((88, 622), sub, font=f_sub, fill="#CBD5E1")

    canvas.save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_pitfall_guide_16x9(
    src_path: Path | None, fg_path: Path | None, cover_cfg: dict[str, Any], title: str, dest: Path
) -> str:
    """WeChat MP's pitfall_guide style (dark backdrop + red alert badge + bold stroked white/yellow text) at 1280x720."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps  # type: ignore

    W, H = 1280, 720
    if src_path and src_path.is_file():
        with Image.open(src_path) as raw:
            bg = ImageOps.fit(raw.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=2))).enhance(0.45)
    else:
        bg = Image.new("RGB", (W, H), (22, 12, 16))

    canvas = bg.convert("RGBA")
    if fg_path and fg_path.is_file():
        _composite_fg_portrait(canvas, fg_path, right_x=720)

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for x in range(int(W * 0.78)):
        t = 1.0 - (x / float(W * 0.78))
        od.line([(x, 0), (x, H)], fill=(18, 9, 12, int(215 * (t ** 1.15))))
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    px = 68
    badge = str(cover_cfg.get("badge") or "硬核避坑 · 实测清单").strip()
    h1 = str(cover_cfg.get("h1") or title[:10]).strip()
    h2 = str(cover_cfg.get("h2") or title[10:20]).strip()
    sub = str(cover_cfg.get("sub") or "").strip()
    brand = str(cover_cfg.get("brand") or "Leohang · AI 实战科普").strip()

    f_tag = _load_cover_font("sans_bold", 26)
    tb = draw.textbbox((0, 0), badge[:20], font=f_tag)
    tw_b = (tb[2] - tb[0]) + 44
    draw.rounded_rectangle([px, 76, min(920, px + tw_b), 128], radius=26, fill="#EF4444", outline="#FCA5A5", width=3)
    draw.text((px + 22, 88), badge[:20], font=f_tag, fill="#FFFFFF")

    draw.rounded_rectangle([px, 180, px + 12, 434], radius=6, fill="#EF4444")

    def _draw_stroked(xy: tuple[int, int], txt: str, fn: Any, col: str) -> None:
        draw.text((xy[0] + 4, xy[1] + 5), txt, font=fn, fill="#000000", stroke_width=5, stroke_fill="#000000")
        draw.text(xy, txt, font=fn, fill=col, stroke_width=5, stroke_fill="#000000")

    f_h1 = _fit_cover_font(draw, h1, "news_heavy", 860, 96, 54, stroke_width=5)
    _draw_stroked((px + 30, 178), h1, f_h1, str(cover_cfg.get("h1Color") or "#FFFFFF"))
    if h2:
        f_h2 = _fit_cover_font(draw, h2, "news_heavy", 860, 96, 54, stroke_width=5)
        _draw_stroked((px + 30, 306), h2, f_h2, str(cover_cfg.get("h2Color") or "#FFE600"))

    if sub:
        draw.rounded_rectangle([px, 488, 960, 558], radius=16, fill="#18090B", outline="#F87171", width=3)
        f_sub = _fit_cover_font(draw, sub, "sans_bold", 840, 30, 22)
        draw.text((px + 24, 508), sub, font=f_sub, fill="#FFFFFF")

    f_brand = _load_cover_font("sans_reg", 22)
    draw.text((px, H - 56), brand, font=f_brand, fill="#CBD5E1")

    canvas.save(dest, format="PNG", optimize=True)
    return str(dest)


def _render_toutiao_closeup_16x9(
    src_path: Path, cover_cfg: dict[str, Any], dest: Path
) -> str:
    """Toutiao single-image right-thumbnail mode (1280x720): ultra-crisp close-up subject, zero cluttered text."""
    from PIL import Image, ImageEnhance, ImageOps  # type: ignore

    W, H = 1280, 720
    focus_x = float(cover_cfg.get("focusX", 0.5))
    focus_y = float(cover_cfg.get("focusY", 0.5))
    with Image.open(src_path) as raw:
        im = ImageOps.fit(
            raw.convert("RGB"),
            (W, H),
            method=Image.Resampling.LANCZOS,
            centering=(focus_x, focus_y),
        )
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Sharpness(im).enhance(1.12)
    im.save(dest, format="PNG", optimize=True)
    return str(dest)


def _build_cover_16x9(slug: str, art_dir: Path, art_data: dict[str, Any], out_dir: Path) -> tuple[str | None, str]:
    """Create a 1280x720 (16:9) Toutiao cover (supports toutiao_closeup + all 5 WeChat MP editorial layouts)."""
    cover_cfg = art_data.get("cover") if isinstance(art_data.get("cover"), dict) else {}
    track = str(art_data.get("track") or "bigtech_capital").strip()
    style = str(cover_cfg.get("style") or ("model_review" if track == "ai_tools_config" else "bigtech_editorial")).strip()

    bg_ref = str(cover_cfg.get("bgImage") or "").strip()
    bg_url = str(cover_cfg.get("bgUrl") or "").strip()
    src_path: Path | None = (art_dir / bg_ref) if bg_ref and (art_dir / bg_ref).is_file() else None
    if src_path is None and bg_url:
        target_rel = bg_ref if bg_ref else "assets/official-cover-bg.png"
        src_path = _fetch_cover_url(bg_url, (art_dir / target_rel).resolve())

    if src_path is None:
        assets_dir = art_dir / "assets"
        if assets_dir.is_dir():
            for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
                found = sorted(assets_dir.glob(ext))
                if found:
                    src_path = found[0]
                    break

    fg_ref = str(cover_cfg.get("fgImage") or "").strip()
    fg_path: Path | None = (art_dir / fg_ref) if fg_ref and (art_dir / fg_ref).is_file() else None

    if src_path is None and fg_path is None and not str(cover_cfg.get("h1") or "").strip():
        return None, "none"

    dest = out_dir / "cover_16x9.png"
    layout = str(cover_cfg.get("layout") or "").strip().lower()
    title = str(art_data.get("title") or slug).strip()

    if not layout and style == "model_review" and src_path is not None:
        try:
            from PIL import Image  # type: ignore

            with Image.open(src_path) as raw_check:
                small = raw_check.convert("RGB").resize((64, 36)).convert("L")
                pixels = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
                if sum(pixels) / max(1, len(pixels)) > 165:
                    layout = "official_showcase"
        except Exception:
            pass

    if not layout:
        if style == "toutiao_closeup" or (src_path is not None and not str(cover_cfg.get("h1") or "").strip()):
            layout = "toutiao_closeup"
        elif style == "pitfall_guide":
            layout = "pitfall_guide"
        elif style == "model_review":
            layout = "canva_minimal_blue_white"
        else:
            layout = "reuters_editorial"

    try:
        if layout == "toutiao_closeup" and src_path is not None:
            return _render_toutiao_closeup_16x9(src_path, cover_cfg, dest), "toutiao_closeup"
        if layout in ("reuters_editorial", "news_red_gold_headline", "bigtech_editorial"):
            return _render_reuters_editorial_16x9(src_path, fg_path, cover_cfg, title, dest), "reuters_editorial"
        if layout in ("canva_minimal_blue_white", "canva_blue_white"):
            return _render_canva_blue_white_16x9(src_path, cover_cfg, title, dest), "canva_minimal_blue_white"
        if layout == "tech_blue_card":
            return _render_tech_blue_card_16x9(src_path, cover_cfg, title, dest), "tech_blue_card"
        if layout == "official_showcase":
            return _render_official_showcase_16x9(src_path, cover_cfg, title, dest), "official_showcase"
        if layout == "pitfall_guide":
            return _render_pitfall_guide_16x9(src_path, fg_path, cover_cfg, title, dest), "pitfall_guide"

        if src_path is not None:
            return _render_toutiao_closeup_16x9(src_path, cover_cfg, dest), "toutiao_closeup"
        return None, "none"
    except Exception:
        return None, "error"


def _inline_md_to_html(text: str) -> str:
    import html as _html

    esc = _html.escape(text)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def _parse_md_blocks(md: str) -> list[dict[str, Any]]:
    """Parse clean Toutiao markdown into structured blocks (headings, paragraphs, lists, tables, images)."""
    blocks: list[dict[str, Any]] = []
    lines = md.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i].rstrip()
        stripped = raw.strip()
        if not stripped or stripped == "---":
            i += 1
            continue
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            blocks.append({"type": "image", "alt": img_m.group(1).strip(), "src": img_m.group(2).strip()})
            i += 1
            continue
        h_m = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if h_m:
            blocks.append({"type": "heading", "level": len(h_m.group(1)), "text": h_m.group(2).strip()})
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(row_cells)
                i += 1
            blocks.append({"type": "table", "headers": headers, "rows": rows})
            continue
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            blocks.append({"type": "ul", "items": items})
            continue
        if re.match(r"^\d+[.、]\s*", stripped):
            items = []
            while i < n and re.match(r"^\d+[.、]\s*", lines[i].strip()):
                items.append(re.sub(r"^\d+[.、]\s*", "", lines[i].strip()))
                i += 1
            blocks.append({"type": "ol", "items": items})
            continue
        para_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt == "---"
                or nxt.startswith("#")
                or nxt.startswith("|")
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+[.、]\s*", nxt)
                or re.match(r"^!\[", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        blocks.append({"type": "p", "text": " ".join(para_lines)})
    return blocks


def _render_clean_toutiao_html(blocks: list[dict[str, Any]]) -> str:
    """Render ultra-clean semantic HTML (zero bg/font colors) for direct rich-text paste into mp.toutiao.com."""
    out: list[str] = []
    for b in blocks:
        t = b["type"]
        if t == "heading":
            lvl = min(max(int(b["level"]), 2), 3)
            out.append(f"<h{lvl}>{_inline_md_to_html(b['text'])}</h{lvl}>")
        elif t == "p":
            out.append(f"<p>{_inline_md_to_html(b['text'])}</p>")
        elif t == "ul":
            lis = "".join(f"<li>{_inline_md_to_html(it)}</li>" for it in b["items"])
            out.append(f"<ul>{lis}</ul>")
        elif t == "ol":
            lis = "".join(f"<li>{_inline_md_to_html(it)}</li>" for it in b["items"])
            out.append(f"<ol>{lis}</ol>")
        elif t == "table":
            ths = "".join(f"<th>{_inline_md_to_html(c)}</th>" for c in b["headers"])
            trs = ""
            for r in b["rows"]:
                tds = "".join(f"<td>{_inline_md_to_html(c)}</td>" for c in r)
                trs += f"<tr>{tds}</tr>"
            out.append(f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>")
        elif t == "image":
            out.append(f"<p>【插入配图：{b['src']}】</p>")
    return "\n".join(out)


def _add_formatted_runs(para: Any, text: str) -> None:
    """Split inline **bold** segments into native python-docx bold runs."""
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = para.add_run(part[2:-2])
            run.bold = True
        else:
            clean = re.sub(r"^\*([^*]+)\*$", r"\1", part)
            para.add_run(clean)


def _build_toutiao_docx(blocks: list[dict[str, Any]], art_dir: Path, dest: Path) -> str | None:
    """Build a clean native .docx file ready for Toutiao's '文档导入' (headings, bold, lists, tables, images)."""
    try:
        from docx import Document  # type: ignore
        from docx.shared import Inches  # type: ignore
    except Exception:
        return None

    doc = Document()
    for b in blocks:
        t = b["type"]
        if t == "heading":
            lvl = min(max(int(b["level"]), 1), 3)
            doc.add_heading(re.sub(r"\*\*([^*]+)\*\*", r"\1", b["text"]), level=lvl)
        elif t == "p":
            p = doc.add_paragraph()
            _add_formatted_runs(p, b["text"])
        elif t == "ul":
            for it in b["items"]:
                p = doc.add_paragraph(style="List Bullet")
                _add_formatted_runs(p, it)
        elif t == "ol":
            for it in b["items"]:
                p = doc.add_paragraph(style="List Number")
                _add_formatted_runs(p, it)
        elif t == "table":
            headers = b["headers"]
            rows = b["rows"]
            cols = max(len(headers), max((len(r) for r in rows), default=0))
            if cols > 0:
                tbl = doc.add_table(rows=1 + len(rows), cols=cols)
                for ci, h_text in enumerate(headers[:cols]):
                    cell_p = tbl.rows[0].cells[ci].paragraphs[0]
                    run = cell_p.add_run(re.sub(r"\*\*([^*]+)\*\*", r"\1", h_text))
                    run.bold = True
                for ri, r in enumerate(rows, start=1):
                    for ci, cell_text in enumerate(r[:cols]):
                        cell_p = tbl.rows[ri].cells[ci].paragraphs[0]
                        _add_formatted_runs(cell_p, cell_text)
        elif t == "image":
            img_path = (art_dir / b["src"]).resolve()
            if img_path.is_file():
                try:
                    doc.add_picture(str(img_path), width=Inches(5.8))
                except Exception:
                    doc.add_paragraph(f"【插入配图：{b['src']}】")
            else:
                doc.add_paragraph(f"【插入配图：{b['src']}】")
    doc.save(str(dest))
    return str(dest)


def export_toutiao_bundle(slug: str) -> dict[str, Any]:
    art_dir = TOUTIAO_ARTICLES_DIR / slug
    if not (art_dir / "article.json").is_file() and (ARTICLES_DIR / slug / "article.json").is_file():
        art_dir = ARTICLES_DIR / slug
    art_json_path = art_dir / "article.json"
    md_path = art_dir / "article.md"

    if not art_json_path.is_file():
        raise FileNotFoundError(f"找不到头条文章配置文件：{art_json_path}")

    art_data = json.loads(art_json_path.read_text(encoding="utf-8"))
    raw_md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    title = str(art_data.get("title") or slug).strip()
    digest = str(art_data.get("digest") or "").strip()
    custom_comment_hook = str(art_data.get("commentHook") or "").strip()

    # Reuse WeChat MP cover_builder photo sync for Wikimedia Commons & official hero visuals
    photos_cfg = art_data.get("photos")
    downloaded_photos: list[str] = []
    if isinstance(photos_cfg, list) and photos_cfg:
        downloaded_photos = _sync_real_photos(art_dir, photos_cfg)

    out_dir = OUT_TOUTIAO_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    final_md, images, plain_text = _clean_markdown_for_toutiao(
        raw_md, title, slug, custom_comment_hook=custom_comment_hook
    )
    blocks = _parse_md_blocks(final_md)
    article_html = _render_clean_toutiao_html(blocks)
    docx_dest = out_dir / "article_toutiao.docx"
    docx_path = _build_toutiao_docx(blocks, art_dir, docx_dest)

    word_count = _count_cn_words(final_md)
    comment_hook = custom_comment_hook or _build_comment_hook(title, raw_md)
    alt_titles = _generate_alt_titles(title, digest)
    weitoutiao_text = _build_weitoutiao_note(title, digest, final_md, images, comment_hook)
    cover_path, cover_layout = _build_cover_16x9(slug, art_dir, art_data, out_dir)
    image_audit = _audit_images(art_dir, images, cover_path)
    src_file = art_dir / "sources.md"
    has_sources_file = src_file.is_file() and bool(src_file.read_text(encoding="utf-8").strip())
    compliance = _audit_compliance(
        title,
        final_md,
        word_count,
        art_data,
        image_audit,
        cover_layout,
        has_sources_file=has_sources_file,
    )

    (out_dir / "article_toutiao.md").write_text(final_md, encoding="utf-8")
    (out_dir / "article_toutiao.txt").write_text(plain_text, encoding="utf-8")
    (out_dir / "article_toutiao.html").write_text(article_html, encoding="utf-8")
    (out_dir / "weitoutiao_note.txt").write_text(weitoutiao_text, encoding="utf-8")

    exported_at = _now_bjt_str()
    bundle: dict[str, Any] = {
        "slug": slug,
        "exportedAtBjt": exported_at,
        "title": title,
        "altTitles": alt_titles,
        "digest": digest,
        "wordCount": word_count,
        "imageCount": len(images),
        "images": images,
        "downloadedPhotos": downloaded_photos,
        "imageAudit": image_audit,
        "coverLayout": cover_layout,
        "hasCover16x9": bool(cover_path),
        "cover16x9Path": cover_path or "",
        "cover16x9Url": f"/media/out-toutiao/{slug}/cover_16x9.png" if cover_path else None,
        "hasDocx": bool(docx_path),
        "docxPath": docx_path or "",
        "docxUrl": f"/media/out-toutiao/{slug}/article_toutiao.docx" if docx_path else None,
        "commentHook": comment_hook,
        "writingProfile": compliance.get("writingProfile", "toutiao_news_v1"),
        "qualityScore": compliance["qualityScore"],
        "qualityGrade": compliance["qualityGrade"],
        "compliance": compliance,
        "articleMarkdown": final_md,
        "articlePlain": plain_text,
        "articleHtml": article_html,
        "weitoutiaoText": weitoutiao_text,
        "outDir": str(out_dir),
    }
    (out_dir / "publish_bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return bundle


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1].strip() in ("-h", "--help"):
        print("Usage: python3 scripts/toutiao/export.py <slug>")
        return 0 if (len(sys.argv) >= 2 and sys.argv[1].strip() in ("-h", "--help")) else 1
    slug = sys.argv[1].strip()
    bundle = export_toutiao_bundle(slug)
    comp = bundle["compliance"]
    print(f"✅ 头条发布包已导出：out/toutiao/{slug}/")
    print(f"   Word 导入文档：{'article_toutiao.docx (可直接点头条「文档导入」)' if bundle['hasDocx'] else '未生成'}")
    print(f"   标题：{bundle['title']}")
    print(
        f"   字数：{bundle['wordCount']} 字 | 配图：{bundle['imageCount']} 张 | "
        f"16:9 封面：{bundle['coverLayout'] if bundle['hasCover16x9'] else '未生成'}"
    )
    print(
        f"   质量评分：{comp['qualityScore']}/100 ({comp['qualityGrade']}) | "
        f"合规状态：{comp['status']}（{len(comp['errors'])} 阻断 / {len(comp['warnings'])} 提醒）"
    )
    for e in comp["errors"]:
        print(f"   ❌ {e}")
    for w in comp["warnings"]:
        print(f"   ⚠️ {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
