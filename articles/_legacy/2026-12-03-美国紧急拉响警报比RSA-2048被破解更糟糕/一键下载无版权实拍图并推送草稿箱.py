#!/usr/bin/env python3
"""
一键完成：
1. 从 Wikimedia Commons 自动下载 6 张已核验无版权/CC 授权高清实拍图到 assets/
2. 用 NSA 总部 + IBM 量子计算机实拍图合成「居中 1:1 安全区」高点击封面 cover.png
3. 自动上传封面与全部 8 张配图（6 张实拍图 + 2 张信息卡）并推送到微信公众号草稿箱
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
TITLE = "美国紧急拉响警报！比RSA-2048被破解更糟糕的事来了"
HTML_FILE = "美国紧急拉响警报！比RSA-2048被破解更糟糕的事来了_formatted.html"
SOURCE_URL = "https://thehackernews.com/2026/12/nsa-urges-immediate-post-quantum.html"

HEADERS = {
    "User-Agent": "WeChatArticleBot/1.0 (https://commons.wikimedia.org; educational editorial use)"
}

WIKIMEDIA_PHOTOS = [
    ("photo-01-nsa-hq.jpg", "National_Security_Agency_headquarters,_Fort_Meade,_Maryland.jpg"),
    ("photo-02-ibm-quantum.jpg", "IBM_Q_at_CES_(39660636671).jpg"),
    ("photo-03-sycamore-chip.jpg", "Sycamore_Quantum_Chip.jpg"),
    ("photo-04-bitcoins.jpg", "Bitcoins.jpg"),
    ("photo-05-cyber-ops.jpg", "Cybersecurity_Operations_at_Port_San_Antonio.jpg"),
    ("photo-06-cisa-seal.jpg", "Cybersecurity_and_Infrastructure_Security_Agency.jpg"),
]


def download_photos():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    for local_name, wiki_file in WIKIMEDIA_PHOTOS:
        dst = os.path.join(ASSETS_DIR, local_name)
        if os.path.isfile(dst) and os.path.getsize(dst) > 15_000:
            print(f"[已有实拍图] {local_name}")
            continue
        encoded = urllib.parse.quote(wiki_file, safe="(),'")
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=1400"
        print(f"[下载无版权实拍图] {local_name}")
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        with open(dst, "wb") as fp:
            fp.write(data)
        im = Image.open(dst).convert("RGB")
        if im.width > 1400:
            im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        im.save(dst, "JPEG", quality=90, optimize=True)


def build_cover():
    W, H = 1800, 766
    bg = Image.open(os.path.join(ASSETS_DIR, "photo-01-nsa-hq.jpg")).convert("RGB")
    sc = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * sc), int(bg.height * sc)), Image.Resampling.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width + W) // 2, (bg.height + H) // 2))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=3))).enhance(0.32)
    canvas = bg.convert("RGBA")

    fg = Image.open(os.path.join(ASSETS_DIR, "photo-02-ibm-quantum.jpg")).convert("RGB")
    tw = int(fg.width * (H / fg.height))
    fg = fg.resize((tw, H), Image.Resampling.LANCZOS)
    mask = Image.new("L", (tw, H), 255)
    md = ImageDraw.Draw(mask)
    fl, fr = int(tw * 0.36), int(tw * 0.25)
    for x in range(fl):
        md.line([(x, 0), (x, H)], fill=int(255 * (x / fl) ** 1.4))
    for x in range(tw - fr, tw):
        md.line([(x, 0), (x, H)], fill=int(255 * ((tw - x) / fr) ** 1.4))
    canvas.paste(fg.convert("RGBA"), (900, 0), mask)

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(H // 2, H):
        od.line([(0, y), (W, y)], fill=(12, 10, 18, int(210 * ((y - H // 2) / (H // 2)) ** 1.2)))
    for x in range(0, 980):
        od.line([(x, 0), (x, H)], fill=(12, 10, 18, int(165 * (1 - x / 980))))
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")

    d = ImageDraw.Draw(canvas)
    f_b = "/System/Library/Fonts/STHeiti Medium.ttc"
    f_r = "/System/Library/Fonts/STHeiti Light.ttc"
    ftag = ImageFont.truetype(f_b, 25)
    fh1 = ImageFont.truetype(f_b, 68)
    fh2 = ImageFont.truetype(f_b, 64)
    fsub = ImageFont.truetype(f_r, 25)

    # Strictly inside center 1:1 safe zone (x: 545..1255)
    d.rounded_rectangle([545, 76, 940, 128], radius=26, fill="#7F1D1D", outline="#EF4444", width=2)
    d.text((572, 88), "NSA 紧急警报 · 八巨头联署", font=ftag, fill="#FECACA")

    def ts(xy, txt, fn, col):
        d.text((xy[0] + 3, xy[1] + 3), txt, font=fn, fill="#000000")
        d.text(xy, txt, font=fn, fill=col)

    ts((545, 420), "比RSA-2048被破更糟", fh1, "#FFFFFF")
    ts((545, 510), "密码圈核弹级警告", fh2, "#FBBF24")
    d.rounded_rectangle([545, 614, 1248, 676], radius=16, fill="#111827", outline="#EF4444", width=2)
    d.text((572, 631), "币圈爆仓14亿 · 附普通人与站长4步自查表", font=fsub, fill="#FEF3C7")

    cover_path = os.path.join(ART_DIR, "cover.png")
    canvas.save(cover_path, "PNG")
    print(f"[已合成居中实拍封面] {cover_path}")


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
            raise SystemExit(f"配图上传失败 ({img_rel})：{up}")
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
    download_photos()
    build_cover()
    push_to_wechat()
