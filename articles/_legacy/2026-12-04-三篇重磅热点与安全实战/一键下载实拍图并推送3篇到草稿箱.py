#!/usr/bin/env python3
"""
一键完成 2026-12-04 批次全部 3 篇文章：
1. 从 Wikimedia Commons 自动下载全部 14 张已核验无版权/CC 授权高清实拍图
2. 用真实无版权实拍图合成 3 张「居中 1:1 安全区」电影感封面 cover.png
3. 自动查重微信公众号草稿箱，上传封面与全部配图，并将 3 篇依次推送到草稿箱

运行方式：
/opt/homebrew/bin/python3 "/Users/USER/Desktop/My-Vault/07-文章/草稿/2026-12-04-三篇重磅热点与安全实战/一键下载实拍图并推送3篇到草稿箱.py"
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
        "dir": "01-黄仁勋参议院听证会认错商务部长被传唤",
        "title": "黄仁勋参议院听证会认错！美商务部长被传唤，刑事调查悬了",
        "source_url": "https://www.banking.senate.gov/download/huang-testimony-12-3-26",
        "photos": [
            ("photo-01-jensen-stanford-2026.jpg", "Jensen_huang_stanford_2026-04-30_035.jpg"),
            ("photo-02-senate-floor.jpg", "United_States_Senate_Floor.jpg"),
            ("photo-03-warren-portrait.jpg", "Elizabeth_Warren,_official_portrait,_114th_Congress.jpg"),
            ("photo-04-jensen-2023.jpg", "Jensen_Huang_20231109_(cropped2).jpg"),
            ("photo-05-datacenter-rack.jpg", "Galileo_supercomputer_rack.jpg"),
        ],
        "cover": {
            "bg": "photo-02-senate-floor.jpg",
            "fg": "photo-04-jensen-2023.jpg",
            "badge": "12.03 参议院公开听证",
            "badge_bg": "#7F1D1D",
            "badge_border": "#EF4444",
            "badge_fg": "#FECACA",
            "h1": "黄仁勋参议院认错",
            "h2": "商务部长惨遭传唤",
            "h2_col": "#FBBF24",
            "sub": "沃伦威胁刑事移交 · 附3步算力避险清单",
        },
    },
    {
        "dir": "02-比特币单日暴跌14八巨头深夜逼宫加密升级",
        "title": "比特币单日暴跌14%！八巨头深夜逼宫加密升级，底牌漏了",
        "source_url": "https://www.theguardian.com/technology/2026/dec/03/microsoft-google-apple-anthropic-open-ai-joint-statement-urge-to-switch-to-advanced-encryption",
        "photos": [
            ("photo-01-holding-bitcoin.jpg", "Holding_Bitcoin_cryptocurrency_coin.jpg"),
            ("photo-02-nsa-hq.jpg", "National_Security_Agency_headquarters,_Fort_Meade,_Maryland.jpg"),
            ("photo-03-ibm-quantum.jpg", "IBM_Q_at_CES_(39660636671).jpg"),
            ("photo-04-sycamore-chip.jpg", "Sycamore_Quantum_Chip.jpg"),
            ("photo-05-wall-street.jpg", "Wall_Street_-_New_York_Stock_Exchange.jpg"),
        ],
        "cover": {
            "bg": "photo-01-holding-bitcoin.jpg",
            "fg": "photo-03-ibm-quantum.jpg",
            "badge": "四年最大单日跌幅 · 暴跌14%",
            "badge_bg": "#451A03",
            "badge_border": "#F59E0B",
            "badge_fg": "#FDE68A",
            "h1": "比特币单日暴跌14%",
            "h2": "八巨头深夜逼宫换锁",
            "h2_col": "#FBBF24",
            "sub": "砸穿52702美元 · 附个人资产4条守则",
        },
    },
    {
        "dir": "03-GitHub惊现487个带毒Claude技能与假MCP",
        "title": "GitHub惊现487个带毒Claude技能与假MCP！18秒掏空钱包",
        "source_url": "https://thehackernews.com/2026/12/fake-mcp-servers-on-github-target.html",
        "photos": [
            ("photo-01-github-workshop.jpg", "GitHub_Workshop_(8978326348).jpg"),
            ("photo-02-cyber-ops.jpg", "Cybersecurity_Operations_at_Port_San_Antonio.jpg"),
            ("photo-03-bitcoins.jpg", "Bitcoins.jpg"),
            ("photo-04-server-rack.jpg", "IBM_server_rack_internals_-_IMG_0573.jpg"),
        ],
        "cover": {
            "bg": "photo-02-cyber-ops.jpg",
            "fg": None,
            "badge": "开发者高危预警 · 立刻自查",
            "badge_bg": "#7F1D1D",
            "badge_border": "#EF4444",
            "badge_fg": "#FECACA",
            "h1": "487个带毒Skill曝光",
            "h2": "假MCP 18秒掏空钱包",
            "h2_col": "#34D399",
            "sub": "审批弹窗前已中招 · 附3条本地排雷命令",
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
    fh1 = ImageFont.truetype(f_b, 68)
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
