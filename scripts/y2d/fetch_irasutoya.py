#!/usr/bin/env python3
"""
从 irasutoya.com 搜索并下载透明底 PNG 插画素材，自动裁切多余透明留白。
"""

import argparse
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from asset_utils import remove_solid_bg_and_crop

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def search_and_download(query: str, out_path: Path) -> Path:
    r = requests.get("https://www.irasutoya.com/search", params={"q": query}, headers=HEADERS, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # 仅提取搜索结果主列表中的卡片链接
    post_url = None
    for sel in ("div.boxmeta a[href]", "div.boxim a[href]", "h2.title a[href]", "div.post-title a[href]"):
        for a in soup.select(sel):
            href = a.get("href", "")
            if "irasutoya.com/" in href and "blog-post" in href and "#" not in href:
                post_url = href
                break
        if post_url:
            break

    if not post_url:
        raise RuntimeError(f"未在 irasutoya.com 搜索到结果: {query}")

    pr = requests.get(post_url, headers=HEADERS, timeout=20)
    pr.raise_for_status()
    psoup = BeautifulSoup(pr.text, "html.parser")

    title = (psoup.select_one("h2.title") or psoup.select_one("title")).get_text(strip=True)
    img_url = None
    for a in psoup.select("div.entry a[href]"):
        href = a.get("href", "")
        if any(ext in href.lower() for ext in (".png", ".jpg", ".jpeg", "googleusercontent.com", "bp.blogspot.com")):
            if a.select_one("img"):
                img_url = urljoin(post_url, href)
                break

    if not img_url:
        for img in psoup.select("div.entry img[src]"):
            src = img.get("src", "")
            if "googleusercontent.com" in src or "bp.blogspot.com" in src:
                img_url = urljoin(post_url, src)
                break

    if not img_url:
        raise RuntimeError(f"未能从页面提取图片链接: {post_url}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ir = requests.get(img_url, headers=HEADERS, timeout=20)
    ir.raise_for_status()
    out_path.write_bytes(ir.content)
    print(f"[DL] {query} -> {title} -> {out_path}")
    return remove_solid_bg_and_crop(out_path, out_path=out_path)


def main():
    parser = argparse.ArgumentParser(description="搜索并下载 Irasutoya 插画")
    parser.add_argument("--query", required=True, help="日语搜索关键词")
    parser.add_argument("--out", required=True, type=Path, help="输出 PNG 路径")
    args = parser.parse_args()
    search_and_download(args.query, args.out)


if __name__ == "__main__":
    main()
