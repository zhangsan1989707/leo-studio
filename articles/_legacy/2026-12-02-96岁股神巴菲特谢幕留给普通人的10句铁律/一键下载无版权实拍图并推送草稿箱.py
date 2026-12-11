#!/usr/bin/env python3
"""
一键完成三件事：
1. 从 Wikimedia Commons 下载 7 张已核验无版权/CC 授权的巴菲特真实高清配图到 assets/
2. 用巴菲特真实微笑肖像 + 2025 股东大会实拍图合成「实拍电影感 + 居中 1:1 安全区」爆款封面 cover.png
3. 自动上传封面与全部 9 张正文配图到微信素材库，并将文章推送到微信公众号草稿箱
"""

import json
import mimetypes
import os
import re
import urllib.parse
import urllib.request
import uuid

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ART_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(ART_DIR, "assets")
ENV_PATH = os.path.join(os.path.dirname(ART_DIR), ".env")
TITLE = "96岁巴菲特谢幕！留给普通人的10句铁律，句句救命"
HTML_FILE = "96岁巴菲特谢幕！留给普通人的10句铁律，句句救命_formatted.html"
SOURCE_URL = "https://www.berkshirehathaway.com/dec0126.pdf"

WIKIMEDIA_PHOTOS = [
    ("photo-01-buffett-portrait.jpg", "Warren_Buffett_KU_Visit.jpg"),
    ("photo-02-buffett-medal-2010.jpg", "Warren_Buffett_in_2010.jpg"),
    ("photo-03-obama-buffett-oval-office.jpg", "President_Barack_Obama_and_Warren_Buffett_in_the_Oval_Office,_July_14,_2010.jpg"),
    ("photo-04-berkshire-meeting-2025.jpg", "Berkshire_Hathaway_Annual_Meeting_2025.jpg"),
    ("photo-05-buffett-munger.jpg", "Buffett_&_Munger.jpg"),
    ("photo-06-buffett-house-omaha.jpg", "Buffett's_House.jpg"),
    ("photo-07-buffett-bill-gates-2015.jpg", "Kathy_Ireland,_Warren_Buffett_and_Bill_Gates_at_the_2015_Berkshire_Hathaway_Shareholders_Meeting.jpg"),
    ("photo-08-buffett-borsheims-2018.jpg", "2018_Berkshire_Sunday_at_Borsheims_(40132215790).jpg"),
]

HEADERS = {
    "User-Agent": "WeChatArticleBot/1.0 (https://commons.wikimedia.org; educational editorial use)"
}


def download_wikimedia_photos():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    for local_name, wiki_file in WIKIMEDIA_PHOTOS:
        dst = os.path.join(ASSETS_DIR, local_name)
        if os.path.isfile(dst) and os.path.getsize(dst) > 15_000:
            print(f"[已有实拍图] {local_name}")
            continue
        encoded = urllib.parse.quote(wiki_file, safe="(),'")
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=1400"
        print(f"[下载无版权实拍图] {local_name} <- {wiki_file}")
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        with open(dst, "wb") as fp:
            fp.write(data)
        # Convert & normalize to clean RGB JPEG <= 1400px wide for WeChat speed
        im = Image.open(dst).convert("RGB")
        if im.width > 1400:
            im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        im.save(dst, "JPEG", quality=90, optimize=True)
        print(f"   完成 ({im.width}x{im.height}, {os.path.getsize(dst)//1024}KB)")


def build_real_photo_cover():
    """用真实无版权实拍图合成 1800x766 电影感黑金纪念封面（核心人像与文字严格居中落在 1:1 安全区）。"""
    W, H = 1800, 766
    bg_path = os.path.join(ASSETS_DIR, "photo-04-berkshire-meeting-2025.jpg")
    portrait_path = os.path.join(ASSETS_DIR, "photo-01-buffett-portrait.jpg")

    # 1. Backdrop: 2025 Berkshire shareholder meeting darkened & blurred
    bg = Image.open(bg_path).convert("RGB")
    scale = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * scale), int(bg.height * scale)), Image.Resampling.LANCZOS)
    left = (bg.width - W) // 2
    top = (bg.height - H) // 2
    bg = bg.crop((left, top, left + W, top + H))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=4))
    bg = ImageEnhance.Brightness(bg).enhance(0.32)

    # 2. Place Buffett's real portrait prominently inside the center 1:1 safe zone (right half of safe zone)
    # Center 1:1 safe zone is x in [517, 1283]
    portrait = Image.open(portrait_path).convert("RGB")
    # Crop upper portrait nicely
    pw, ph = portrait.size
    portrait = portrait.crop((0, 0, pw, int(ph * 0.85)))
    target_h = H
    target_w = int(portrait.width * (target_h / portrait.height))
    portrait = portrait.resize((target_w, target_h), Image.Resampling.LANCZOS)
    portrait = ImageEnhance.Contrast(portrait).enhance(1.08)

    # Soft horizontal alpha feather so portrait melts smoothly into dark cinematic backdrop
    mask = Image.new("L", (target_w, target_h), 255)
    md = ImageDraw.Draw(mask)
    fade_l = int(target_w * 0.32)
    fade_r = int(target_w * 0.25)
    for x in range(fade_l):
        alpha = int(255 * (x / fade_l) ** 1.4)
        md.line([(x, 0), (x, target_h)], fill=alpha)
    for x in range(target_w - fade_r, target_w):
        alpha = int(255 * ((target_w - x) / fade_r) ** 1.4)
        md.line([(x, 0), (x, target_h)], fill=alpha)

    canvas = bg.convert("RGBA")
    px = 860  # Buffett's face sits cleanly inside center 1:1 safe zone [517..1283]
    canvas.paste(portrait.convert("RGBA"), (px, 0), mask)

    # Dark vignette overlay on bottom & left for high-contrast crisp typography
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(H // 2, H):
        a = int(195 * ((y - H // 2) / (H // 2)) ** 1.2)
        od.line([(0, y), (W, y)], fill=(12, 10, 8, a))
    for x in range(0, 960):
        a = int(165 * (1 - x / 960))
        od.line([(x, 0), (x, H)], fill=(12, 10, 8, a))
    canvas = Image.alpha_composite(canvas, overlay).convert("RGB")

    # 3. Crisp typography strictly inside center 1:1 safe zone (x: 545..1255)
    d = ImageDraw.Draw(canvas)
    font_bold = "/System/Library/Fonts/STHeiti Medium.ttc"
    font_reg = "/System/Library/Fonts/STHeiti Light.ttc"
    f_tag = ImageFont.truetype(font_bold, 25)
    f_h1 = ImageFont.truetype(font_bold, 72)
    f_h2 = ImageFont.truetype(font_bold, 66)
    f_sub = ImageFont.truetype(font_reg, 26)

    # Top gold commemorative pill inside safe zone
    d.rounded_rectangle([545, 76, 875, 128], radius=26, fill="#291E0E", outline="#F59E0B", width=2)
    d.text((572, 88), "1930 — 2026 · 时代谢幕", font=f_tag, fill="#FDE68A")

    # Main 2-line headline with subtle drop shadow (left side of 1:1 safe zone, zero overlap on face)
    def text_shadow(xy, txt, font, fill):
        x, y = xy
        d.text((x + 3, y + 3), txt, font=font, fill="#000000")
        d.text((x, y), txt, font=font, fill=fill)

    text_shadow((545, 430), "96岁巴菲特谢幕", f_h1, "#FFFFFF")
    text_shadow((545, 520), "留给世界10句铁律", f_h2, "#FBBF24")

    # Bottom pill inside safe zone
    d.rounded_rectangle([545, 622, 1245, 684], radius=16, fill="#1C1917", outline="#D97706", width=2)
    d.text((575, 639), "守钱底线 × 识人标准 × 人生复利（附收藏速查表）", font=f_sub, fill="#FDE68A")

    cover_path = os.path.join(ART_DIR, "cover.png")
    canvas.save(cover_path, "PNG")
    print(f"[真实实拍封面已合成] {cover_path}")


def load_env(path):
    env = {}
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def http_get_json(url):
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_post_json(url, payload):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json; charset=utf-8"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_post_file(url, field_name, filepath):
    boundary = "----WebKitFormBoundary" + uuid.uuid4().hex[:16]
    filename = os.path.basename(filepath)
    ctype = mimetypes.guess_type(filepath)[0] or "application/octet-stream"
    with open(filepath, "rb") as fp:
        file_bytes = fp.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def push_to_wechat():
    env = load_env(ENV_PATH)
    tok = http_get_json(
        f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={env['WECHAT_APPID']}&secret={env['WECHAT_SECRET']}"
    )
    if "access_token" not in tok:
        raise SystemExit(f"获取 access_token 失败：{tok}")
    token = tok["access_token"]

    cov = http_post_file(
        f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image",
        "media",
        os.path.join(ART_DIR, "cover.png"),
    )
    if "media_id" not in cov:
        raise SystemExit(f"封面上传失败：{cov}")

    with open(os.path.join(ART_DIR, HTML_FILE), encoding="utf-8") as fp:
        html = fp.read()

    for img_rel in sorted(set(re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html))):
        if img_rel.startswith("http"):
            continue
        up = http_post_file(
            f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={token}",
            "media",
            os.path.join(ART_DIR, img_rel),
        )
        if "url" not in up:
            raise SystemExit(f"正文配图上传失败 ({img_rel})：{up}")
        html = html.replace(img_rel, up["url"])
        print(f"[已上传微信素材] {img_rel}")

    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
    res = http_post_json(
        f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}",
        {
            "articles": [
                {
                    "title": TITLE,
                    "author": "Leohang",
                    "digest": plain[:90],
                    "content": html,
                    "content_source_url": SOURCE_URL,
                    "thumb_media_id": cov["media_id"],
                    "need_open_comment": 1,
                    "only_fans_can_comment": 0,
                }
            ]
        },
    )
    print("推送草稿箱结果：", res)


if __name__ == "__main__":
    download_wikimedia_photos()
    build_real_photo_cover()
    push_to_wechat()
