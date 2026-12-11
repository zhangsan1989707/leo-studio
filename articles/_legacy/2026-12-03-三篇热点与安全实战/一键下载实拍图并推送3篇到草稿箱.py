#!/usr/bin/env python3
"""
一键完成 2026-12-03 批次全部 3 篇文章：
1. 从 Wikimedia Commons 自动下载全部已核验无版权/CC 授权高清实拍图到各篇 assets/
2. 用真实无版权实拍图合成 3 张「居中 1:1 安全区」电影感封面 cover.png
3. 自动查重公众号草稿箱，上传封面与全部正文配图，并将 3 篇依次推送到草稿箱

运行方式：
/opt/homebrew/bin/python3 "/Users/USER/Desktop/My-Vault/07-文章/草稿/2026-12-03-三篇热点与安全实战/一键下载实拍图并推送3篇到草稿箱.py"
"""

import json
import mimetypes
import os
import re
import urllib.parse
import urllib.request
import uuid

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(os.path.dirname(BATCH_DIR), ".env")

HEADERS = {
    "User-Agent": "WeChatArticleBot/1.0 (https://commons.wikimedia.org; educational editorial use)"
}

ARTICLES = [
    {
        "dir": "01-亚马逊开源1.1万亿参数Ergo模型与算力变天",
        "title": "亚马逊开源1.1万亿参数模型！每秒狂飙2200词，算力变天",
        "source_url": "https://www.aboutamazon.com/news/aws/aws-re-invent-2026-ai-news-updates",
        "photos": [
            ("photo-01-amazon-spheres.jpg", "Amazon_Spheres.jpg"),
            ("photo-02-amazon-spheres-2018.jpg", "Amazon_Spheres_2018.jpg"),
            ("photo-03-galileo-supercomputer.jpg", "Galileo_supercomputer_rack.jpg"),
            ("photo-04-silicon-wafer.jpg", "Silicon_wafer.jpg"),
            ("photo-05-server-rack.jpg", "IBM_server_rack_internals_-_IMG_0573.jpg"),
        ],
        "cover": {
            "bg": "photo-01-amazon-spheres.jpg",
            "fg": "photo-04-silicon-wafer.jpg",
            "badge": "AWS re:Invent · 算力变局",
            "badge_bg": "#0C4A6E",
            "badge_border": "#38BDF8",
            "badge_fg": "#BAE6FD",
            "h1": "亚马逊开源1.1万亿",
            "h2": "每秒2200词算力变天",
            "h2_col": "#38BDF8",
            "sub": "百万输入仅1美元 · 附4步降本清单",
        },
    },
    {
        "dir": "02-巴菲特生前最后一个预言应验离世首日深V翻红",
        "title": "巴菲特生前最后一个预言应验了！离世首日股价深V翻红",
        "source_url": "https://fortune.com/2026/12/02/warren-buffett-berkshire-hathaway-share-price-day-after-death-prediction/",
        "photos": [
            ("photo-01-nyse-wall-street.jpg", "Wall_Street_-_New_York_Stock_Exchange.jpg"),
            ("photo-02-buffett-portrait.jpg", "Warren_Buffett_KU_Visit.jpg"),
            ("photo-03-berkshire-meeting-2025.jpg", "Berkshire_Hathaway_Annual_Meeting_2025.jpg"),
            ("photo-04-buffett-munger.jpg", "Buffett_&_Munger.jpg"),
            ("photo-05-kiewit-plaza.jpg", "KiewitPlaza.jpg"),
            ("photo-06-buffett-borsheims-2018.jpg", "2018_Berkshire_Sunday_at_Borsheims_(40132215790).jpg"),
        ],
        "cover": {
            "bg": "photo-01-nyse-wall-street.jpg",
            "fg": "photo-02-buffett-portrait.jpg",
            "badge": "12.02 美股收盘 · 预言成真",
            "badge_bg": "#451A03",
            "badge_border": "#F59E0B",
            "badge_fg": "#FDE68A",
            "h1": "巴菲特最后预言应验",
            "h2": "离世首日深V翻红",
            "h2_col": "#FBBF24",
            "sub": "从-1.05%拉回+0.39% · 市值守住1.22万亿",
        },
    },
    {
        "dir": "03-别让Coding-Agent自动装包npm蠕虫防投毒实战",
        "title": "别让Coding Agent自动装包！npm蠕虫爆发，3招锁死防火墙",
        "source_url": "https://snyk.io/blog/evo-dependency-firewall-open-preview/",
        "photos": [
            ("photo-01-cyber-ops.jpg", "Cybersecurity_Operations_at_Port_San_Antonio.jpg"),
            ("photo-02-github-workshop.jpg", "GitHub_Workshop_(8978326348).jpg"),
            ("photo-03-server-rack.jpg", "IBM_server_rack_internals_-_IMG_0573.jpg"),
            ("photo-04-cisa-cyber.jpg", "Cybersecurity_and_Infrastructure_Security_Agency.jpg"),
        ],
        "cover": {
            "bg": "photo-01-cyber-ops.jpg",
            "fg": None,
            "badge": "高危预警 · Agent 安全",
            "badge_bg": "#7F1D1D",
            "badge_border": "#EF4444",
            "badge_fg": "#FECACA",
            "h1": "别让Agent自动装包",
            "h2": "3招锁死npm蠕虫",
            "h2_col": "#34D399",
            "sub": "Snyk依赖防火墙 × Hook拦截（附配置）",
        },
    },
]


def download_photos(art_dir, photos):
    assets_dir = os.path.join(art_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    for local_name, wiki_file in photos:
        dst = os.path.join(assets_dir, local_name)
        if os.path.isfile(dst) and os.path.getsize(dst) > 15_000:
            print(f"  [已有实拍图] {local_name}")
            continue
        encoded = urllib.parse.quote(wiki_file, safe="(),'")
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width=1400"
        print(f"  [下载无版权实拍图] {local_name}")
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        with open(dst, "wb") as fp:
            fp.write(data)
        im = Image.open(dst).convert("RGB")
        if im.width > 1400:
            im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        im.save(dst, "JPEG", quality=90, optimize=True)


def build_centered_real_cover(art_dir, cfg):
    W, H = 1800, 766
    assets_dir = os.path.join(art_dir, "assets")
    bg = Image.open(os.path.join(assets_dir, cfg["bg"])).convert("RGB")
    sc = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * sc), int(bg.height * sc)), Image.Resampling.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width + W) // 2, (bg.height + H) // 2))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=3))).enhance(0.36)
    canvas = bg.convert("RGBA")

    if cfg.get("fg"):
        fg = Image.open(os.path.join(assets_dir, cfg["fg"])).convert("RGB")
        fw, fh = fg.size
        fg = fg.crop((0, 0, fw, int(fh * 0.88)))
        tw = int(fg.width * (H / fg.height))
        fg = fg.resize((tw, H), Image.Resampling.LANCZOS)
        mask = Image.new("L", (tw, H), 255)
        md = ImageDraw.Draw(mask)
        fl, fr = int(tw * 0.34), int(tw * 0.25)
        for x in range(fl):
            md.line([(x, 0), (x, H)], fill=int(255 * (x / fl) ** 1.4))
        for x in range(tw - fr, tw):
            md.line([(x, 0), (x, H)], fill=int(255 * ((tw - x) / fr) ** 1.4))
        canvas.paste(fg.convert("RGBA"), (860, 0), mask)

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(H // 2, H):
        od.line([(0, y), (W, y)], fill=(10, 14, 22, int(205 * ((y - H // 2) / (H // 2)) ** 1.2)))
    for x in range(0, 980):
        od.line([(x, 0), (x, H)], fill=(10, 14, 22, int(155 * (1 - x / 980))))
    canvas = Image.alpha_composite(canvas, ov).convert("RGB")

    d = ImageDraw.Draw(canvas)
    f_b = "/System/Library/Fonts/STHeiti Medium.ttc"
    f_r = "/System/Library/Fonts/STHeiti Light.ttc"
    ftag = ImageFont.truetype(f_b, 25)
    fh1 = ImageFont.truetype(f_b, 68)
    fh2 = ImageFont.truetype(f_b, 66)
    fsub = ImageFont.truetype(f_r, 26)

    # All text strictly inside center 1:1 safe zone (x: 545..1255)
    d.rounded_rectangle([545, 76, 915, 128], radius=26, fill=cfg["badge_bg"], outline=cfg["badge_border"], width=2)
    d.text((572, 88), cfg["badge"], font=ftag, fill=cfg["badge_fg"])

    def ts(xy, txt, fn, col):
        d.text((xy[0] + 3, xy[1] + 3), txt, font=fn, fill="#000000")
        d.text(xy, txt, font=fn, fill=col)

    ts((545, 424), cfg["h1"], fh1, "#FFFFFF")
    ts((545, 514), cfg["h2"], fh2, cfg["h2_col"])
    d.rounded_rectangle([545, 616, 1245, 678], radius=16, fill="#0F172A", outline=cfg["badge_border"], width=2)
    d.text((575, 633), cfg["sub"], font=fsub, fill="#F8FAFC")

    cover_path = os.path.join(art_dir, "cover.png")
    canvas.save(cover_path, "PNG")
    print(f"  [已合成居中实拍封面] {cover_path}")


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


def main():
    # Step 1 & 2: Download real photos + synthesize covers for all 3 articles
    for idx, item in enumerate(ARTICLES, 1):
        art_dir = os.path.join(BATCH_DIR, item["dir"])
        print(f"\n=== [{idx}/3] 准备配图与封面：{item['title']} ===")
        download_photos(art_dir, item["photos"])
        build_centered_real_cover(art_dir, item["cover"])

    # Step 3: Push all 3 to WeChat Draft Box
    env = load_env(ENV_PATH)
    tok = http_get_json(
        f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={env['WECHAT_APPID']}&secret={env['WECHAT_SECRET']}"
    )
    if "access_token" not in tok:
        raise SystemExit(f"获取 access_token 失败：{tok}")
    token = tok["access_token"]

    existing_titles = set()
    try:
        bg = http_post_json(
            f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}",
            {"offset": 0, "count": 20, "no_content": 1},
        )
        for it in bg.get("item", []):
            for ni in it.get("content", {}).get("news_item", []):
                existing_titles.add(ni.get("title", ""))
    except Exception:
        pass

    print("\n=== 开始推送 3 篇到微信公众号草稿箱 ===")
    for item in ARTICLES:
        title = item["title"]
        if title in existing_titles:
            print(f"[跳过-草稿箱已存在] {title}")
            continue
        art_dir = os.path.join(BATCH_DIR, item["dir"])
        html_path = os.path.join(art_dir, f"{title}_formatted.html")
        cover_path = os.path.join(art_dir, "cover.png")

        cov = http_post_file(
            f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image",
            "media",
            cover_path,
        )
        if "media_id" not in cov:
            print(f"[失败-封面上传] {title} | {cov}")
            continue

        with open(html_path, encoding="utf-8") as fp:
            html = fp.read()

        img_ok = True
        for img_rel in sorted(set(re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html))):
            if img_rel.startswith("http"):
                continue
            up = http_post_file(
                f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={token}",
                "media",
                os.path.join(art_dir, img_rel),
            )
            if "url" not in up:
                print(f"[失败-配图上传] {img_rel} | {up}")
                img_ok = False
                break
            html = html.replace(img_rel, up["url"])
        if not img_ok:
            continue

        plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
        res = http_post_json(
            f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}",
            {
                "articles": [
                    {
                        "title": title,
                        "author": "Leohang",
                        "digest": plain[:90],
                        "content": html,
                        "content_source_url": item["source_url"],
                        "thumb_media_id": cov["media_id"],
                        "need_open_comment": 1,
                        "only_fans_can_comment": 0,
                    }
                ]
            },
        )
        if "media_id" in res:
            print(f"[推送成功] {title}")
        else:
            print(f"[推送失败] {title} | {res}")


if __name__ == "__main__":
    main()
