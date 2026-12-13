"""Douyin and WeChat Channels publish-copy generator and tag/title helpers."""

import json
import re
from pathlib import Path

from .validator import _BAD_TAG_KEYWORDS, _detect_content_track, _is_slug_like_tag


def merge_timeline_for_publish_info(sp: Path) -> tuple[dict, str]:
    """Merge timeline frame timestamps into script.json metadata for publish-info generation."""
    is_tl = sp.name == "timeline.json"
    script_src = (sp.parent / "script.json") if (is_tl and (sp.parent / "script.json").is_file()) else sp
    tl = sp if is_tl else (sp.parent / "timeline.json")
    ep_data = json.loads(script_src.read_text(encoding="utf-8"))
    if tl.is_file() and tl != script_src:
        tl_data = json.loads(tl.read_text(encoding="utf-8"))
        for k in ("totalDurationSec", "totalDurationInFrames", "durationInFrames"):
            if k in tl_data:
                ep_data[k] = tl_data[k]
        tl_scenes = tl_data.get("scenes") or []
        tl_by_id = {str(s.get("id")): s for s in tl_scenes if isinstance(s, dict) and s.get("id")}
        for idx, sc in enumerate(ep_data.get("scenes") or []):
            if not isinstance(sc, dict):
                continue
            sid = str(sc.get("id") or "")
            tl_sc = tl_by_id.get(sid) if sid else (
                tl_scenes[idx] if idx < len(tl_scenes) and isinstance(tl_scenes[idx], dict) else None
            )
            if isinstance(tl_sc, dict):
                for k in ("durationInFrames", "startFrame", "durationInSeconds"):
                    if k in tl_sc:
                        sc[k] = tl_sc[k]
    slug = ep_data.get("slug") or script_src.parent.name
    ep_data["slug"] = slug
    return ep_data, slug


def _truncate_text(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip("，。！？、；：|｜ ")


def _infer_tags(episode: dict) -> list[str]:
    """优先使用 script.json 中的 tags（自动清洗英文 slug / 劝退标签 / 跨垂类污染）；否则按赛道自动匹配精准中文标签。"""
    track = _detect_content_track(episode)
    slug_val = str(episode.get("slug", ""))

    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in episode.get("tags") or []:
        t = re.sub(r"\s+", "", str(raw).lstrip("#"))
        tl = t.lower()
        if not t or tl in seen:
            continue
        if _is_slug_like_tag(t, slug_val):
            continue
        if any(bad in tl for bad in _BAD_TAG_KEYWORDS):
            continue
        if track not in ("ai_frontier", "ai_tools") and tl in ("ai", "人工智能"):
            continue
        seen.add(tl)
        cleaned.append(t)

    if cleaned:
        return cleaned

    if track == "history_deep":
        return ["历史科普", "中国历史", "古代战役", "硬核历史", "涨知识"]
    if track == "ai_tools":
        return ["GitHub", "开源项目", "AI工具", "效率神器", "人工智能"]
    if track == "ai_frontier":
        return ["硬核科普", "人工智能", "科技前沿", "大模型", "涨知识"]
    return ["硬核科普", "冷知识", "涨知识", "万物皆可科普", "科普一下"]


def write_douyin_publish_info(episode: dict, ep_out_dir: Path) -> Path:
    """生成同时适配「抖音创作者中心」与「微信视频号」的差异化发布配置、合规标题、净化标签与视频章节。"""
    title = str(episode.get("title", "")).strip()
    topic = str(episode.get("topic", title)).strip()
    fps = int(episode.get("fps") or 30)
    track = _detect_content_track(episode)

    # 微信视频号短标题严格限制 6~16 字（剔除不支持标点并折叠多余空格）
    raw_short = str(episode.get("shortTitle") or title).strip()
    clean_short = re.sub(r"[！!，,。、？?：:；;\"'“”‘’（）()【】\[\]]", " ", raw_short)
    clean_short = re.sub(r"\s+", " ", clean_short).strip()
    wechat_short = _truncate_text(clean_short, 16)

    # 抖音作品标题严格限制 ≤30 字（仅生成唯一主标题，彻底移除容易误选的方案 B 营销后缀标题）
    if len(title) >= 16:
        douyin_title = _truncate_text(title, 30)
    else:
        douyin_title = _truncate_text(f"{title}：{topic.split('：')[-1]}" if "：" in topic else title, 30)
        if len(douyin_title) < 16 and topic != title:
            douyin_title = _truncate_text(f"{title}｜{topic}", 30)

    tags = _infer_tags(episode)
    douyin_tags_str = "".join(f"#{t} " for t in tags[:5])
    wechat_tags_str = "".join(f"#{t} " for t in tags[:5])

    collection_map = {
        "history_deep": "硬核历史复盘",
        "ai_tools": "GitHub开源AI神器",
        "ai_frontier": "AI前沿硬核拆解",
        "extreme_science": "极端物理与冷知识奇观",
    }
    share_hook_map = {
        "history_deep": "转给喜欢读历史的朋友，看看这场仗有多反常识！",
        "ai_tools": "先点赞收藏防走丢，转给天天加班的同事用上这个免费开源神器！",
        "ai_frontier": "转发给关心 AI 趋势的朋友，1分钟跟上最新进展！",
        "extreme_science": "转给身边好奇心爆棚的朋友，考考他知不知道这个冷知识！",
    }
    default_question_map = {
        "history_deep": f"如果换作你是指挥官，面对「{wechat_short}」这一局你会怎么打？",
        "ai_tools": "这个开源神器你最想拿来自动化什么软件？需要 GitHub 项目地址的评论区打【开源】！",
        "ai_frontier": f"关于「{wechat_short}」，你觉得是里程碑还是新风险？选一边聊聊！",
        "extreme_science": f"你以前是不是也被电影骗了？关于「{wechat_short}」你最意外哪一点？",
    }

    checklist: list[str] = []
    questions: list[str] = []
    chapters: list[str] = []
    scene_highlights: list[str] = []
    scene_types: set[str] = set()
    for s in episode.get("scenes", []):
        if s.get("type"):
            scene_types.add(str(s["type"]))
        vis = s.get("visual", {})
        for item in vis.get("checklist", []):
            if item.get("text"):
                checklist.append(str(item["text"]))
        if vis.get("question"):
            questions.append(str(vis["question"]))
        label = str(vis.get("title") or vis.get("kicker") or "").strip()
        if label and s.get("type") != "outro":
            scene_highlights.append(label)
        if "startFrame" in s:
            sec = int(round(s["startFrame"] / max(1, fps)))
            m, r = divmod(sec, 60)
            ch_label = label or str(s.get("id", "")).strip()
            if ch_label:
                chapters.append(f"{m:02d}:{r:02d} {ch_label}")

    explicit_pin = str(episode.get("pinQuestion") or "").strip()
    pin_question = explicit_pin or (questions[-1] if questions else default_question_map[track])

    bullet_items = checklist[:4] if checklist else scene_highlights[:3]
    bullets = "\n".join(f"• {t}" for t in bullet_items) if bullet_items else f"• {title}"
    chapters_block = "\n".join(chapters) if chapters else "（渲染生成 timeline.json 后自动提取精确时间戳）"

    platform_advice_map = {
        "ai_tools": "📱 抖音主力（近1~3个月GitHub新星，高收藏/涨粉）；微信视频号仅大众通用款可同步，纯极客小工具勿发视频号",
        "extreme_science": "💬 微信视频号主力（30–50岁高完播/高转发）；抖音仅强奇观短爆款可发",
        "ai_frontier": "📱💬 双平台通吃（顶流AI大事件，抖音重前3秒、视频号重反转传播）",
        "history_deep": "⚠️ 仅限独立历史号或视频号长片（严禁发往抖音科技主号）",
    }

    slug = str(episode.get("slug", ""))
    bgm_id = str(episode.get("bgm") or "").strip()
    is_silent_visual = all(not str(s.get("narration") or "").strip() for s in episode.get("scenes", []))

    douyin_bgm_map = {
        "epic_curve_soar": (
            "首选：抖音搜索《光年之外》（邓紫棋）副歌高潮片段（原爆款 8.85万赞同款，~88 BPM 史诗情绪推升，26s 后情绪起飞）\n"
            "• 备选：抖音搜索《Experience》（Ludovico Einaudi）或《星际穿越》纯弦乐渐强版\n"
            "• 卡点提示：第 40.5s 进入全景结尾提问「你现在，在曲线的哪一段？」"
        ),
        "dark_choir_808": (
            "首选：抖音搜索「暗黑圣咏 808」/「Phonk 重低音吟唱」（原爆款 42万赞 / 14万藏同款曲风，~92 BPM 无歌词低频压迫感）\n"
            "• 备选：抖音搜索《Metamorphosis》《Kerosene》《Sahara》慢速纯音乐版（适配 22 秒极简暗黑导图）\n"
            "• 卡点提示：第 17.2s 六线同时汇聚中心「拿下任何人」"
        ),
        "tension_drop_15s": (
            "首选：抖音搜索《Gasolina》重低音 Remix / 暗黑卡点变速版（原爆款 4 连爆同款，~94 BPM，前 15s 紧绷蓄力 + 15s 重低音炸裂）\n"
            "• 备选：抖音搜索《After Dark》或《GigaChad Theme》卡点版\n"
            "• 关键卡点：拖动音乐节拍点，让最重一声 Drop 精准落在第 15.0s 白闪切「思维定势」瞬间！"
        ),
    }
    douyin_bgm_block = ""
    if bgm_id in douyin_bgm_map or "curve" in scene_types or "hexmap" in scene_types or "dramastage" in scene_types:
        rec_key = bgm_id if bgm_id in douyin_bgm_map else (
            "epic_curve_soar" if "curve" in scene_types else (
                "dark_choir_808" if "hexmap" in scene_types else "tension_drop_15s"
            )
        )
        dry_hint = f"out/{slug}/{slug}_dry.mp4（无声干版，专门用于手工上传抖音自选音乐）"
        final_hint = f"out/{slug}/{slug}_final.mp4（已自带免版权合成 BGM，可直接发微信视频号）"
        douyin_bgm_block = (
            f"\n【5. 抖音手工配乐推荐与文件选择】\n"
            f"• 上传抖音用：{dry_hint}\n"
            f"• 上传视频号用：{final_hint}\n"
            f"• {douyin_bgm_map[rec_key]}\n"
        )
    elif is_silent_visual:
        douyin_bgm_block = (
            f"\n【5. 抖音手工配乐文件选择】\n"
            f"• 无声干版：out/{slug}/{slug}_dry.mp4（上传抖音后可在内置曲库自选音乐）\n"
            f"• 有声成片：out/{slug}/{slug}_final.mp4\n"
        )

    # 优先识别新版 cover.png（若已存在或 episodes/<slug>/cover.json 存在），兼容旧版 {slug}_cover.jpeg
    cover_file = "cover.png" if (
        (ep_out_dir / "cover.png").is_file()
        or (ep_out_dir / "cover.json").is_file()
        or (ep_out_dir.parent.parent / "episodes" / slug / "cover.json").is_file()
    ) else f"{slug}_cover.jpeg"
    cover_rel = f"out/{slug}/{cover_file}"
    tag_rule = (
        "#GitHub 放首位、无英文 slug、无 #作品由ai生成"
        if track == "ai_tools"
        else "无英文 slug、无跨垂类 #AI/#GitHub、无 #作品由ai生成"
    )

    copy_text = f"""============================================================
零、发布前 5 秒防呆自检（双平台后台复盘红线）
============================================================
[ ] 平台匹配：{platform_advice_map[track]}
[ ] 发布时间护栏：抖音主攻 12:30–13:30（避开早 7 点！）；视频号严禁短时间连发，同平台每日最多 1~2 条且间隔 ≥8 小时
[ ] 标题直接复制下方唯一主标题（前 5 字直击核心痛点/反差，禁止过时星数模板与方案B，确保无漏字/错字）
[ ] 话题标签纯净：{tag_rule}
[ ] 封面已手动上传 {cover_rel}
[ ] 抖音务必填入「视频章节」（实测安装/开源地址章节占 55%+ 点击，助推搜索流量）
[ ] 发布后 1 分钟内发置顶首评（结合内容设真实讨论问题），视频号立刻自点「推荐(👍)」并转 1~2 个活跃群撬动「朋友♡」池

============================================================
一、抖音创作者中心（Douyin）发布配置  [赛道: {track}]
============================================================

【1. 作品标题（≤30 字，直接复制使用）】
{douyin_title}（{len(douyin_title)}字）

【2. 作品简介 + 话题标签（直接整段复制到「添加作品简介」）】
{topic}

核心看点：
{bullets}

{douyin_tags_str}

【3. 扩展信息 → 视频章节（>60s 视频务必填入，提升搜索流量与完播）】
{chapters_block}

【4. 抖音发布页避坑勾选】
• 设置封面：上传 {cover_rel}（绝不用系统自动截帧）
• 官方活动：优先勾选垂直知识/科普活动蹭流量池
• 自主声明：若含 AI 生成镜头，在平台「自主声明」处按规勾选即可；切勿在正文/话题里打 #作品由ai生成 #ai生成视频（实测 2s 跳出率 >60%）
{douyin_bgm_block}

============================================================
二、微信视频号（WeChat Channels）发布配置  [重推荐(赞) + 社交转发]
============================================================

【1. 短标题（严格 6~16 字，直接填「短标题」栏，绝不报错）】
{wechat_short}（共{len(wechat_short)}字）

【2. 视频描述 + #话题（直接整段复制到「视频描述」，含推荐与社交转发钩子）】
{title}
{topic}

核心要点：
{bullets}

👍 涨知识了点个「推荐」，让更多朋友看到！
👉 {share_hook_map[track]}
💬 {pin_question}

{wechat_tags_str}

【3. 微信视频号发布页避坑勾选】
• 声明原创：务必勾选底部「声明原创」，开启原创标记与分成
• 位置：建议清空具体城市（跨地域科普不局限同城池）
• 添加到合集：归入「{collection_map[track]}」合集，提升连看率
• 冷启动破冰：发布后第一时间分享至 1~2 个活跃微信群或朋友圈并自点「推荐」，撬动“朋友在看”二阶流量

============================================================
三、双平台破零互动组合拳（解决 0.03% 评论率死穴）
============================================================
1️⃣ 置顶首评（发布 1 分钟内发并置顶）：
💬 {pin_question}（选边/扣数字，看看评论区哪派人最多！）

2️⃣ 补刀神评（发布 5 分钟后发第二条，激发路人反驳或共鸣）：
💡 补充一个更离谱的细节：其实很多人第一反应都猜反了，你刚才第 3 秒猜对了吗？
"""
    douyin_txt = ep_out_dir / "douyin_publish_info.txt"
    douyin_txt.write_text(copy_text, encoding="utf-8")
    return douyin_txt
