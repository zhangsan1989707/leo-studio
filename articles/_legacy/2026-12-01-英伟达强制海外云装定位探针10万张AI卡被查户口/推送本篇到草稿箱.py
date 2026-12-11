#!/usr/bin/env python3
"""一键将《英伟达强制海外云装“定位探针”！10万张AI卡被查户口》推送到微信公众号草稿箱。"""

import json
import mimetypes
import os
import re
import urllib.request
import uuid

ART_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(os.path.dirname(ART_DIR), ".env")
TITLE = "英伟达强制海外云装“定位探针”！10万张AI卡被查户口"
HTML_FILE = "英伟达强制海外云装“定位探针”！10万张AI卡被查户口_formatted.html"
SOURCE_URL = "https://www.stocktitan.net/articles/nvidia-export-controls-fleet-intelligence-chip-location-2026"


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
    print("推送结果：", res)


if __name__ == "__main__":
    main()
