"""现代极简风 Markdown -> 微信合规 HTML 渲染与文章构建模块。"""

from __future__ import annotations

import html as html_lib
import re
from pathlib import Path
from typing import Any

from .common import OUT_ARTICLES_DIR, load_article_bundle, resolve_mp_env
from .cover_builder import download_wiki_photos, generate_cover

def _render_inline_md(text: str) -> str:
    escaped = html_lib.escape(text)
    # inline code
    escaped = re.sub(
        r"`([^`]+)`",
        r'<code style="background-color:#f3f4f6;color:#111827;padding:2px 6px;border-radius:4px;font-family:Menlo,Consolas,monospace;font-size:13px;">\1</code>',
        escaped,
    )
    # bold
    escaped = re.sub(r"\*\*([^*]+)\*\*", r'<strong style="color:#111827;font-weight:700;">\1</strong>', escaped)
    # italic
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    # links -> 微信正文外链不可点击，保留锚文本与浅灰域名提示
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<span style="color:#1d4ed8;border-bottom:1px solid #bfdbfe;">\1</span>',
        escaped,
    )
    return escaped


def render_wechat_html(md: str, meta: dict[str, Any]) -> str:
    """
    将 Markdown 转为微信「现代极简风」合规 HTML：
    - 白底 #ffffff + 深炭灰 #2c2c2c + 舒适行距 1.85
    - 零 <ul>/<ol>/<li>（列表自动转为卡片式段落防微信拆乱）
    - 所有 <th> 内联浅灰底 #f3f4f6 + 深黑字 #111827
    - 代码块使用浅灰细边框 <table> 卡片
    """
    lines = md.splitlines()
    blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 跳过顶层 H1（微信后台独立填写标题，正文不重复）
        if stripped.startswith("# ") and not stripped.startswith("## "):
            i += 1
            continue

        # 围栏代码块 -> 浅灰细边框 <table> 卡片（用 <br/> 与 &nbsp; 防止微信剥离 white-space:pre-wrap 导致换行坍缩）
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            rendered_lines: list[str] = []
            for cl in code_lines:
                esc = html_lib.escape(cl)
                m_lead = re.match(r"^( +)", esc)
                if m_lead:
                    esc = "&nbsp;" * len(m_lead.group(1)) + esc[len(m_lead.group(1)) :]
                rendered_lines.append(esc)
            code_html = "<br/>".join(rendered_lines)
            is_prose_box = lang.lower() in ("text", "prompt", "txt") or bool(re.search(r"[\u4e00-\u9fff]", lang))
            body_font = (
                "-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif"
                if is_prose_box
                else "Menlo,Consolas,monospace"
            )
            header_html = (
                f'<tr><td style="background-color:#f3f4f6;color:#374151;font-size:12px;font-weight:700;padding:7px 12px;'
                f'border-bottom:1px solid #e5e7eb;font-family:{body_font};">{html_lib.escape(lang or "code")}</td></tr>'
            )
            blocks.append(
                f'<table style="width:100%;border-collapse:collapse;margin:14px 0;background-color:#f9fafb;'
                f'border:1px solid #e5e7eb;border-radius:6px;">{header_html}'
                f'<tr><td style="padding:12px 14px;font-family:{body_font};font-size:14px;'
                f'line-height:1.75;color:#1f2937;word-break:break-word;">{code_html}</td></tr></table>'
            )
            continue

        # 标题 H2 / H3
        if stripped.startswith("## "):
            h_text = _render_inline_md(stripped[3:].strip())
            blocks.append(
                f'<h2 style="font-size:19px;font-weight:700;color:#111827;margin:28px 0 14px;'
                f'padding-left:10px;border-left:3px solid #111827;line-height:1.4;">{h_text}</h2>'
            )
            i += 1
            continue
        if stripped.startswith("### "):
            h_text = _render_inline_md(stripped[4:].strip())
            blocks.append(
                f'<h3 style="font-size:16px;font-weight:700;color:#1f2937;margin:20px 0 10px;line-height:1.45;">{h_text}</h3>'
            )
            i += 1
            continue

        # 水平分隔线 -> 克制细线
        if re.fullmatch(r"[-*_]{3,}", stripped):
            blocks.append('<section style="border-top:1px solid #e5e7eb;margin:24px 0;"></section>')
            i += 1
            continue

        # 图片 ![alt](src)
        m_img = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
        if m_img:
            alt, src = m_img.group(1).strip(), m_img.group(2).strip()
            cap_html = (
                f'<p style="font-size:12px;color:#6b7280;text-align:center;margin:6px 0 0;">{html_lib.escape(alt)}</p>'
                if alt
                else ""
            )
            blocks.append(
                f'<section style="margin:18px 0;text-align:center;">'
                f'<img src="{html_lib.escape(src)}" alt="{html_lib.escape(alt)}" '
                f'style="max-width:100%;height:auto;border-radius:6px;display:block;margin:0 auto;" />'
                f"{cap_html}</section>"
            )
            i += 1
            continue

        # 引用块 >
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            q_html = "<br/>".join(_render_inline_md(x) for x in q_lines if x)
            blocks.append(
                f'<section style="margin:16px 0;padding:12px 14px;background-color:#f9fafb;'
                f'border-left:3px solid #9ca3af;color:#4b5563;font-size:14px;line-height:1.75;">{q_html}</section>'
            )
            continue

        # Markdown 表格
        if "|" in stripped and i + 1 < n and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            body_rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip():
                body_rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            ths = "".join(
                f'<th style="background-color:#f3f4f6;color:#111827;font-weight:700;text-align:left;'
                f'padding:8px 10px;border:1px solid #e5e7eb;font-size:13px;">{_render_inline_md(c)}</th>'
                for c in header_cells
            )
            trs = []
            for r_idx, row in enumerate(body_rows):
                bg = "#ffffff" if r_idx % 2 == 0 else "#f9fafb"
                tds = "".join(
                    f'<td style="background-color:{bg};color:#2c2c2c;padding:8px 10px;'
                    f'border:1px solid #e5e7eb;font-size:13px;line-height:1.6;">{_render_inline_md(c)}</td>'
                    for c in row
                )
                trs.append(f"<tr>{tds}</tr>")
            blocks.append(
                f'<table style="width:100%;border-collapse:collapse;margin:18px 0;">'
                f"<thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"
            )
            continue

        # 列表项（严禁输出 ul/li，统一转为卡片式段落）
        m_ul = re.match(r"^[-*+]\s+(.+)$", stripped)
        m_ol = re.match(r"^(\d+)[.、]\s+(.+)$", stripped)
        if m_ul or m_ol:
            item_htmls: list[str] = []
            while i < n:
                s = lines[i].strip()
                mu = re.match(r"^[-*+]\s+(.+)$", s)
                mo = re.match(r"^(\d+)[.、]\s+(.+)$", s)
                if mu:
                    item_htmls.append(
                        f'<p style="margin:6px 0;padding-left:2px;font-size:15px;line-height:1.8;color:#2c2c2c;">'
                        f'<span style="color:#111827;font-weight:700;margin-right:6px;">▪</span>{_render_inline_md(mu.group(1))}</p>'
                    )
                    i += 1
                elif mo:
                    item_htmls.append(
                        f'<p style="margin:6px 0;padding-left:2px;font-size:15px;line-height:1.8;color:#2c2c2c;">'
                        f'<span style="color:#111827;font-weight:700;margin-right:6px;">{mo.group(1)}.</span>{_render_inline_md(mo.group(2))}</p>'
                    )
                    i += 1
                else:
                    break
            blocks.append(
                f'<section style="margin:14px 0;padding:10px 14px;background-color:#fafafa;'
                f'border:1px solid #f0f0f0;border-radius:6px;">{"".join(item_htmls)}</section>'
            )
            continue

        # 普通段落
        para_lines = [stripped]
        i += 1
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith(("#", ">", "```", "![", "- ", "* ", "+ "))
            and not re.match(r"^\d+[.、]\s+", lines[i].strip())
            and not ("|" in lines[i] and i + 1 < n and "---" in lines[i + 1])
        ):
            para_lines.append(lines[i].strip())
            i += 1
        p_html = "<br/>".join(_render_inline_md(x) for x in para_lines)
        blocks.append(
            f'<p style="font-size:15px;line-height:1.85;color:#2c2c2c;margin:0 0 16px;letter-spacing:0.3px;">{p_html}</p>'
        )

    wrapper = (
        '<section style="background-color:#ffffff;color:#2c2c2c;padding:12px 6px;'
        'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Helvetica Neue\',sans-serif;">'
        f'{"".join(blocks)}'
        "</section>"
    )
    return wrapper


def build_article(slug: str, also_cover: bool = False) -> Path:
    art_dir, meta, md = load_article_bundle(slug)
    out_dir = OUT_ARTICLES_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    # 先确保已配置的 Wikimedia 照片落盘
    photos = meta.get("photos") or []
    if isinstance(photos, list) and photos:
        download_wiki_photos(art_dir, photos)

    html_content = render_wechat_html(md, meta)
    out_html = out_dir / "formatted.html"
    out_html.write_text(html_content, encoding="utf-8")
    print(f"✅ 已构建现代极简风微信 HTML: {out_html}", flush=True)

    if also_cover or not (out_dir / "cover_235x1.png").is_file():
        try:
            generate_cover(slug)
        except Exception as exc:
            print(f"⚠️ 封面合成跳过: {exc}", flush=True)

    # 可选：单向同步干净 Markdown 到 Obsidian 归档目录
    env, _ = resolve_mp_env()
    mirror_dir = env.get("OBSIDIAN_MIRROR_DIR")
    if mirror_dir:
        mdir = Path(mirror_dir)
        mdir.mkdir(parents=True, exist_ok=True)
        safe_title = re.sub(r'[\\/:*?"<>|]', "_", str(meta.get("title") or slug))[:48]
        mirror_file = mdir / f"{slug}-{safe_title}.md"
        mirror_file.write_text(md, encoding="utf-8")
        print(f"🪞 已单向同步 Obsidian 镜像: {mirror_file}", flush=True)

    return out_html

