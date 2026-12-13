#!/usr/bin/env python3
"""
一键完成 2026-12-05 批次全部 3 篇文章：
1. 从 Wikimedia Commons 自动下载全部 13 张已核验无版权/CC 授权高清实拍图
2. 用真实无版权实拍图合成 3 张「居中 1:1 安全区」电影感封面 cover.png
3. 自动查重微信公众号草稿箱，上传封面与全部配图，并将 3 篇依次推送到草稿箱

运行方式：
/opt/homebrew/bin/python3.13 "/Users/USER/Desktop/My-Vault/07-文章/草稿/2026-12-05-三篇最新AI与芯片热点/一键下载实拍图并推送3篇到草稿箱.py"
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
        "dir": "01-黄仁勋国会爆猛料白宫曾要抽成50特朗普急赴台积电",
        "title": "黄仁勋国会爆猛料！白宫曾要抽成50%，特朗普急赴台积电",
        "source_url": "https://www.wsls.com/business/2026/12/04/trump-heads-to-arizona-to-highlight-jobs-tied-to-ai-boom-after-a-week-of-bruising-nvidia-headlines/",
        "photos": [
            ("photo-01-jensen-stanford-2026.jpg", "Jensen_huang_stanford_2026-04-30_035.jpg"),
            ("photo-02-white-house.jpg", "White_House_(South_Lawn).jpeg"),
            ("photo-03-cleanroom-fab.jpg", "Semiconductor_clean_room.jpg"),
            ("photo-04-silicon-wafer.jpg", "Silicon_wafer.jpg"),
            ("photo-05-senate-floor.jpg", "United_States_Senate_Floor.jpg"),
        ],
        "cover": {
            "bg": "photo-02-white-house.jpg",
            "fg": "photo-01-jensen-stanford-2026.jpg",
            "badge": "闭门证词猛料 · 芯片账本",
            "badge_bg": "#7F1D1D",
            "badge_border": "#EF4444",
            "badge_fg": "#FECACA",
            "h1": "白宫曾要抽成50%",
            "h2": "特朗普急赴台积电",
            "h2_col": "#FBBF24",
            "sub": "H200敲定25%分成 · 附3大芯片风向标",
        },
    },
    {
        "dir": "02-Gemini-4连发3大省钱王炸免费12小时缓存",
        "title": "Gemini 4连发3大省钱王炸！免费12小时缓存（附配置）",
        "source_url": "https://aistudio.google.com/docs/changelog",
        "photos": [
            ("photo-01-googleplex-hq.jpg", "Googleplex_HQ_(cropped).jpg"),
            ("photo-02-google-campus.jpg", "Google_Campus,_Mountain_View,_CA.jpg"),
            ("photo-03-datacenter-rack.jpg", "Galileo_supercomputer_rack.jpg"),
            ("photo-04-server-rack.jpg", "IBM_server_rack_internals_-_IMG_0573.jpg"),
        ],
        "cover": {
            "bg": "photo-01-googleplex-hq.jpg",
            "fg": None,
            "badge": "12.04 官方更新 · 附配置",
            "badge_bg": "#0C4A6E",
            "badge_border": "#38BDF8",
            "badge_fg": "#BAE6FD",
            "h1": "Gemini 4连发3王炸",
            "h2": "免费12小时SSD缓存",
            "h2_col": "#38BDF8",
            "sub": "动态加工具不破缓存 · Live语音快3倍+",
        },
    },
    {
        "dir": "03-查尔斯国王急召英伟达OpenAI十条AI红线定了",
        "title": "查尔斯国王急召英伟达OpenAI！10条AI红线定了",
        "source_url": "https://moneywise.com/news/top-stories/king-charles-ai-guardrails-silicon-valley-principles",
        "photos": [
            ("photo-01-king-charles.jpg", "Buckingham_Palace_reception_(52873620373).jpg"),
            ("photo-02-jensen-2023.jpg", "Jensen_Huang_20231109_(cropped2).jpg"),
            ("photo-03-googleplex.jpg", "Googleplex_HQ_(cropped).jpg"),
            ("photo-04-white-house.jpg", "White_House_(South_Lawn).jpeg"),
        ],
        "cover": {
            "bg": "photo-01-king-charles.jpg",
            "fg": "photo-02-jensen-2023.jpg",
            "badge": "12.04 全球监管 · 10条护栏",
            "badge_bg": "#451A03",
            "badge_border": "#F59E0B",
            "badge_fg": "#FDE68A",
            "h1": "英王急召英伟达OpenAI",
            "h2": "10条AI红线正式敲定",
            "h2_col": "#FBBF24",
            "sub": "野蛮生长终结 · 附2027普通人3大红利",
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
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(radius=3))).enhance(0.35)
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
    fh1 = ImageFont.truetype(f_b, 66)
    fh2 = ImageFont.truetype(f_b, 64)
    fsub = ImageFont.truetype(f_r, 25)

    d.rounded_rectangle([545, 76, 945, 128], radius=26, fill=cfg["badge_bg"], outline=cfg["badge_border"], width=2)
    d.text((572, 88), cfg["badge"], font=ftag, fill=cfg["badge_fg"])

    def ts(xy, txt, fn, col):
        d.text((xy[0] + 3, xy[1] + 3), txt, font=fn, fill="#000000")
        d.text(xy, txt, font=fn, fill=col)

    ts((545, 424), cfg["h1"], fh1, "#FFFFFF")
    ts((545, 514), cfg["h2"], fh2, cfg["h2_col"])
    d.rounded_rectangle([545, 616, 1248, 678], radius=16, fill="#0F172A", outline=cfg["badge_border"], width=2)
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
    for idx, item in enumerate(ARTICLES, 1):
        art_dir = os.path.join(BATCH_DIR, item["dir"])
        print(f"\n=== [{idx}/3] 准备配图与封面：{item['title']} ===")
        download_photos(art_dir, item["photos"])
        build_centered_real_cover(art_dir, item["cover"])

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
