#!/opt/homebrew/bin/python3.13
"""
Task 2: Hook A/B Sample Factory (2026-12-12)
For all 14 videos in docs/inventory-plan-7days.md:
- Renders 3 x 3-second hook clips (hook_pain.mp4, hook_result.mp4, hook_identity.mp4)
- Generates 2 cover variants (cover_a.png, cover_b.png via scripts/cover/cover_gen.py)
- Stitches 3 hook keyframes + 2 covers into out/<slug>/hook-ab/contact-sheet.png
- Writes out/<slug>/hook-ab/README.md
- Summarizes all 14 items into docs/hook-ab-20261212.md
Never overwrites any existing source video or original cover.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_ROOT = ROOT / "out"
COVER_GEN = ROOT / "scripts" / "cover" / "cover_gen.py"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

FONT_HEAD = str(ROOT / "scripts" / "cover" / "fonts" / "YouSheBiaoTiHei.ttf")
FONT_BODY = str(ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf")


def F(size: int, head: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_HEAD if head else FONT_BODY, size)


# Curated 14 scheduled videos from docs/inventory-plan-7days.md
ITEMS: List[Dict] = [
    {
        "day": "Day 1 (12-12 午)",
        "slug": "gigabit-wifi-trap",
        "topic": "千兆宽带为什么还是卡顿",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "装了千兆宽带还是转圈？", "90%的人钱都白交给了这3个隐形瓶颈"),
            "result": ("结果先行", "换掉这根十块钱网线", "实测千兆宽带网速直接飙升4倍"),
            "identity": ("身份+低门槛", "家里装了宽带的都看一眼", "30秒自查你家网速到底卡在哪一环"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "千兆网还卡？", "sub": "3个隐形瓶颈让网速打2折", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "网速慢4倍真相", "sub": "路由器摆错位白交千兆费", "main_color": "white"},
        "pick": "痛点拦截 + 封面A（生活高频痛点，视频号30-50岁转发率最高）",
    },
    {
        "day": "Day 1 (12-12 晚)",
        "slug": "midnight-wakeup-trap",
        "topic": "凌晨三四点莫名醒来睡不着",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "总在凌晨3点突然睁眼？", "千万别看手机，你正在触发皮质醇陷阱"),
            "result": ("结果先行", "凌晨惊醒后做对这1件事", "10分钟内重新入睡，明天不再头昏脑胀"),
            "identity": ("身份+低门槛", "30岁后睡眠变浅的人注意", "一个呼吸小动作，专治半夜醒来胡思乱想"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "总在凌晨3点醒", "sub": "越看时间越睡不着的真相", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "半夜惊醒别翻身", "sub": "1个动作关掉大脑焦虑开关", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（精准狙击夜间失眠人群，极易共鸣收藏）",
    },
    {
        "day": "Day 2 (12-13 午)",
        "slug": "brain-memory-filter-amygdala",
        "topic": "为什么尴尬的事记一辈子，好事转眼就忘",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "十年前的出糗还历历在目？", "不是你太玻璃心，是大脑杏仁核在疯狂加戏"),
            "result": ("结果先行", "大脑删掉90%的好事", "却把丢人瞬间刻进永久硬盘，只为保命"),
            "identity": ("身份+低门槛", "晚上躺床上爱复盘糗事的人", "1分钟看懂大脑的记忆滤镜怎么给你解绑"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "糗事记一辈子？", "sub": "杏仁核在偷偷篡改你的记忆", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "大脑专记坏事", "sub": "3秒看懂为什么好事总留不住", "main_color": "white"},
        "pick": "痛点拦截 + 封面A（强自我代入+科学解释反差，完播稳）",
    },
    {
        "day": "Day 2 (12-13 晚)",
        "slug": "decision-fatigue-trap",
        "topic": "为什么白天很克制，晚上却乱买乱吃",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "白天自律，一到晚上就失控？", "不是意志力差，是你的决策电量早就见底了"),
            "result": ("结果先行", "每天少做这3个小决定", "晚上不再报复性熬夜、暴食和冲动下单"),
            "identity": ("身份+低门槛", "每天下班只想瘫着的打工人", "记住这条大脑节能法则，轻松省出一半精力"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "晚上总管不住嘴", "sub": "你的决策电量早就清零了", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "越晚越容易冲动", "sub": "顶级高手都在用的精力保护法", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（打工人晚间失控痛点直击）",
    },
    {
        "day": "Day 3 (12-14 午)",
        "slug": "melatonin-heart-failure-alert",
        "topic": "长期乱吃褪黑素的隐藏心血管风险",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "把褪黑素当糖每天吃？", "最新研究提醒：长期乱补可能伤的不只是睡眠"),
            "result": ("结果先行", "褪黑素不是安眠药！", "吃错剂量和时间，反而会扰乱心血管节律"),
            "identity": ("身份+低门槛", "家里床头放着褪黑素的人", "花1分钟核对这2条安全边界，别等出事后悔"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "褪黑素别乱吃", "sub": "长期当糖吃暗藏心血管隐患", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "助眠神药反伤身", "sub": "医生提醒这2类人千万慎用", "main_color": "white"},
        "pick": "身份+低门槛 + 封面A（健康警示类在视频号家庭群转发极强）",
    },
    {
        "day": "Day 3 (12-14 晚)",
        "slug": "refuse-qr-ordering-psychology",
        "topic": "为什么越来越多人讨厌强制扫码点餐",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "吃顿饭先关注公众号填手机号？", "你烦的不是扫码，是被剥夺选择权的窒息感"),
            "result": ("结果先行", "强制扫码点餐正在逼走熟客", "心理学早已证明：控制感一旦丢失，好感归零"),
            "identity": ("身份+低门槛", "进餐厅只想看纸质菜单的人", "原来你的反感完全正常，背后是这条心理底线"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "凭啥强制扫码？", "sub": "你反感的其实是被剥夺选择权", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "扫码点餐惹人烦", "sub": "1个心理效应看透商家算盘", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（社会情绪共鸣极强，评论区讨论度高）",
    },
    {
        "day": "Day 4 (12-15 午)",
        "slug": "cancer-sugar-overdrive",
        "topic": "癌细胞爱吃糖到底是不是真的（瓦博格效应）",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "戒掉所有碳水就能饿死癌细胞？", "别信偏方！先看懂癌细胞疯狂抢糖的真相"),
            "result": ("结果先行", "癌细胞耗糖速度是正常细胞20倍", "但盲目断糖，先垮掉的其实是你的免疫系统"),
            "identity": ("身份+低门槛", "家里有控糖或养生习惯的人", "1分钟讲清瓦博格效应，少走十年抗癌弯路"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "断糖能饿死癌？", "sub": "癌细胞20倍抢糖背后的真相", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "别再盲目戒碳水", "sub": "科学家拆解癌细胞吃糖骗局", "main_color": "white"},
        "pick": "结果先行 + 封面A（反谣言+硬核数字20倍，点击和转发双高）",
    },
    {
        "day": "Day 4 (12-15 晚)",
        "slug": "spotlight_effect_full_zh",
        "topic": "聚光灯效应：其实根本没人在盯着你出丑",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "说错一句话能内耗一整晚？", "真相很扎心也很治愈：其实根本没人记得"),
            "result": ("结果先行", "康奈尔大学实验证明", "你以为50%的人在看你，实际只有不到20%"),
            "identity": ("身份+低门槛", "容易社恐、总怕别人评价的人", "记住这个聚光灯效应，瞬间治好80%的精神内耗"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "其实没人盯着你", "sub": "治好社恐内耗的聚光灯效应", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "别再替别人加戏", "sub": "康奈尔实验揭开内耗真相", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（治愈系心理锚点，转发闺蜜/朋友意愿强）",
    },
    {
        "day": "Day 5 (12-16 午)",
        "slug": "feynman-learning-method",
        "topic": "费曼学习法：为什么看十遍书不如讲一遍",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "书看了一堆笔记写满本，一用全忘？", "因为你一直在假装努力，从没真正输出过"),
            "result": ("结果先行", "把留存率从10%拉到90%", "诺贝尔奖得主费曼只靠这4步讲透任何难题"),
            "identity": ("身份+低门槛", "考证、带娃或想快速学新技能的人", "3分钟套用费曼4步法，普通人也能秒懂复杂知识"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "看懂≠真学会", "sub": "费曼4步法把记忆留存拉到90%", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "顶尖学霸的秘密", "sub": "讲给外行听才是最强学习法", "main_color": "white"},
        "pick": "结果先行 + 封面A（10%→90%强数字对比，家长与考证党双吃）",
    },
    {
        "day": "Day 5 (12-16 晚)",
        "slug": "life_peak_full_zh",
        "topic": "人生巅峰期：不同能力其实在30/40/50岁分别达到顶峰",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "过了30岁就觉得自己在走下坡路？", "脑科学数据直接打脸：你最好的巅峰还没来"),
            "result": ("结果先行", "人类大脑不是25岁就见顶", "40岁情绪最稳，50岁判断力才真正进入黄金期"),
            "identity": ("身份+低门槛", "正在为年龄焦虑的30+、40+朋友", "看完这张人生巅峰曲线图，彻底放过自己"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "30岁不是下坡路", "sub": "50岁才是大脑判断力巅峰", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "你的人生刚开场", "sub": "脑科学揭秘各年龄段黄金能力", "sub_color": "muted"},
        "pick": "身份+低门槛 + 封面A（30-50岁视频号核心人群最强情绪价值）",
    },
    {
        "day": "Day 6 (12-17 午)",
        "slug": "lyra2-photo-to-3d-world",
        "topic": "一张照片直接生成可走进去的3D世界（Lyra 2.0）",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "还以为AI只能画几张平面假图？", "英伟达刚放出狠货：一张老照片直接变3D实景"),
            "result": ("结果先行", "一张照片秒变可漫游3D世界", "视角随便转还不穿帮，游戏和电影圈彻底震动"),
            "identity": ("身份+低门槛", "手机里存着老照片的普通人", "很快你就能亲手走回十年前拍下的那条老街"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "照片秒变3D世界", "sub": "英伟达Lyra2让静态画面活过来", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "走回十年前老照片", "sub": "AI空间生成突破震撼科技圈", "main_color": "white"},
        "pick": "结果先行 + 封面A（强视觉奇观，抖音+视频号双平台通吃）",
    },
    {
        "day": "Day 6 (12-17 晚)",
        "slug": "naval-ravikant-8-rules",
        "topic": "纳瓦尔8条人生与财富底层法则",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "每天加班到深夜，为什么还是存不下钱？", "纳瓦尔一句大实话：靠出卖时间永远无法致富"),
            "result": ("结果先行", "硅谷传奇投资人纳瓦尔8条铁律", "看懂第3条，少走10年无效努力的弯路"),
            "identity": ("身份+低门槛", "不想一辈子只拿死工资的普通人", "收藏这8条底层心法，用杠杆替你赚钱"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "卖时间永远穷", "sub": "纳瓦尔8条财富真相看懂不晚", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "硅谷教父8条铁律", "sub": "普通人靠这3种杠杆翻身", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（直戳死工资痛点，高收藏高点赞）",
    },
    {
        "day": "Day 7 (12-18 午)",
        "slug": "benjamin-franklin-13-virtues",
        "topic": "富兰克林13条自律清单：为什么普通人一学就会",
        "track": "channels_science",
        "badge": "好奇科普",
        "hooks": {
            "pain": ("痛点拦截", "立了100个Flag却3天就放弃？", "因为你太贪心了，看看富兰克林200年前怎么治拖延"),
            "result": ("结果先行", "每周只死磕1个小习惯", "富兰克林靠一张13格打卡表，从印刷学徒逆袭成伟人"),
            "identity": ("身份+低门槛", "想自律又总坚持不下来的普通人", "抄走这张13周极简打卡法，零痛苦养成好习惯"),
        },
        "cover_a": {"template": "channels_science", "badge": "好奇科普", "main": "立Flag总翻车？", "sub": "富兰克林13格打卡法专治拖延", "main_color": "yellow"},
        "cover_b": {"template": "channels_science", "badge": "好奇科普", "main": "每周只改1个习惯", "sub": "200年不倒的极简自律神表", "main_color": "white"},
        "pick": "结果先行 + 封面A（实用方法论+历史名人背书，收藏率高）",
    },
    {
        "day": "Day 7 (12-18 晚)",
        "slug": "blizzard-mindset-trap",
        "topic": "暴风雪思维陷阱：越是低谷越容易做出毁掉全局的决定",
        "track": "channels_psych",
        "badge": "人性心理",
        "hooks": {
            "pain": ("痛点拦截", "一遇到挫折就想辞职、分手、推倒重来？", "小心！你正掉进心理学最危险的暴风雪陷阱"),
            "result": ("结果先行", "低谷期千万别做重大决定", "大脑在压力下视野缩窄70%，越急着止损越容易踏空"),
            "identity": ("身份+低门槛", "最近正处在低谷或迷茫期的朋友", "记住这3句保命口诀，先熬过情绪暴风雪再转身"),
        },
        "cover_a": {"template": "channels_psych", "badge": "人性心理", "main": "低谷别做大决定", "sub": "暴风雪思维正在毁掉你的全局", "sub_color": "crimson"},
        "cover_b": {"template": "channels_psych", "badge": "人性心理", "main": "越急越容易走错", "sub": "情绪失控时的3句保命法则", "sub_color": "muted"},
        "pick": "痛点拦截 + 封面A（低谷期决策共鸣强，转发安慰朋友场景极佳）",
    },
]


def probe_video(mp4: Path):
    cmd = [
        FFPROBE, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration",
        "-of", "json", str(mp4),
    ]
    out = subprocess.check_output(cmd).decode("utf-8")
    st = json.loads(out)["streams"][0]
    return int(st["width"]), int(st["height"]), float(st.get("duration", 10.0))


def extract_frame(mp4: Path, sec: float, out_png: Path) -> None:
    subprocess.run(
        [FFMPEG, "-y", "-ss", f"{sec:.2f}", "-i", str(mp4), "-frames:v", "1", "-q:v", "2", str(out_png)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def make_hook_overlay(w: int, h: int, tag: str, line1: str, line2: str, accent_rgb: tuple, out_png: Path) -> None:
    """Creates a razor-sharp transparent PNG hook card for the first 3 seconds."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    is_portrait = h > w

    # Top gradient scrim so hook text pops over any video footage
    scrim_h = int(h * (0.34 if is_portrait else 0.42))
    for y in range(scrim_h):
        a = int(205 * (1.0 - (y / scrim_h) ** 1.6))
        d.line([(0, y), (w, y)], fill=(8, 10, 16, a))

    # Pill badge
    f_tag = F(int(w * (0.036 if is_portrait else 0.022)), head=False)
    tb = d.textbbox((0, 0), tag, font=f_tag)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    px, py = int(w * 0.025), int(h * 0.01)
    bx0 = (w - (tw + px * 2)) // 2
    by0 = int(h * (0.09 if is_portrait else 0.07))
    d.rounded_rectangle([bx0, by0, bx0 + tw + px * 2, by0 + th + py * 2], radius=(th + py * 2) // 2, fill=(*accent_rgb, 240))
    d.text((w // 2, by0 + py - tb[1] + th // 2), tag, font=f_tag, fill=(10, 12, 18, 255), anchor="mm")

    # Main hook line (auto-fit width)
    max_w = int(w * 0.88)
    sz1 = int(w * (0.088 if is_portrait else 0.056))
    while sz1 > 24:
        f1 = F(sz1, head=True)
        if d.textlength(line1, font=f1) <= max_w:
            break
        sz1 -= 2
    y1 = by0 + th + py * 2 + int(h * 0.025)
    d.text((w // 2, y1), line1, font=f1, fill=(255, 255, 255, 255), anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))

    # Sub hook line
    sz2 = int(w * (0.042 if is_portrait else 0.026))
    while sz2 > 18:
        f2 = F(sz2, head=False)
        if d.textlength(line2, font=f2) <= max_w:
            break
        sz2 -= 2
    y2 = y1 + sz1 + int(h * 0.018)
    d.text((w // 2, y2), line2, font=f2, fill=(*accent_rgb, 255), anchor="ma", stroke_width=4, stroke_fill=(0, 0, 0, 240))

    img.save(out_png, format="PNG")


def render_hook_clip(src_mp4: Path, overlay_png: Path, out_mp4: Path) -> None:
    cmd = [
        FFMPEG, "-y",
        "-i", str(src_mp4),
        "-i", str(overlay_png),
        "-t", "3",
        "-filter_complex", "[0:v][1:v]overlay=0:0:enable='between(t,0,3)'[v]",
        "-map", "[v]",
        "-map", "0:a?",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def fit_box(img: Image.Image, tw: int, th: int) -> Image.Image:
    sc = min(tw / img.width, th / img.height)
    nw, nh = max(1, int(img.width * sc)), max(1, int(img.height * sc))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    bg = Image.new("RGB", (tw, th), (18, 20, 26))
    bg.paste(resized, ((tw - nw) // 2, (th - nh) // 2))
    return bg


def build_contact_sheet(slug: str, item: Dict, hook_imgs: List[tuple], cover_imgs: List[tuple], out_png: Path) -> None:
    cw, ch = 1800, 1280
    sheet = Image.new("RGB", (cw, ch), (12, 14, 20))
    d = ImageDraw.Draw(sheet)

    # Header
    d.text((40, 24), f"{slug}  |  {item['day']}  |  {item['topic']}", font=F(32), fill=(255, 255, 255))
    d.text((40, 68), f"推荐组合：{item['pick']}", font=F(21), fill=(255, 212, 0))
    d.line([(40, 108), (cw - 40, 108)], fill=(50, 56, 72), width=2)

    # Top row: 3 hook keyframes (each 540 x 460)
    d.text((40, 122), "前 3 秒钩子 A/B/C 小样帧（痛点拦截 / 结果先行 / 身份+低门槛）", font=F(22), fill=(0, 229, 212))
    for i, (lbl, p) in enumerate(hook_imgs):
        x0 = 40 + i * 580
        y0 = 160
        tile = fit_box(Image.open(p).convert("RGB"), 540, 420)
        sheet.paste(tile, (x0, y0))
        d.rectangle([x0, y0, x0 + 540, y0 + 420], outline=(80, 90, 110), width=2)
        d.text((x0, y0 + 430), lbl, font=F(20), fill=(235, 240, 248))

    # Bottom row: 2 covers (each 420 x 560) + side copy card
    d.line([(40, 632), (cw - 40, 632)], fill=(50, 56, 72), width=2)
    d.text((40, 646), "封面 A / B 对比（1080×1440 等比缩略）", font=F(22), fill=(255, 212, 0))
    for i, (lbl, p) in enumerate(cover_imgs):
        x0 = 40 + i * 470
        y0 = 686
        tile = fit_box(Image.open(p).convert("RGB"), 420, 540)
        sheet.paste(tile, (x0, y0))
        d.rectangle([x0, y0, x0 + 420, y0 + 540], outline=(100, 110, 130), width=2)
        d.text((x0, y0 + 548), lbl, font=F(19), fill=(235, 240, 248))

    # Right-side copy comparison panel
    px0, py0 = 990, 686
    d.rounded_rectangle([px0, py0, cw - 40, 1226], radius=16, fill=(20, 24, 34), outline=(70, 82, 105), width=2)
    d.text((px0 + 28, py0 + 24), "三版钩子口播对照", font=F(26), fill=(255, 212, 0))
    cy = py0 + 74
    for key, col in [("pain", (255, 92, 88)), ("result", (0, 229, 212)), ("identity", (120, 232, 160))]:
        tag, l1, l2 = item["hooks"][key]
        d.text((px0 + 28, cy), f"【{tag}】", font=F(20), fill=col)
        d.text((px0 + 28, cy + 32), l1, font=F(22), fill=(255, 255, 255))
        d.text((px0 + 28, cy + 64), l2, font=F(18), fill=(185, 195, 210))
        cy += 116
    d.line([(px0 + 28, cy + 6), (cw - 68, cy + 6)], fill=(60, 70, 90), width=1)
    d.text((px0 + 28, cy + 22), f"封面 A：{item['cover_a']['main']} / {item['cover_a']['sub']}", font=F(18), fill=(255, 220, 120))
    d.text((px0 + 28, cy + 56), f"封面 B：{item['cover_b']['main']} / {item['cover_b']['sub']}", font=F(18), fill=(210, 225, 240))

    sheet.save(out_png, format="PNG", optimize=True)


def main() -> None:
    t0 = time.time()
    summary_rows = []
    ok_count = 0
    failed = []

    for idx, item in enumerate(ITEMS, 1):
        slug = item["slug"]
        ep_dir = OUT_ROOT / slug
        mp4 = ep_dir / f"{slug}_final.mp4"
        if not mp4.exists():
            mp4s = sorted(ep_dir.glob("*.mp4"))
            if not mp4s:
                failed.append((slug, "未找到视频文件"))
                continue
            mp4 = mp4s[0]

        ab_dir = ep_dir / "hook-ab"
        ab_dir.mkdir(parents=True, exist_ok=True)
        print(f"[{idx}/{len(ITEMS)}] Processing {slug} ...", flush=True)

        w, h, dur = probe_video(mp4)
        # Extract 2 distinct real frames for cover A & cover B
        frame_a = ab_dir / "_frame_a.png"
        frame_b = ab_dir / "_frame_b.png"
        extract_frame(mp4, min(3.5, dur * 0.2), frame_a)
        extract_frame(mp4, min(12.0, dur * 0.55), frame_b)

        # Render 3 hook clips
        hook_spec = [
            ("pain", "hook_pain.mp4", (255, 86, 82)),
            ("result", "hook_result.mp4", (0, 229, 212)),
            ("identity", "hook_identity.mp4", (110, 231, 155)),
        ]
        hook_imgs = []
        for hkey, hfile, acc in hook_spec:
            tag, l1, l2 = item["hooks"][hkey]
            ov = ab_dir / f"_ov_{hkey}.png"
            make_hook_overlay(w, h, tag, l1, l2, acc, ov)
            out_clip = ab_dir / hfile
            render_hook_clip(mp4, ov, out_clip)
            preview = ab_dir / f"_preview_{hkey}.png"
            extract_frame(out_clip, 1.5, preview)
            hook_imgs.append((f"{tag} ({hfile})", preview))
            ov.unlink(missing_ok=True)

        # Generate 2 covers via cover_gen.py
        cover_imgs = []
        for ckey, cframe, clbl in [("cover_a", frame_a, "封面 A（主推痛点/好奇）"), ("cover_b", frame_b, "封面 B（对照结果/反常识）")]:
            cfg = dict(item[ckey])
            cfg["screenshot"] = str(cframe)
            cfg_path = ab_dir / f"{ckey}.json"
            out_cov = ab_dir / f"{ckey}.png"
            cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            subprocess.run([sys.executable, str(COVER_GEN), "--config", str(cfg_path), "--out", str(out_cov)], check=True, stdout=subprocess.DEVNULL)
            cover_imgs.append((clbl, out_cov))

        # Build contact sheet
        contact_png = ab_dir / "contact-sheet.png"
        build_contact_sheet(slug, item, hook_imgs, cover_imgs, contact_png)

        # Clean up temporary intermediate preview frames
        for p in [frame_a, frame_b] + [p for _, p in hook_imgs]:
            p.unlink(missing_ok=True)

        # Write per-video README.md
        readme = f"""# 钩子 A/B 小样与封面对比：`{slug}`

- **排期**：{item['day']}
- **主题**：{item['topic']}
- **源视频**：`{mp4.name}`（`{w}×{h}`，{dur:.1f}s）
- **对比拼图**：`contact-sheet.png`

## 前 3 秒钩子三版本（MP4 小样）

| 版本 | 钩子类型 | 小样文件 | 主钩子文案 | 副钩子补充 |
|---|---|---|---|---|
| **A** | 痛点拦截 | `hook_pain.mp4` | {item['hooks']['pain'][1]} | {item['hooks']['pain'][2]} |
| **B** | 结果先行 | `hook_result.mp4` | {item['hooks']['result'][1]} | {item['hooks']['result'][2]} |
| **C** | 身份+低门槛 | `hook_identity.mp4` | {item['hooks']['identity'][1]} | {item['hooks']['identity'][2]} |

## 封面两版本（`1080×1440`）

| 版本 | 模板 | 主标题 | 副标题 | 文件 |
|---|---|---|---|---|
| **封面 A** | `{item['cover_a']['template']}` | {item['cover_a']['main']} | {item['cover_a']['sub']} | `cover_a.png` |
| **封面 B** | `{item['cover_b']['template']}` | {item['cover_b']['main']} | {item['cover_b']['sub']} | `cover_b.png` |

## 推荐首发组合
{item['pick']}
"""
        (ab_dir / "README.md").write_text(readme, encoding="utf-8")
        ok_count += 1
        summary_rows.append((item["day"], slug, item["topic"], item["hooks"]["pain"][1], item["cover_a"]["main"], item["cover_b"]["main"], item["pick"]))

    # Write master summary docs/hook-ab-20261212.md
    lines = [
        "# 未来 7 天排期：钩子 A/B 小样工厂汇总（2026-12-12）",
        "",
        f"- **覆盖范围**：`docs/inventory-plan-7days.md` 全部 **{ok_count}/{len(ITEMS)}** 条待发视频",
        f"- **单条产出**：3 个前 3 秒钩子小样（`hook_pain.mp4` / `hook_result.mp4` / `hook_identity.mp4`）+ 2 版封面（`cover_a.png` / `cover_b.png`）+ 对比拼图 `contact-sheet.png` + `README.md`",
        f"- **总计渲染**：{ok_count * 3} 条 3 秒钩子小样 + {ok_count * 2} 张新封面 + {ok_count} 张对比拼图（耗时 {time.time() - t0:.1f}s）",
        "",
        "| 排期 | Slug | 主题 | 痛点钩子主句 | 封面 A | 封面 B | 推荐首发组合 | 目录 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for day, slug, topic, h_pain, ca, cb, pick in summary_rows:
        lines.append(f"| {day} | `{slug}` | {topic} | {h_pain} | {ca} | {cb} | {pick} | `out/{slug}/hook-ab/` |")

    if failed:
        lines += ["", "## 失败 / 跳过项"]
        for s, reason in failed:
            lines.append(f"- `{s}`：{reason}")

    out_doc = ROOT / "docs" / "hook-ab-20261212.md"
    out_doc.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] {ok_count}/{len(ITEMS)} completed in {time.time() - t0:.1f}s -> {out_doc}", flush=True)


if __name__ == "__main__":
    main()
