#!/opt/homebrew/bin/python3.13
"""
Task 3: Batch Cover Audit & Rework (2026-12-12)
Audits all unpublished video covers under out/ on 4 criteria:
  1) 200px可读 (200px thumbnail legibility & contrast)
  2) 0.3秒懂 (0.3s instant comprehension, no deprecated stars clutter)
  3) 安全区 (3:4 1080x1440 or 6:7 1080x1260 with 1:1 center safe zone)
  4) 真实截图 (real video/app screenshot, no pure-box hook/result/placeholder)

Any cover failing >=1 criterion is reworked via scripts/cover/cover_gen.py to:
  out/<slug>/cover-rework-20261212.png (never overwriting original cover).
Generates before/after comparison collages and docs/cover-audit-20261212.md.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path("/Users/USER/project/kepu-video")
OUT_ROOT = ROOT / "out"
DOCS_DIR = ROOT / "docs"
COVER_GEN = ROOT / "scripts" / "cover" / "cover_gen.py"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
FONT_BODY = str(ROOT / "scripts" / "cover" / "fonts" / "AlibabaPuHuiTi-Heavy.ttf")

EXCLUDE_DIRS = {"已发布", "归档", "_references", "analytics", "articles", "_samples-20261211", "zz-bench"}

# Curated fallback headlines (<=7 chars main, <=12 chars sub, track) for non-tool science/psych slugs
SLUG_COPY_MAP: Dict[str, Tuple[str, str, str]] = {
    "bayesian-mindset-update": ("channels_psych", "高手怎么改判断", "贝叶斯思维让你少走十年弯路"),
    "blue-firework-just-right": ("channels_science", "蓝色烟花最难造", "多一度就烧毁的化学极限"),
    "bridge-expansion-joint": ("channels_science", "大桥为何留大缝", "没有它整座桥夏天会直接拱断"),
    "calendar-365-as-1-day": ("channels_psych", "一年压缩成一天", "看清你每天到底把时间花哪了"),
    "dodder-keep-your-roots": ("channels_psych", "别活成菟丝子", "扎根自己才是最稳的底气"),
    "dopamine-baseline-trap": ("channels_psych", "越刷越空虚真相", "多巴胺基线正在被你透支"),
    "earth-magnetic-shield": ("channels_science", "地球隐形护盾", "没有磁场太阳风会吹光大气层"),
    "finger-trap-white-bear": ("channels_psych", "越用力越挣不开", "白熊效应与指套的心理学真相"),
    "flower-clock-your-hour": ("channels_psych", "每个人花期不同", "林奈花钟藏着反焦虑的答案"),
    "fountain-pen-ink-bleed": ("channels_science", "钢笔为何不漏墨", "笔尖藏着精妙毛细力学设计"),
    "go-board-hindsight-fog": ("channels_psych", "人生不是复盘局", "围棋迷雾里的决策心理学"),
    "jupiter-silent-shield": ("channels_science", "木星替地球挡灾", "45亿年默默拦下无数致命彗星"),
    "kite-and-string-physics": ("channels_science", "断线风筝飞不远", "约束反而决定你能飞多高"),
    "life-4000-weeks": ("channels_psych", "人生只有4000周", "30岁已翻篇1560格别再走神"),
    "pale-blue-dot-012px": ("channels_science", "地球仅0.12像素", "64亿公里外回望人类的震撼瞬间"),
    "paper-fold-42-moon": ("channels_science", "纸折42次到月球", "指数爆炸颠覆你的大脑直觉"),
    "poteto-lauren-prompts": ("channels_science", "提示词别乱写", "1套结构化模板让AI效率翻倍"),
    "saturn-v-first-stage": ("channels_science", "土星五号有多猛", "2分半烧光2000吨燃料冲出大气"),
    "screenpipe-pc-memory": ("channels_science", "电脑拥有记忆", "本地开源工具随时回溯一切操作"),
    "sleep-synaptic-pruning": ("channels_science", "熬夜大脑会自噬", "睡眠才是清理神经垃圾的开关"),
    "starlight-400-years": ("channels_science", "你看见的是过去", "夜空星光其实走了几百年"),
    "stratosphere-10000m": ("channels_science", "万米高空为何稳", "民航客机专飞平流层的真相"),
    "tea-seven-infusions": ("channels_psych", "好茶七泡才见底", "别在第一口就急着下结论"),
    "tesla-spacex-merger-collapse": ("channels_science", "马斯克商业暗线", "特斯拉与SpaceX背后的硬核逻辑"),
    "ups-three-right-turns": ("channels_science", "绝不左转省亿刀", "UPS三次右转背后的运筹神算法"),
    "v2-sample-5-oss-alts": ("channels_science", "5款免费平替神器", "告别天价订阅直接本地免费用"),
    "water-drop-hot-oil": ("channels_science", "油锅滴水为何炸", "0.1秒体积暴涨1700倍的物理真相"),
    "whale-fall-100-years": ("channels_science", "一鲸落万物生", "深海百年生态奇迹有多震撼"),
    "wood-wide-web-fungi": ("channels_science", "森林地下互联网", "大树靠真菌悄悄传信互相救命"),
}


def F(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BODY, size)


def find_video(d: Path) -> Optional[Path]:
    finals = sorted(d.glob("*_final.mp4"))
    if finals:
        return finals[0]
    mp4s = sorted(d.glob("*.mp4"))
    return mp4s[0] if mp4s else None


def find_existing_cover(d: Path) -> Optional[Path]:
    for cand in ["cover.png", "cover_3x4.png", "cover.jpg", "cover_shipinhao_6x7.png"]:
        p = d / cand
        if p.exists():
            return p
    return None


def probe_duration(mp4: Path) -> float:
    try:
        out = subprocess.check_output([
            FFPROBE, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=duration", "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp4),
        ]).decode().strip()
        return max(1.0, float(out))
    except Exception:
        return 10.0


def extract_frame(mp4: Path, out_png: Path) -> bool:
    dur = probe_duration(mp4)
    sec = min(max(2.0, dur * 0.28), max(1.0, dur - 1.0))
    try:
        subprocess.run(
            [FFMPEG, "-y", "-ss", f"{sec:.2f}", "-i", str(mp4), "-frames:v", "1", "-q:v", "2", str(out_png)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return out_png.exists() and out_png.stat().st_size > 1000
    except Exception:
        return False


def check_200px_legibility(im: Image.Image) -> Tuple[bool, str]:
    """Checks contrast and high-frequency edge presence at 200px thumbnail width."""
    w = 200
    h = max(1, int(im.height * w / im.width))
    small = im.convert("L").resize((w, h), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.float32)
    std = float(arr.std())
    p95 = float(np.percentile(arr, 95))
    p5 = float(np.percentile(arr, 5))
    dyn = p95 - p5
    # Gradient strength for text/subject crispness
    gx = np.abs(np.diff(arr, axis=1)).mean()
    gy = np.abs(np.diff(arr, axis=0)).mean()
    edge = float(gx + gy)
    ok = (std >= 32.0 and dyn >= 120.0 and edge >= 8.0)
    return ok, f"std={std:.0f},dyn={dyn:.0f},edge={edge:.1f}"


def audit_cover(d: Path) -> Dict:
    slug = d.name
    cov = find_existing_cover(d)
    cfg_path = d / "cover.json"
    cfg = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    tmpl = str(cfg.get("template", "")).strip()

    if cov is None:
        return {
            "slug": slug, "cov": None, "size": None, "tmpl": tmpl,
            "c1_200px": False, "c2_03s": False, "c3_safe": False, "c4_shot": False,
            "reasons": ["缺少封面文件"],
        }

    im = Image.open(cov).convert("RGB")
    w, h = im.size
    reasons = []

    # C1: 200px readability
    c1_ok, c1_meta = check_200px_legibility(im)
    if not c1_ok:
        reasons.append(f"200px对比度/清晰度偏低({c1_meta})")

    # C2: 0.3s comprehension
    c2_ok = True
    if tmpl == "stars":
        c2_ok = False
        reasons.append("旧stars模板(星数占主视觉违反新规)")
    elif w > h:
        # 16:9 covers rarely have mobile-scale 0.3s headline
        c2_ok = False
        reasons.append("横屏16:9小图标题偏小难0.3秒懂")

    # C3: Safe zone (must be 3:4 1080x1440 or 6:7 1080x1260)
    ratio = w / float(h)
    c3_ok = (0.72 <= ratio <= 0.88) and (w >= 900)
    if not c3_ok:
        reasons.append(f"比例{w}×{h}不符3:4或6:7安全区")

    # C4: Real screenshot
    c4_ok = True
    if tmpl in ("hook", "result"):
        c4_ok = False
        reasons.append(f"旧{tmpl}纯色块模板无真实截图")
    elif tmpl == "stars":
        shot_p = cfg.get("screenshot", "")
        if not shot_p or not Path(shot_p).exists():
            c4_ok = False
            reasons.append("stars模板缺真实截图(占位框)")
    elif tmpl in ("channels_science", "channels_psych", "channels_news"):
        shot_p = cfg.get("screenshot", "")
        if shot_p and not Path(shot_p).exists():
            c4_ok = False
            reasons.append("screenshot路径失效")

    return {
        "slug": slug, "cov": cov, "size": (w, h), "tmpl": tmpl,
        "c1_200px": c1_ok, "c2_03s": c2_ok, "c3_safe": c3_ok, "c4_shot": c4_ok,
        "reasons": reasons,
    }


def resolve_rework_config(d: Path, shot_path: Path) -> Dict:
    slug = d.name
    # Priority 1: Task 2 hook-ab/cover_a.json (already curated v2 channels_science/psych!)
    hab_a = d / "hook-ab" / "cover_a.json"
    if hab_a.exists():
        try:
            cfg = json.loads(hab_a.read_text(encoding="utf-8"))
            cfg["screenshot"] = str(shot_path)
            return cfg
        except Exception:
            pass

    # Priority 2: Batch 1 rework-20261212/cover.json (curated viewer-facing tool copy!)
    rw_cfg = d / "rework-20261212" / "cover.json"
    if rw_cfg.exists():
        try:
            old = json.loads(rw_cfg.read_text(encoding="utf-8"))
            main = str(old.get("main") or "").replace("\n", "")[:7].strip()
            sub = str(old.get("sub") or "").strip()[:14]
            if not main:
                main = slug[:7]
            return {
                "template": "channels_science",
                "badge": "AI效率工具",
                "main": main,
                "sub": sub or "免费开源 · 实测上手",
                "main_color": "yellow",
                "screenshot": str(shot_path),
            }
        except Exception:
            pass

    # Priority 3: Curated SLUG_COPY_MAP
    if slug in SLUG_COPY_MAP:
        tmpl, main, sub = SLUG_COPY_MAP[slug]
        cfg = {
            "template": tmpl,
            "badge": "人性心理" if tmpl == "channels_psych" else "好奇科普",
            "main": main,
            "sub": sub,
            "screenshot": str(shot_path),
        }
        if tmpl == "channels_psych":
            cfg["sub_color"] = "crimson"
        else:
            cfg["main_color"] = "yellow"
        return cfg

    # Priority 4: Extract from existing cover.json or input_props.json
    main, sub = "", ""
    cjson = d / "cover.json"
    if cjson.exists():
        try:
            old = json.loads(cjson.read_text(encoding="utf-8"))
            main = str(old.get("main") or "").replace("\n", "").strip()
            sub = str(old.get("sub") or "").strip()
        except Exception:
            pass
    if not main:
        main = slug.replace("-", " ")[:7]
    return {
        "template": "channels_science",
        "badge": "好奇科普",
        "main": main[:7],
        "sub": (sub or "硬核拆解 · 一看就懂")[:14],
        "main_color": "yellow",
        "screenshot": str(shot_path),
    }


def fit_tile(im: Image.Image, tw: int, th: int) -> Image.Image:
    sc = min(tw / im.width, th / im.height)
    nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    bg = Image.new("RGB", (tw, th), (22, 24, 32))
    bg.paste(r, ((tw - nw) // 2, (th - nh) // 2))
    return bg


def make_before_after_collages(pairs: List[Tuple[str, Optional[Path], Path, str]]) -> List[Path]:
    """Creates paginated 2-column x 6-row before/after collages (12 items per sheet)."""
    per_page = 12
    saved = []
    for page_idx in range(0, len(pairs), per_page):
        chunk = pairs[page_idx:page_idx + per_page]
        page_num = page_idx // per_page + 1
        cols = 2
        rows = math.ceil(len(chunk) / cols)
        cell_w, cell_h = 840, 420
        cw = 40 + cols * cell_w + (cols - 1) * 30 + 40
        ch = 110 + rows * cell_h + (rows - 1) * 24 + 40
        sheet = Image.new("RGB", (cw, ch), (12, 14, 20))
        d = ImageDraw.Draw(sheet)
        d.text((40, 26), f"封面批量评分与重做：前后对比拼图（第 {page_num} 页，本页 {len(chunk)} 条）", font=F(30), fill=(255, 255, 255))
        d.text((40, 68), "左侧：原封面（低分项）   →   右侧：重做新封面 cover-rework-20261212.png（1080×1440）", font=F(19), fill=(255, 212, 0))

        for i, (slug, old_p, new_p, reason) in enumerate(chunk):
            r_i = i // cols
            c_i = i % cols
            x0 = 40 + c_i * (cell_w + 30)
            y0 = 110 + r_i * (cell_h + 24)
            d.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=12, fill=(20, 24, 34), outline=(65, 76, 98), width=2)
            d.text((x0 + 18, y0 + 12), f"{slug}", font=F(20), fill=(0, 229, 212))
            d.text((x0 + 18, y0 + 40), f"扣分：{reason[:42]}", font=F(15), fill=(255, 130, 120))

            tw, th = 250, 320
            # Before
            bx, by = x0 + 24, y0 + 76
            if old_p and old_p.exists():
                sheet.paste(fit_tile(Image.open(old_p).convert("RGB"), tw, th), (bx, by))
            else:
                d.rectangle([bx, by, bx + tw, by + th], fill=(35, 35, 42))
                d.text((bx + 65, by + 145), "无原封面", font=F(24), fill=(200, 100, 100))
            d.rectangle([bx, by, bx + tw, by + th], outline=(110, 80, 80), width=2)

            # Arrow
            d.text((x0 + 305, y0 + 215), "→", font=F(44), fill=(255, 212, 0))

            # After
            ax = x0 + 375
            sheet.paste(fit_tile(Image.open(new_p).convert("RGB"), tw, th), (ax, by))
            d.rectangle([ax, by, ax + tw, by + th], outline=(0, 229, 212), width=2)

            # 200px mini check preview on right
            mx, my = x0 + 655, y0 + 120
            mini = Image.open(new_p).convert("RGB").resize((150, 200), Image.Resampling.LANCZOS)
            sheet.paste(mini, (mx, my))
            d.text((mx + 22, my + 208), "小图可读检", font=F(15), fill=(180, 200, 220))

        out_p = DOCS_DIR / f"cover-audit-20261212-collage-{page_num}.png"
        sheet.save(out_p, format="PNG", optimize=True)
        saved.append(out_p)
    return saved


def main() -> None:
    t0 = time.time()
    dirs = []
    for d in sorted(OUT_ROOT.iterdir()):
        if not d.is_dir() or d.name in EXCLUDE_DIRS or d.name.startswith("."):
            continue
        if find_video(d) is not None:
            dirs.append(d)

    results = []
    rework_pairs = []
    reworked_count = 0
    passed_count = 0
    failed_items = []

    for idx, d in enumerate(dirs, 1):
        res = audit_cover(d)
        score = sum([res["c1_200px"], res["c2_03s"], res["c3_safe"], res["c4_shot"]])
        res["score"] = score

        if score == 4:
            res["action"] = "通过（无需重做）"
            res["new_cov"] = "-"
            passed_count += 1
        else:
            # Rework cover -> out/<slug>/cover-rework-20261212.png
            mp4 = find_video(d)
            tmp_shot = d / "_tmp_audit_frame.png"
            # Prefer existing cover_src.png if good, else extract fresh frame from video
            src_cand = d / "cover_src.png"
            if src_cand.exists() and src_cand.stat().st_size > 15000:
                shot_path = src_cand
            elif mp4 and extract_frame(mp4, tmp_shot):
                shot_path = tmp_shot
            else:
                failed_items.append((d.name, "无法提取真实视频截图"))
                res["action"] = "跳过（截帧失败）"
                res["new_cov"] = "-"
                results.append(res)
                continue

            cfg = resolve_rework_config(d, shot_path)
            cfg_out = d / "_tmp_rework_20261212.json"
            new_cov = d / "cover-rework-20261212.png"
            cfg_out.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                subprocess.run(
                    [sys.executable, str(COVER_GEN), "--config", str(cfg_out), "--out", str(new_cov)],
                    check=True, stdout=subprocess.DEVNULL,
                )
                reworked_count += 1
                res["action"] = f"已重做（{cfg['template']}）"
                res["new_cov"] = f"`out/{d.name}/cover-rework-20261212.png`"
                rework_pairs.append((d.name, res["cov"], new_cov, "；".join(res["reasons"])))
            except Exception as exc:
                failed_items.append((d.name, f"封面脚本失败: {exc}"))
                res["action"] = "重做失败"
                res["new_cov"] = "-"
            finally:
                cfg_out.unlink(missing_ok=True)
                tmp_shot.unlink(missing_ok=True)

        results.append(res)
        if idx % 15 == 0 or idx == len(dirs):
            print(f"[audit] {idx}/{len(dirs)} (pass={passed_count}, rework={reworked_count})", flush=True)

    collages = make_before_after_collages(rework_pairs)

    # Stats by criterion
    c1_pass = sum(1 for r in results if r["c1_200px"])
    c2_pass = sum(1 for r in results if r["c2_03s"])
    c3_pass = sum(1 for r in results if r["c3_safe"])
    c4_pass = sum(1 for r in results if r["c4_shot"])

    lines = [
        "# 未发布视频封面批量评分与重做汇总（2026-12-12）",
        "",
        f"- **扫描范围**：`out/` 下全部未发布视频目录（排除 `已发布/`、`归档/`、`_references/`、`analytics/`、`articles/`、`_samples-20261211/`、`zz-bench/`），共 **{len(results)}** 条",
        f"- **四项全过（4/4）**：**{passed_count}** 条",
        f"- **低分重做（任一项不过）**：**{reworked_count}** 条（全部写入 `out/<slug>/cover-rework-20261212.png`，原封面零覆盖）",
        f"- **失败/跳过**：**{len(failed_items)}** 条",
        f"- **分项通过率**：200px可读 `{c1_pass}/{len(results)}` · 0.3秒懂 `{c2_pass}/{len(results)}` · 安全区 `{c3_pass}/{len(results)}` · 真实截图 `{c4_pass}/{len(results)}`",
        "",
        "## 前后对比拼图",
        "",
    ]
    for cp in collages:
        lines.append(f"- `docs/{cp.name}`")

    lines += [
        "",
        "## 全量 68 条逐条评分与重做清单",
        "",
        "| # | Slug | 原封面规格 | 200px可读 | 0.3秒懂 | 安全区 | 真实截图 | 总分 | 扣分原因 | 处理结果 | 新封面 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        sz_str = f"{r['size'][0]}×{r['size'][1]}" if r["size"] else "无"
        yn = lambda b: "✅" if b else "❌"
        reason_str = "；".join(r["reasons"]) if r["reasons"] else "-"
        lines.append(
            f"| {i} | `{r['slug']}` | {sz_str} | {yn(r['c1_200px'])} | {yn(r['c2_03s'])} | {yn(r['c3_safe'])} | {yn(r['c4_shot'])} | {r['score']}/4 | {reason_str} | {r['action']} | {r['new_cov']} |"
        )

    if failed_items:
        lines += ["", "## 失败 / 跳过项"]
        for s, msg in failed_items:
            lines.append(f"- `{s}`：{msg}")

    report_path = DOCS_DIR / "cover-audit-20261212.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] audited={len(results)}, passed={passed_count}, reworked={reworked_count}, collages={len(collages)} in {time.time() - t0:.1f}s -> {report_path}", flush=True)


if __name__ == "__main__":
    main()
