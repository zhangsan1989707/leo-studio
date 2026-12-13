#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将 gpt62_wechat 交付包推送到「AI输出小能手」公众号草稿箱。

- 复用 wechat-draft-publisher 的凭证/上传能力，不修改 skill 源码
- 把 index.html 的 <style> 类样式内联，剔除内部备注、资料来源、封面占位图
- payload 遵循全局规则：原创开、留言开、非仅粉丝可评，作者 LeoHang
"""
import os
import re
import sys
import json
import requests
from bs4 import BeautifulSoup

BASE = "/Users/USER/Desktop/My-Vault/07-文章/草稿/gpt62_wechat"
SKILL = "/Users/USER/.claude/skills/wechat-draft-publisher"
sys.path.insert(0, SKILL)
from publisher import WeChatPublisher


def build_content():
    with open(os.path.join(BASE, "index.html"), encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "html.parser")

    style_tag = soup.find("style")
    css = style_tag.get_text() if style_tag else ""

    # CSS 变量展开为字面值，避免微信端不识别 var()
    variables = {}
    for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", css):
        variables[name] = value.strip()

    def expand(text):
        for name, value in variables.items():
            text = text.replace("var(%s)" % name, value)
        return text

    # 类/标签选择器规则内联到元素；跳过伪类(:root/:after/:hover)
    for selector_group, decls in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        decls = expand(decls).strip()
        if not decls:
            continue
        for sel in selector_group.split(","):
            sel = sel.strip()
            if not sel or ":" in sel:
                continue
            try:
                matched = soup.select(sel)
            except Exception:
                continue
            for el in matched:
                prev = el.get("style", "")
                el["style"] = (prev + ";" + decls) if prev else decls

    # 移除 style / head / footer(资料来源+内部备注) / hero(封面图区)
    for tag in soup.find_all(["style", "head", "footer"]):
        tag.decompose()
    hero = soup.select_one(".hero")
    if hero:
        hero.decompose()

    # 在三处章节标题后插入配图（章节头图）+ 简短图注
    figure_specs = [
        ("Astra vs. Sol", "assets/illustration-dual-model.jpg",
         "Astra 冲上限，Sol 拼效率：两款模型面向不同工作负载"),
        ("GPT-6.2 Astra：从", "assets/illustration-astra-pro.jpg",
         "Astra 的目标是交付可直接使用的专业成果"),
        ("GPT-6.2 Sol：日常工作主力", "assets/illustration-sol-daily.jpg",
         "Sol 面向高频日常工作，强调效率与成本"),
    ]
    for key, src, caption in figure_specs:
        target = next((h for h in soup.find_all("h2") if key in h.get_text()), None)
        if target is None:
            raise RuntimeError("未找到插图锚点：%s" % key)
        fig = soup.new_tag("figure")
        fig["style"] = "margin:20px 0 26px;"
        imgtag = soup.new_tag("img")
        imgtag["src"] = src
        imgtag["alt"] = caption
        imgtag["style"] = "display:block;width:100%;max-width:100%;height:auto;border-radius:8px;"
        cap = soup.new_tag("figcaption")
        cap["style"] = "text-align:center;color:#98a1af;font-size:12px;margin-top:8px;"
        cap.string = caption
        fig.append(imgtag)
        fig.append(cap)
        target.insert_after(fig)

    main = soup.find("main")
    content = "".join(str(c) for c in main.contents) if main else str(soup)

    # 校验：不得残留内部备注 / 资料来源 / 本地路径
    banned = ["排版建议", "assets/cover.png", "延伸阅读", "资料来源", "<style"]
    hits = [b for b in banned if b in content]
    if hits:
        raise RuntimeError("正文仍含违规内容，已中止：%s" % hits)

    # 推送版：保留相对路径，由 publisher 上传后替换为微信 URL
    with open(os.path.join(BASE, "article_wechat_ready.html"), "w", encoding="utf-8") as f:
        f.write(content)
    print("✓ 推送版正文已生成：article_wechat_ready.html（%d 字符，3 张配图）" % len(content))

    # 预览版：图片转 base64 内嵌，确保本地/预览面板可离线查看
    import base64
    def embed(match):
        src = match.group(1)
        path = os.path.join(BASE, src)
        if src.startswith("assets/") and os.path.exists(path):
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode()
            ext = "jpeg" if src.lower().endswith(".jpg") else "png"
            return 'src="data:image/%s;base64,%s"' % (ext, data)
        return match.group(0)
    preview = re.sub(r'src="([^"]+)"', embed, content)
    preview_wrap = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>预览 - OpenAI 发布 GPT-6.2 Astra 与 Sol</title>'
        '<style>body{margin:0;background:#f3f5f8}'
        '.wrap{max-width:760px;margin:0 auto;background:#fff;padding:0 28px 56px}'
        '</style></head><body><div class="wrap">%s</div></body></html>'
    ) % preview
    with open(os.path.join(BASE, "article_preview.html"), "w", encoding="utf-8") as f:
        f.write(preview_wrap)
    print("✓ 预览版已生成：article_preview.html（图片已内嵌，可直接查看）")
    return content


def trunc(text, n):
    raw = text.encode("utf-8")
    return text if len(raw) <= n else raw[:n].decode("utf-8", "ignore")


def main():
    content = build_content()

    pub = WeChatPublisher()
    cover = os.path.join(BASE, "assets", "cover.png")
    thumb = pub.upload_image(cover)

    # 上传正文配图并替换为微信 URL（去掉 data URI 干扰，处理相对路径）
    content = pub._upload_content_images(content, BASE)
    print("✓ 正文配图已上传并替换为微信 URL")

    token = pub.get_access_token()
    url = "%s/draft/add?access_token=%s" % (pub.BASE_URL, token)

    title = "OpenAI 发布 GPT-6.2 Astra 与 Sol 两款模型"
    digest = trunc(
        "OpenAI 推出 GPT-6.2 Astra 与 Sol：一个冲复杂专业任务，一个做高频日常工作，AI 竞争从“回答”走向“交付”。",
        120,
    )

    article = {
        "title": title,
        "author": "Leohang",
        "digest": digest,
        "content": content,
        "content_source_url": "",
        "thumb_media_id": thumb,
        "show_cover_pic": 1,
        "need_open_comment": 1,
        "only_fans_can_comment": 0,
        "need_open_original": 1,
    }
    payload = json.dumps({"articles": [article]}, ensure_ascii=False).encode("utf-8")
    resp = requests.post(
        url,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=30,
    )
    result = resp.json()
    if result.get("errcode", 0) != 0:
        raise RuntimeError("草稿创建失败：%s" % result)

    print("✓ 草稿创建成功")
    print("  title    :", title)
    print("  author   :", article["author"])
    print("  media_id :", result.get("media_id"))
    print("  留言/原创: need_open_comment=1, only_fans_can_comment=0, need_open_original=1")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("✗ 推送失败：%s" % e)
        sys.exit(1)
