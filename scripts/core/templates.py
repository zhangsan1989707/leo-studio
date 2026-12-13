"""High-Retention Viral Video Blueprint Templates for kepu-video pipeline & workbench."""

from __future__ import annotations

import re
from typing import Any

TEMPLATE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "douyin_tool_viral",
        "name": "🔥 抖音开源神器 · 52s 痛点爆破流",
        "platform": "douyin",
        "contentTrack": "ai_tools",
        "contentFormat": "short",
        "bgm": "tech_pulse",
        "theme": "dark_yellow",
        "targetSec": "48~56s",
        "sceneArc": "实机Demo → 痛点拉帘 → 原理对比 → 硬核数据 → 互动收口",
        "desc": "0秒实机演示+痛点省钱钩子，中段双轨对比+10x数据冲击，自动开启音乐卡点与双层互动。",
    },
    {
        "id": "channels_science_hook",
        "name": "🧠 视频号好奇科普 · 55s 反常识反转流",
        "platform": "wechat",
        "contentTrack": "extreme_science",
        "contentFormat": "short",
        "bgm": "suspense_reveal",
        "theme": "dark_yellow",
        "targetSec": "50~60s",
        "sceneArc": "生活场景拦截 → 直觉VS真相 → 硬核数据 → 神比喻秒懂 → 转发收口",
        "desc": "生活痛点+身份认同开场，15秒认知反转+0.23s蓄力停顿，极高推荐率与转发率。",
    },
    {
        "id": "dark_cognition_drop",
        "name": "⚡ 暗黑认知反转 · 42s 15秒白闪Drop流",
        "platform": "wechat",
        "contentTrack": "extreme_science",
        "contentFormat": "short",
        "bgm": "tension_drop_15s",
        "theme": "dark_psych",
        "targetSec": "38~48s",
        "sceneArc": "暗黑隐喻蓄力 → 15s白闪破局 → 认知曲线跃迁 → 扎心反问",
        "desc": "锁定 tension_drop_15s 重低音卡点，15秒处精准白闪反转，极致压迫感与完播率。",
    },
    {
        "id": "myth_buster_versus",
        "name": "⚔️ 硬核辟谣PK · 55s 悬念拆穿流",
        "platform": "wechat",
        "contentTrack": "ai_frontier",
        "contentFormat": "short",
        "bgm": "cyber_drive",
        "theme": "terminal",
        "targetSec": "50~58s",
        "sceneArc": "99%搞反钩子 → 柱状实测PK → 杂志实证 → 权威金句 → 站队投票",
        "desc": "适合辟谣、工具横向评测与大厂技术路线对比，自带数据核验信源槽位。",
    },
    {
        "id": "data_story_deep",
        "name": "📊 深度数据叙事 · 90s 财报/趋势拆解流",
        "platform": "both",
        "contentTrack": "ai_frontier",
        "contentFormat": "deep",
        "bgm": "capital_game",
        "theme": "financial",
        "targetSec": "85~110s",
        "sceneArc": "巨头钩子 → 演进时间轴 → 巨型数字 → 架构拆解 → 杂志实证 → 趋势预判",
        "desc": "华尔街黑金主题，适合大厂财报、算力军备竞赛与深度行业趋势拆解。",
    },
]

TEMPLATE_MAP = {t["id"]: t for t in TEMPLATE_CATALOG}


def _clean_short_title(short_title: str, title: str) -> str:
    raw = (short_title or title[:14] or "硬核真相拆解").strip()
    cleaned = re.sub(r"[，,！!。.;；、]", " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:16]
    if len(cleaned) < 6:
        cleaned = (cleaned + " 硬核深度拆解")[:14]
    return cleaned


def build_script_from_template(
    template_id: str,
    *,
    slug: str,
    title: str,
    topic: str = "",
    short_title: str = "",
    content_track: str | None = None,
    content_format: str | None = None,
) -> dict[str, Any]:
    """Generate a high-tension, beat-synced, fact-check-ready script.json from a named blueprint."""
    tpl = TEMPLATE_MAP.get(template_id) or TEMPLATE_MAP["douyin_tool_viral"]
    track = (content_track or tpl["contentTrack"]).strip().lower()
    fmt = (content_format or tpl["contentFormat"]).strip().lower()
    st = _clean_short_title(short_title, title)
    c1 = (title[:5] or "颠覆常识").strip()
    c2 = (title[5:11] or "真相太狠了").strip()

    base: dict[str, Any] = {
        "slug": slug,
        "title": title,
        "shortTitle": st,
        "coverTitle": [c1, c2],
        "topic": topic or f"一分钟讲透 {title} 的底层逻辑与真实数据",
        "contentTrack": track,
        "contentFormat": fmt,
        "accountName": "AI风向标",
        "accountTag": "AI TRENDS",
        "theme": tpl["theme"],
        "voice": "zh-CN-YunxiNeural",
        "rate": "+20%" if fmt == "short" else "+16%",
        "bgm": tpl["bgm"],
        "bgmVolume": 0.24,
        "beatSync": True,
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "sources": [],
        "factChecks": [],
    }

    if tpl["id"] == "channels_science_hook":
        base["tags"] = ["硬核科普", "涨知识", "反常识", "科学原理", "冷知识"]
        base["pinQuestion"] = f"关于「{st}」，你之前是不是也猜反了？猜对扣 1，猜反扣 2！"
        base["scenes"] = [
            {
                "id": "scene-1-hook",
                "type": "hook",
                "tensionLevel": "peak",
                "narration": f"你有没有发现，关于{st}，90%的人第一反应其实全搞反了！",
                "visual": {
                    "kicker": "反常识真相",
                    "emphasis": ["90%的人", "全搞反了"],
                    "redWords": ["搞反了"],
                    "lines": [
                        {"text": "你以为的常识", "tone": "white", "at": "你有没有"},
                        {"text": "其实全搞反了", "tone": "yellow", "at": "全搞反了"},
                    ],
                    "stat": {"value": 90, "suffix": "%", "label": "的人第一反应猜错", "at": "90%"},
                    "sfxCues": [{"kind": "hit", "at": "全搞反了", "volume": 0.72, "shake": True}],
                },
            },
            {
                "id": "scene-2-versus",
                "type": "versus",
                "tensionLevel": "build",
                "narration": "直觉告诉你事情很简单，但是当你拆开底层机制，结果恰恰相反。",
                "visual": {
                    "kicker": "直觉 VS 真相",
                    "emphasis": ["底层机制", "恰恰相反"],
                    "left": {"name": "日常直觉", "tag": "常见误区", "points": [{"text": "只看表面现象", "at": "直觉"}]},
                    "right": {"name": "真实机制", "tag": "科学实证", "points": [{"text": "底层逻辑完全相反", "at": "恰恰相反"}], "at": "但是"},
                    "verdict": {"text": "直觉正在悄悄骗你", "tone": "yellow", "at": "恰恰相反"},
                    "sfxCues": [{"kind": "whoosh", "at": "但是", "volume": 0.58}],
                },
            },
            {
                "id": "scene-3-bignumber",
                "type": "bignumber",
                "tensionLevel": "peak",
                "prePauseFrames": 7,
                "narration": "更狠的是实测数据：真实差距直接拉开 3 倍以上，而且每天都在你身边发生。",
                "visual": {
                    "kicker": "硬核实测",
                    "emphasis": ["3 倍以上", "你身边"],
                    "number": {"value": 3, "suffix": "x", "label": "真实差距倍数（请替换为核验数据）", "at": "3 倍"},
                    "caption": {"text": "来源：请在 sources[] 补充论文/实验出处", "at": "每天"},
                    "sfxCues": [{"kind": "hit", "at": "3 倍", "volume": 0.75, "shake": True, "flash": True}],
                },
            },
            {
                "id": "scene-4-analogy",
                "type": "analogy",
                "tensionLevel": "build",
                "narration": "说人话就是，你可以把它想象成每天刷手机的习惯，越顺手越容易掉进陷阱。",
                "visual": {
                    "kicker": "一秒秒懂",
                    "emphasis": ["说人话", "掉进陷阱"],
                    "from": {"emoji": "🧠", "label": "抽象科学原理", "at": "说人话"},
                    "to": {"emoji": "📱", "label": "日常熟悉场景", "at": "刷手机"},
                    "explain": {"text": "换个视角，瞬间看穿本质", "tone": "yellow", "at": "陷阱"},
                    "engagePrompt": {"text": "⭐ 先收藏防走丢 · 转发给身边朋友测一测 👇", "at": "陷阱", "tone": "yellow"},
                    "sfxCues": [{"kind": "pop", "at": "刷手机", "volume": 0.58}],
                },
            },
            {
                "id": "scene-5-outro",
                "type": "outro",
                "tensionLevel": "release",
                "narration": "你之前猜对了吗？评论区扣 1 或 2，关注我，每天看清一个反常识真相。",
                "visual": {
                    "kicker": "互动投票",
                    "question": "你之前猜对了吗？猜对扣 1，猜反扣 2",
                    "cta": "关注我 · 每天看清一个反常识真相",
                    "sfxCues": [{"kind": "ding", "at": "关注", "volume": 0.55}],
                },
            },
        ]
        return base

    if tpl["id"] == "dark_cognition_drop":
        base["tags"] = ["人性心理", "认知觉醒", "深度思考", "底层逻辑"]
        base["minimalChannelsMode"] = True
        base["hideBrandLogo"] = True
        base["pinQuestion"] = "你现在正卡在哪个阶段？评论区扣 1（看清了）或 2（还在挣扎）。"
        base["scenes"] = [
            {
                "id": "scene-1-psych-buildup",
                "type": "psych",
                "tensionLevel": "build",
                "narration": "你越拼命想讨好所有人，身边的人反而越不把你当回事。",
                "visual": {
                    "psych": {
                        "metaphor": "spotlight_crowd",
                        "headline": "越讨好，越廉价",
                        "subline": "人性底层博弈规律",
                        "beats": [
                            {"text": "你以为退让能换来尊重", "at": "讨好"},
                            {"text": "其实只会拉低你的底线", "at": "不把你", "tone": "red"},
                        ],
                    },
                    "sfxCues": [{"kind": "drum", "at": "反而", "volume": 0.65}],
                },
            },
            {
                "id": "scene-2-dramastage-drop",
                "type": "dramastage",
                "tensionLevel": "peak",
                "prePauseFrames": 8,
                "narration": "直到你剪断那个隐形假设，局面才会在一瞬间彻底反转。",
                "visual": {
                    "dramastage": {
                        "story": "blizzard_mindset",
                        "beats": [
                            {"startSec": 0, "endSec": 5, "topText": "剪断隐形假设", "highlight": "隐形假设", "visualState": "cut_assumption", "assumptionText": "必须人人满意"},
                            {"startSec": 5, "endSec": 12, "topText": "局面瞬间反转", "highlight": "瞬间反转", "visualState": "flash_mindset", "bigTitle": "认知破局"},
                        ],
                    },
                    "sfxCues": [{"kind": "explosion", "at": "瞬间", "volume": 0.72, "shake": True, "flash": True}],
                },
            },
            {
                "id": "scene-3-outro",
                "type": "outro",
                "tensionLevel": "release",
                "narration": "你现在看清了吗？评论区扣 1 或 2，关注我。",
                "visual": {
                    "question": "看清扣 1，还在挣扎扣 2",
                    "cta": "关注我",
                    "sfxCues": [{"kind": "ding", "at": "关注", "volume": 0.5}],
                },
            },
        ]
        return base

    if tpl["id"] == "myth_buster_versus":
        base["tags"] = ["硬核实测", "AI前沿", "避坑指南", "真相拆解"]
        base["pinQuestion"] = "方案 A 和方案 B，你实际用下来更站哪一边？评论区扣 1 或 2！"
        base["scenes"] = [
            {
                "id": "scene-1-hook",
                "type": "hook",
                "tensionLevel": "peak",
                "narration": f"别再被营销号忽悠了！我们实测拆穿了{st}背后最容易踩的坑。",
                "visual": {
                    "kicker": "硬核避坑实测",
                    "emphasis": ["实测拆穿", "最容易踩的坑"],
                    "redWords": ["营销号忽悠"],
                    "lines": [
                        {"text": "别再被忽悠了", "tone": "red", "at": "别再"},
                        {"text": "实测真相来了", "tone": "yellow", "at": "实测"},
                    ],
                    "sfxCues": [{"kind": "hit", "at": "实测", "volume": 0.72, "shake": True}],
                },
            },
            {
                "id": "scene-2-bars",
                "type": "bars",
                "tensionLevel": "build",
                "narration": "直接上实测对比数据：传统方案耗时 60 分钟，而优化方案只用了 6 分钟，差距整整 10 倍。",
                "visual": {
                    "kicker": "同条件实测",
                    "emphasis": ["60 分钟", "6 分钟", "10 倍"],
                    "bars": [
                        {"label": "传统方案", "value": 60, "suffix": "分钟", "tone": "red", "at": "60 分钟"},
                        {"label": "新方案", "value": 6, "suffix": "分钟", "tone": "green", "at": "6 分钟"},
                    ],
                    "sfxCues": [{"kind": "hit", "at": "10 倍", "volume": 0.68, "shake": True}],
                },
            },
            {
                "id": "scene-3-collage",
                "type": "collage",
                "tensionLevel": "peak",
                "prePauseFrames": 7,
                "narration": "但是也有真实边界必须讲清楚：第一适合高频场景，第二极端复杂任务仍需人工把关。",
                "visual": {
                    "kicker": "真实边界",
                    "emphasis": ["真实边界", "人工把关"],
                    "collage": {
                        "masthead": "AI风向标 · 实测报告",
                        "headline": "不吹不黑：真实边界清单",
                        "stamp": {"text": "实测核验", "at": "真实边界"},
                        "items": [
                            {"title": "适用场景", "text": "高频重复任务效率拉满", "tone": "green", "at": "高频"},
                            {"title": "真实局限", "text": "复杂边界仍需人工复核", "tone": "red", "at": "人工把关"},
                        ],
                    },
                    "engagePrompt": {"text": "⭐ 收藏避坑清单 · 评论区站队扣 1 或 2 👇", "at": "人工把关", "tone": "yellow"},
                    "sfxCues": [{"kind": "pop", "at": "真实边界", "volume": 0.6}],
                },
            },
            {
                "id": "scene-4-outro",
                "type": "outro",
                "tensionLevel": "release",
                "narration": "你会选方案 1 还是方案 2？评论区告诉我，关注 AI风向标，每天实测一个硬核真相！",
                "visual": {
                    "kicker": "互动站队",
                    "question": "选方案 1 还是方案 2？评论区扣数字",
                    "cta": "关注 AI风向标 · 每天实测硬核真相",
                    "sfxCues": [{"kind": "ding", "at": "关注", "volume": 0.55}],
                },
            },
        ]
        return base

    if tpl["id"] == "data_story_deep":
        base["tags"] = ["科技商业", "AI前沿", "财报拆解", "趋势观察"]
        base["pinQuestion"] = "你觉得这场巨头博弈，三年后谁会笑到最后？评论区留下你的预判！"
        base["scenes"] = [
            {
                "id": "scene-1-hook",
                "type": "hook",
                "tensionLevel": "peak",
                "narration": f"一份刚曝光的核心数据，正在彻底改写{st}的行业格局。",
                "visual": {
                    "kicker": "深度商业拆解",
                    "emphasis": ["核心数据", "改写"],
                    "lines": [
                        {"text": "行业格局剧变", "tone": "white", "at": "核心数据"},
                        {"text": "真相藏在数据里", "tone": "yellow", "at": "改写"},
                    ],
                    "sfxCues": [{"kind": "hit", "at": "改写", "volume": 0.72, "shake": True}],
                },
            },
            {
                "id": "scene-2-timeline",
                "type": "timeline",
                "tensionLevel": "build",
                "narration": "拉长时间线看，从 2024 年试水，到 2025 年爆发，再到 2026 年全面洗牌，节奏快得惊人。",
                "visual": {
                    "kicker": "关键演进",
                    "emphasis": ["2024", "2025", "2026"],
                    "events": [
                        {"year": "2024", "title": "早期试水", "desc": "技术验证阶段", "at": "2024"},
                        {"year": "2025", "title": "规模爆发", "desc": "资本密集涌入", "at": "2025"},
                        {"year": "2026", "title": "全面洗牌", "desc": "头部格局重构", "highlight": True, "at": "2026"},
                    ],
                    "sfxCues": [{"kind": "pop", "at": "2026", "volume": 0.6}],
                },
            },
            {
                "id": "scene-3-bignumber",
                "type": "bignumber",
                "tensionLevel": "peak",
                "prePauseFrames": 7,
                "narration": "但是真正决定胜负的数字是 100 亿美元——这是入场券的最低门槛。",
                "visual": {
                    "kicker": "核心门槛",
                    "emphasis": ["100 亿美元", "最低门槛"],
                    "number": {"value": 100, "suffix": "亿美元", "label": "核心投入门槛（请替换为核验财报数据）", "at": "100 亿"},
                    "sfxCues": [{"kind": "hit", "at": "100 亿", "volume": 0.75, "shake": True, "flash": True}],
                },
            },
            {
                "id": "scene-4-diagram",
                "type": "diagram",
                "tensionLevel": "build",
                "narration": "本质上，这是旧商业模式与新基础设施的正面碰撞，赢家通吃的马太效应正在加速。",
                "visual": {
                    "kicker": "底层逻辑",
                    "emphasis": ["正面碰撞", "赢家通吃"],
                    "diagram": {
                        "stageTag": "新旧模式重构",
                        "lanes": [
                            {"label": "传统模式", "nodes": [{"icon": "🧱", "label": "人力堆砌"}, {"icon": "📉", "label": "边际递减"}]},
                            {"label": "AI 新范式", "tone": "yellow", "at": "新基础设施", "nodes": [{"icon": "⚡", "label": "算力杠杆"}, {"icon": "🚀", "label": "指数扩张"}]},
                        ],
                        "summary": {"text": "基础设施代差决定未来 5 年格局", "at": "赢家通吃"},
                    },
                    "engagePrompt": {"text": "⭐ 收藏深度分析 · 评论区聊聊你的预判 👇", "at": "赢家通吃", "tone": "yellow"},
                    "sfxCues": [{"kind": "ding", "at": "赢家通吃", "volume": 0.6}],
                },
            },
            {
                "id": "scene-5-outro",
                "type": "outro",
                "tensionLevel": "release",
                "narration": "你看好哪家跑出来？评论区留个预判，关注 AI风向标，看懂每一次技术大洗牌。",
                "visual": {
                    "kicker": "趋势预判",
                    "question": "三年后谁会胜出？评论区留下你的预判",
                    "cta": "关注 AI风向标 · 看懂每一次技术大洗牌",
                    "sfxCues": [{"kind": "ding", "at": "关注", "volume": 0.55}],
                },
            },
        ]
        return base

    # Default: douyin_tool_viral (抖音开源神器 · 52s 痛点爆破流)
    base["tags"] = ["GitHub", "开源神器", "AI工具", "效率工具", "免费软件"]
    base["pinQuestion"] = "你现在最想用开源免费平替掉哪款付费软件？评论区打出来，下期帮你实测！"
    base["scenes"] = [
        {
            "id": "scene-1-video-hook",
            "type": "video",
            "tensionLevel": "peak",
            "narration": "每年花好几百订阅的付费软件，现在有了完全开源的免费平替，本地一键就能直接跑！",
            "visual": {
                "kicker": "开源神器实测",
                "emphasis": ["完全开源", "免费平替", "本地一键"],
                "redWords": ["每年花好几百"],
                "video": {
                    "src": f"episodes/{slug}/clips/demo_hook.mp4",
                    "fallbackImages": [],
                    "motion": "cinematic",
                    "placeholderPrompt": "方案A优先：放 GitHub 官方高清演示 MP4；方案B：fallbackImages[] 官方暗黑截图",
                    "layout": "fullscreen",
                    "badge": "⚡ 官方实机演示",
                    "muted": True,
                },
                "sfxCues": [{"kind": "hit", "at": "免费平替", "volume": 0.72, "shake": True}],
            },
        },
        {
            "id": "scene-2-beforeafter",
            "type": "beforeafter",
            "tensionLevel": "build",
            "narration": "以前用商业软件，不仅按月扣费、动不动弹广告，文件还得上传云端；但换上它，零月费、纯本地秒开。",
            "visual": {
                "kicker": "痛点拉帘对比",
                "emphasis": ["零月费", "纯本地秒开"],
                "redWords": ["按月扣费", "弹广告"],
                "beforeAfter": {
                    "title": "付费订阅 VS 开源免费平替",
                    "badge": "实测对比",
                    "beforeLabel": "❌ 传统付费软件",
                    "beforePoints": ["年费 ¥500+", "云端隐私风险", "频繁广告弹窗"],
                    "afterImage": f"episodes/{slug}/media/ui_main.png",
                    "afterLabel": "✅ 开源免费平替",
                    "afterPoints": ["¥0 完全开源", "本地秒开", "无水印无广告"],
                    "revealAt": "换上它",
                    "beforeStat": "高价订阅 · 限制多",
                    "afterStat": "¥0 开源 · 数据归自己",
                },
                "sfxCues": [{"kind": "whoosh", "at": "换上它", "volume": 0.62}],
            },
        },
        {
            "id": "scene-3-diagram-arch",
            "type": "diagram",
            "tensionLevel": "build",
            "narration": "它最狠的地方在于底层直接省掉了云端排队，所有处理全在你本地电脑完成，速度直接起飞。",
            "visual": {
                "kicker": "底层原理",
                "emphasis": ["本地电脑", "速度直接起飞"],
                "diagram": {
                    "stageTag": "为什么这么快",
                    "lanes": [
                        {"label": "传统云端方案", "nodes": [{"icon": "☁️", "label": "上传等待"}, {"icon": "💳", "label": "按次计费"}]},
                        {"label": "开源本地引擎", "tone": "yellow", "at": "本地电脑", "nodes": [{"icon": "💻", "label": "本地直算"}, {"icon": "⚡", "label": "秒出结果"}]},
                    ],
                    "summary": {"text": "零月费 · 离线可用 · 隐私不外泄", "at": "起飞"},
                },
                "sfxCues": [{"kind": "pop", "at": "起飞", "volume": 0.6}],
            },
        },
        {
            "id": "scene-4-bignumber",
            "type": "bignumber",
            "tensionLevel": "peak",
            "prePauseFrames": 7,
            "narration": "实测效率直接提升 10 倍，而且源码完全开源透明，先收藏防走丢，真实局限我也写在简介里了。",
            "visual": {
                "kicker": "硬核实测",
                "emphasis": ["10 倍", "完全开源", "先收藏"],
                "number": {"value": 10, "suffix": "x", "label": "核心效率提升（请替换为实测数据）", "at": "10 倍"},
                "caption": {"text": "请在简介中诚实写明硬件/系统边界", "at": "完全开源"},
                "engagePrompt": {"text": "⭐ 先收藏防走丢 · 评论区打【开源】领地址 👇", "at": "先收藏", "tone": "yellow"},
                "sfxCues": [
                    {"kind": "hit", "at": "10 倍", "volume": 0.74, "shake": True, "flash": True},
                    {"kind": "pop", "at": "先收藏", "volume": 0.55},
                ],
            },
        },
        {
            "id": "scene-5-outro",
            "type": "outro",
            "tensionLevel": "release",
            "narration": "想试的评论区打【开源】，关注 AI风向标，每天扒 1 个免费开源神器！",
            "visual": {
                "kicker": "互动领地址",
                "question": "想用它替代哪款软件？评论区打【开源】",
                "cta": "关注 AI风向标 · 每天扒 1 个免费开源神器",
                "sfxCues": [{"kind": "ding", "at": "关注", "volume": 0.55}],
            },
        },
    ]
    return base
