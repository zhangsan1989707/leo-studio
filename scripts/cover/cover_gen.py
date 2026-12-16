#!/usr/bin/env python3
"""leo-studio 封面生成器（含抖音 3:4、视频号科普线 3:4 与视频号突发新闻 6:7 模板）
用法: python3 cover_gen.py --config cover.json --out cover.png
cover.json 字段:
  template: stars | vs | hook | result | channels_science | channels_psych | channels_news
  main: 主标题(<=7字, 优设标题黑)  sub: 副标题(<=9字, 普惠体Heavy)
  star: 如 "12.3万星" (stars/result 用)
  left_label/right_label/left_tag/right_tag: (vs/hook 用)
  badge: 栏目角标 (channels_science 默认 "好奇科普", channels_psych 默认 "人性心理")
  main_color: "yellow" | "white" (channels_science 可选)
  sub_color: "crimson" | "muted" (channels_psych 可选)
  top_bar / highlight / summary / focus_x / focus_y: (channels_news 6:7 突发快讯红黑警报风用)
  screenshot: 可选, 真实截图/主体人物新闻图路径
"""
import json, argparse, os
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont
BASE=os.path.dirname(os.path.abspath(__file__))
HEAD=os.path.join(BASE,"fonts","YouSheBiaoTiHei.ttf")
BODY=os.path.join(BASE,"fonts","AlibabaPuHuiTi-Heavy.ttf")
W,H=1080,1440
BLACK=(10,10,15); YELLOW=(255,212,0); CYAN=(0,229,212); RED=(255,59,48); WHITE=(255,255,255); ORANGE=(255,122,0)
def F(s,head=True): return ImageFont.truetype(HEAD if head else BODY, s)
def tc(d,cx,y,txt,f,fill,stroke=0):
    d.text((cx,y),txt,font=f,fill=fill,anchor="ma",stroke_width=stroke,stroke_fill=(0,0,0))
def rr(d,box,r,**kw): d.rounded_rectangle(box,radius=r,**kw)
def shot(d,cfg,box,key="screenshot"):
    p=cfg.get(key) or cfg.get("screenshot")
    if p and os.path.exists(p):
        im=Image.open(p).convert("RGB"); tw,th=box[2]-box[0],box[3]-box[1]
        sc=max(tw/im.width, th/im.height); im=im.resize((int(im.width*sc),int(im.height*sc)))
        x=(im.width-tw)//2; y=(im.height-th)//2; im=im.crop((x,y,x+tw,y+th))
        d._image.paste(im,(box[0],box[1]))
    else:
        rr(d,box,20,fill=(30,34,48))
        cx,cy=(box[0]+box[2])//2,(box[1]+box[3])//2; r=56
        d.ellipse([cx-r,cy-r,cx+r,cy+r],fill=CYAN)
        d.polygon([(cx-18,cy-28),(cx-18,cy+28),(cx+32,cy)],fill=BLACK)

def stars(cfg):
    img=Image.new("RGB",(W,H),BLACK); d=ImageDraw.Draw(img); d._image=img
    tc(d,540,55,cfg.get("star",""),F(188),YELLOW,6)
    tc(d,540,265,cfg.get("badge","神 器"),F(88,False),WHITE)
    d.rectangle([140,385,940,401],fill=CYAN)
    rr(d,[70,450,1010,1020],30,fill=(245,247,250))
    shot(d,cfg,[90,470,990,1000])
    d.rectangle([0,1080,W,1440],fill=CYAN)
    tc(d,540,1115,cfg.get("main",""),F(108),BLACK)
    tc(d,540,1255,cfg.get("sub",""),F(96),BLACK)
    return img

def vs(cfg):
    img=Image.new("RGB",(W,H),BLACK); d=ImageDraw.Draw(img); d._image=img
    d.rectangle([0,0,540,880],fill=(8,60,56)); d.rectangle([540,0,1080,880],fill=(74,28,8))
    tc(d,270,70,cfg.get("left_label","免费的"),F(118),YELLOW,6)
    tc(d,810,70,cfg.get("right_label","收费的"),F(118),WHITE,6)
    tc(d,270,205,cfg.get("left_name",""),F(52,False),CYAN)
    tc(d,810,205,cfg.get("right_name",""),F(52,False),ORANGE)
    shot(d,cfg,[50,300,490,700],key="left_screenshot"); shot(d,cfg,[590,300,1030,700],key="right_screenshot")
    d.ellipse([440,360,640,560],fill=RED,outline=WHITE,width=10); tc(d,540,395,"VS",F(110),WHITE)
    rr(d,[130,740,410,830],20,fill=YELLOW); tc(d,270,758,cfg.get("left_tag","0 元"),F(58,False),BLACK)
    rr(d,[670,740,950,830],20,fill=RED); tc(d,810,758,cfg.get("right_tag","要花钱"),F(58,False),WHITE)
    tc(d,540,920,cfg.get("main",""),F(128),YELLOW,5)
    tc(d,540,1080,cfg.get("sub",""),F(104),WHITE,5)
    rr(d,[240,1230,840,1330],24,outline=CYAN,width=5); tc(d,540,1252,cfg.get("badge","实 测 对 比"),F(56,False),CYAN)
    return img

def hook(cfg):
    img=Image.new("RGB",(W,H),BLACK); d=ImageDraw.Draw(img); d._image=img
    d.rectangle([0,0,W,150],fill=YELLOW); tc(d,540,28,cfg.get("badge","实 测 对 比"),F(82,False),BLACK)
    tc(d,540,200,cfg.get("main",""),F(200),YELLOW,6)
    tc(d,540,440,cfg.get("sub",""),F(130),WHITE,6)
    d.rectangle([90,610,990,626],fill=RED)
    rr(d,[70,690,520,980],28,fill=(8,60,56),outline=CYAN,width=5)
    tc(d,295,720,cfg.get("left_name",""),F(56,False),CYAN); tc(d,295,800,cfg.get("left_tag","0元"),F(110),WHITE)
    rr(d,[560,690,1010,980],28,fill=(74,28,8),outline=ORANGE,width=5)
    tc(d,785,720,cfg.get("right_name",""),F(56,False),ORANGE); tc(d,785,800,cfg.get("right_tag","收费"),F(110),WHITE)
    tc(d,540,1040,cfg.get("note","同题实测 · 谁更强"),F(62,False),(180,190,205))
    rr(d,[170,1160,910,1310],28,fill=RED); tc(d,540,1195,cfg.get("cta","结果没想到"),F(84),WHITE)
    return img

def result(cfg):
    img=Image.new("RGB",(W,H),BLACK); d=ImageDraw.Draw(img); d._image=img
    lines=cfg.get("main","").split("\n") if "\n" in cfg.get("main","") else [cfg.get("main","")]
    tc(d,540,60,lines[0],F(170),WHITE,6)
    if len(lines)>1: tc(d,540,250,lines[1],F(170),CYAN,6)
    rr(d,[90,480,990,1080],30,fill=(22,24,34),outline=CYAN,width=5)
    for i,t in enumerate(cfg.get("checklist",[])):
        y=540+i*165
        d.ellipse([140,y,240,y+100],fill=CYAN)
        d.line([165,y+52,185,y+72],fill=BLACK,width=12); d.line([185,y+72,220,y+28],fill=BLACK,width=12)
        d.text((275,y+12),t,font=F(76,False),fill=WHITE)
    d.rectangle([0,1150,W,1440],fill=YELLOW)
    tc(d,540,1185,cfg.get("star",""),F(110),BLACK)
    tc(d,540,1315,cfg.get("sub",""),F(72,False),BLACK)
    return img

def _cover_crop(path, tw, th):
    im=Image.open(path).convert("RGB")
    sc=max(tw/im.width, th/im.height)
    im=im.resize((max(1,int(im.width*sc)), max(1,int(im.height*sc))), Image.Resampling.LANCZOS)
    x=(im.width-tw)//2; y=(im.height-th)//2
    return im.crop((x,y,x+tw,y+th))

def _fit_font(draw, text, initial_size, head=True, max_width=952, min_size=116, stroke_width=0):
    size=initial_size
    while size>min_size:
        f=F(size,head=head)
        bb=draw.textbbox((0,0),text,font=f,stroke_width=stroke_width)
        if bb[2]-bb[0]<=max_width:
            return f
        size-=4
    return F(min_size,head=head)

def _draw_shadowed_center(img, cx, y, text, font, fill, stroke_width=10, shadow_offset=(0,8), shadow_blur=14, shadow_alpha=185):
    if not text:
        return
    sh=Image.new("RGBA",img.size,(0,0,0,0))
    sd=ImageDraw.Draw(sh)
    sd.text((cx+shadow_offset[0],y+shadow_offset[1]),text,font=font,fill=(0,0,0,shadow_alpha),anchor="ma",stroke_width=stroke_width,stroke_fill=(0,0,0,shadow_alpha))
    sh=sh.filter(ImageFilter.GaussianBlur(shadow_blur))
    img.alpha_composite(sh)
    d=ImageDraw.Draw(img)
    d.text((cx,y),text,font=font,fill=fill,anchor="ma",stroke_width=stroke_width,stroke_fill=(0,0,0,255))

def _draw_capsule_badge(img, x, y, text, font, bg_rgba, border_rgba, text_fill, border_width=2, pad_x=28, pad_y=14):
    if not text:
        return
    ov=Image.new("RGBA",img.size,(0,0,0,0))
    od=ImageDraw.Draw(ov)
    bb=od.textbbox((0,0),text,font=font)
    tw,th=bb[2]-bb[0], bb[3]-bb[1]
    bw=tw+pad_x*2
    bh=th+pad_y*2
    od.rounded_rectangle([x,y,x+bw,y+bh],radius=bh//2,fill=bg_rgba,outline=border_rgba,width=border_width)
    tx=x+pad_x-bb[0]
    ty=y+pad_y-bb[1]
    od.text((tx,ty),text,font=font,fill=text_fill)
    img.alpha_composite(ov)

def _vertical_band_gradient(size, y0, y1, top_alpha, bottom_alpha):
    w,h=size
    strip=Image.new("L",(1,h),0)
    px=strip.load()
    span=max(1,y1-y0)
    for py in range(h):
        if py<=y0:
            a=top_alpha
        elif py>=y1:
            a=bottom_alpha
        else:
            t=(py-y0)/span
            a=int(top_alpha+(bottom_alpha-top_alpha)*t)
        px[0,py]=max(0,min(255,a))
    mask=strip.resize((w,h),Image.Resampling.BILINEAR)
    ov=Image.new("RGBA",(w,h),(5,6,10,0))
    ov.putalpha(mask)
    return ov

def _radial_glow_layer(size, center, radius, rgb, peak_alpha):
    w,h=size
    grad=ImageChops.invert(Image.radial_gradient("L"))
    grad=grad.point(lambda v: int((v/255.0)**1.8*peak_alpha))
    diam=radius*2
    glow_patch=Image.new("RGBA",(diam,diam),(*rgb,255))
    glow_patch.putalpha(grad.resize((diam,diam),Image.Resampling.BILINEAR))
    layer=Image.new("RGBA",(w,h),(0,0,0,0))
    layer.paste(glow_patch,(center[0]-radius,center[1]-radius))
    return layer

def _blend_soft_subject(base_rgba, path, box):
    x0,y0,x1,y1=box
    bw,bh=x1-x0, y1-y0
    subj=_cover_crop(path,bw,bh).convert("RGBA")
    mask=ImageChops.invert(Image.radial_gradient("L"))
    mask=mask.point(lambda v: int((v/255.0)**1.65*255))
    mask=mask.resize((bw,bh),Image.Resampling.BILINEAR)
    # Smooth top and bottom fade into #050507 so zero rectangular edge ever shows
    fade=Image.new("L",(1,bh),255)
    fpx=fade.load()
    top_end=int(bh*0.24)
    bot_start=int(bh*0.60)
    for py in range(top_end):
        t=py/max(1,top_end)
        fpx[0,py]=int(255*(t**1.4))
    for py in range(bot_start,bh):
        t=(py-bot_start)/max(1,bh-bot_start)
        fpx[0,py]=int(255*(1.0-t**1.4))
    mask=ImageChops.multiply(mask,fade.resize((bw,bh),Image.Resampling.BILINEAR))
    mask=mask.filter(ImageFilter.GaussianBlur(24))
    subj.putalpha(mask)
    layer=Image.new("RGBA",base_rgba.size,(0,0,0,0))
    layer.paste(subj,(x0,y0))
    base_rgba.alpha_composite(layer)

def channels_science(cfg):
    p=cfg.get("screenshot")
    if p and os.path.exists(p):
        base=_cover_crop(p,W,H).convert("RGBA")
    else:
        base=Image.new("RGBA",(W,H),(14,18,28,255))
        base.alpha_composite(_radial_glow_layer((W,H),(540,540),460,(0,168,232),75))
    # Subtle top & bottom dark gradient vignettes; keep 1:1 center vivid
    base.alpha_composite(_vertical_band_gradient((W,H),0,460,175,0))
    base.alpha_composite(_vertical_band_gradient((W,H),680,1260,0,225))
    # Top-left fixed category capsule inside 1:1 safe area (y=180..1260)
    badge=str(cfg.get("badge") or "好奇科普").strip()
    _draw_capsule_badge(
        base, 64, 200, badge, F(44,False),
        bg_rgba=(14,16,24,205), border_rgba=(255,212,0,215), text_fill=(255,212,0,255), border_width=3
    )
    d=ImageDraw.Draw(base)
    main_txt=str(cfg.get("main") or "").strip()
    if main_txt:
        init_sz=192 if len(main_txt)<=5 else 180
        head_font=_fit_font(d,main_txt,init_sz,head=True,max_width=952,min_size=128,stroke_width=10)
        mc=str(cfg.get("main_color") or "yellow").strip().lower()
        fill_rgb=(255,255,255,255) if mc=="white" else (255,212,0,255)
        _draw_shadowed_center(base,540,880,main_txt,head_font,fill_rgb,stroke_width=10)
    sub_txt=str(cfg.get("sub") or "").strip()
    if sub_txt:
        sub_font=_fit_font(d,sub_txt,54,head=False,max_width=952,min_size=36,stroke_width=6)
        _draw_shadowed_center(base,540,1100,sub_txt,sub_font,(255,255,255,255),stroke_width=6,shadow_offset=(0,5),shadow_blur=10)
    return base.convert("RGB")

def channels_psych(cfg):
    VOID=(5,5,7,255)
    base=Image.new("RGBA",(W,H),VOID)
    base.alpha_composite(_radial_glow_layer((W,H),(540,510),480,(255,59,48),68))
    base.alpha_composite(_radial_glow_layer((W,H),(540,530),290,(245,245,247),36))
    p=cfg.get("screenshot")
    if p and os.path.exists(p):
        _blend_soft_subject(base,p,(70,260,1010,860))
    badge=str(cfg.get("badge") or "人性心理").strip()
    _draw_capsule_badge(
        base, 64, 200, badge, F(42,False),
        bg_rgba=(18,18,24,205), border_rgba=(255,69,58,165), text_fill=(245,245,247,255), border_width=2
    )
    d=ImageDraw.Draw(base)
    main_txt=str(cfg.get("main") or "").strip()
    if main_txt:
        init_sz=196 if len(main_txt)<=4 else (192 if len(main_txt)<=5 else 180)
        head_font=_fit_font(d,main_txt,init_sz,head=True,max_width=952,min_size=128,stroke_width=10)
        _draw_shadowed_center(base,540,880,main_txt,head_font,(245,245,247,255),stroke_width=10)
    sub_txt=str(cfg.get("sub") or "").strip()
    if sub_txt:
        sc=str(cfg.get("sub_color") or "crimson").strip().lower()
        sub_fill=(212,212,216,255) if sc in ("muted","gray","silver") else (255,69,58,255)
        sub_font=_fit_font(d,sub_txt,46,head=False,max_width=952,min_size=32,stroke_width=5)
        _draw_shadowed_center(base,540,1100,sub_txt,sub_font,sub_fill,stroke_width=5,shadow_offset=(0,5),shadow_blur=10)
    return base.convert("RGB")

def _fit_cover_focus(im, tw, th, focus_x=0.5, focus_y=0.35):
    iw, ih = im.size
    sc = max(tw / iw, th / ih)
    nw, nh = max(1, int(iw * sc)), max(1, int(ih * sc))
    res = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = max(0, min(nw - tw, int((nw - tw) * focus_x)))
    y0 = max(0, min(nh - th, int((nh - th) * focus_y)))
    return res.crop((x0, y0, x0 + tw, y0 + th))

def _bottom_fade(base, start_y, end_y, max_alpha=255, rgb=(10, 10, 14)):
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    bw, bh = base.size
    for y in range(start_y, bh):
        if y >= end_y:
            a = max_alpha
        else:
            t = (y - start_y) / max(1, (end_y - start_y))
            a = int(max_alpha * (t ** 1.35))
        od.line([(0, y), (bw, y)], fill=(*rgb, a))
    return Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")

def _draw_stroke_shadow(draw, xy, text, fn, fill, stroke_width=6, shadow_offset=(4, 6)):
    x, y = xy
    if shadow_offset:
        draw.text(
            (x + shadow_offset[0], y + shadow_offset[1]),
            text, font=fn, fill=(0, 0, 0),
            stroke_width=stroke_width, stroke_fill=(0, 0, 0),
        )
    draw.text((x, y), text, font=fn, fill=fill, stroke_width=stroke_width, stroke_fill=(0, 0, 0))

def _center_x(draw, text, fn, canvas_w=W):
    bb = draw.textbbox((0, 0), text, font=fn)
    return (canvas_w - (bb[2] - bb[0])) // 2

def channels_news(cfg):
    """微信视频号 6:7 (1080x1260) 突发快讯红黑警报风（优设标题黑 + 阿里巴巴普惠体 Heavy，100% 免费商用）"""
    nw, nh = 1080, 1260
    bg = (10, 10, 14)
    canvas = Image.new("RGB", (nw, nh), bg)
    p = cfg.get("screenshot")
    if p and not os.path.exists(p):
        repo_p = os.path.join(os.path.dirname(os.path.dirname(BASE)), p)
        if os.path.exists(repo_p):
            p = repo_p
    if p and os.path.exists(p):
        photo = Image.open(p).convert("RGB")
        photo = ImageEnhance.Contrast(photo).enhance(1.16)
        photo = ImageEnhance.Color(photo).enhance(0.92)
        fx = float(cfg.get("focus_x", 0.52))
        fy = float(cfg.get("focus_y", 0.42))
        top_photo = _fit_cover_focus(photo, nw, 720, focus_x=fx, focus_y=fy)
        top_photo = _bottom_fade(top_photo, start_y=530, end_y=720, max_alpha=255, rgb=bg)
        canvas.paste(top_photo, (0, 98))
    d = ImageDraw.Draw(canvas)

    # Top full-width breaking news bar
    d.rectangle([0, 0, nw, 94], fill=(205, 18, 46))
    d.rectangle([0, 94, nw, 102], fill=(250, 204, 21))
    top_txt = str(cfg.get("top_bar") or cfg.get("badge") or "突发快讯").strip()
    f_top = _fit_font(d, top_txt, 32, head=False, max_width=nw - 72, min_size=22)
    d.text((_center_x(d, top_txt, f_top, nw), 24), top_txt, font=f_top, fill=(255, 255, 255))

    # Main explosive headline in YouSheBiaoTiHei
    h1 = str(cfg.get("main") or "").strip()
    if h1:
        f_h1 = _fit_font(d, h1, 134, head=True, max_width=nw - 96, min_size=56)
        _draw_stroke_shadow(d, (_center_x(d, h1, f_h1, nw), 748), h1, f_h1, fill=(255, 255, 255), stroke_width=8)

    # Highlighted crimson box for line 2
    h2 = str(cfg.get("highlight") or cfg.get("sub") or "").strip()
    if h2:
        f_h2 = _fit_font(d, h2, 94, head=False, max_width=nw - 150, min_size=44)
        bb2 = d.textbbox((0, 0), h2, font=f_h2)
        w2 = bb2[2] - bb2[0]
        bx0 = (nw - (w2 + 76)) // 2
        d.rounded_rectangle([bx0, 920, bx0 + w2 + 76, 1062], radius=18, fill=(215, 22, 52))
        _draw_stroke_shadow(d, (_center_x(d, h2, f_h2, nw), 936), h2, f_h2, fill=(254, 240, 138), stroke_width=4, shadow_offset=(3, 4))

    # Bottom clean summary line
    sub = str(cfg.get("summary") or "").strip()
    if sub:
        f_sub = _fit_font(d, sub, 31, head=False, max_width=nw - 72, min_size=22)
        d.text((_center_x(d, sub, f_sub, nw), 1122), sub, font=f_sub, fill=(241, 245, 249))

    return canvas

def adapt_cover_config(cfg: dict, config_path: str | None = None) -> dict:
    """Adapt episode script.json fields into cover config when `main` is absent."""
    out = dict(cfg)
    if out.get("main"):
        return out
    cover_title = out.get("coverTitle")
    if isinstance(cover_title, list) and cover_title:
        parts = [str(x).strip() for x in cover_title if str(x).strip()]
        if parts:
            out["main"] = parts[0]
            if len(parts) > 1 and not out.get("main2"):
                out["main2"] = parts[1]
    elif out.get("title"):
        out["main"] = str(out["title"]).strip()
    if not out.get("sub") and out.get("topic"):
        out["sub"] = str(out["topic"]).strip()
    if not out.get("genre") and out.get("contentTrack"):
        track_map = {
            "ai_tools": "ai_tool",
            "ai_frontier": "news",
            "extreme_science": "science",
            "math_geo": "math_geo",
            "psych": "psych",
            "emotion": "emotion",
        }
        out["genre"] = track_map.get(str(out["contentTrack"]).strip(), "science")
    if not out.get("screenshot") and isinstance(out.get("scenes"), list):
        repo_root = os.path.dirname(os.path.dirname(BASE))
        public_dir = os.path.join(repo_root, "public")
        for sc in out["scenes"]:
            if not isinstance(sc, dict):
                continue
            vis = sc.get("visual") if isinstance(sc.get("visual"), dict) else {}
            cands = []
            media = vis.get("media") if isinstance(vis.get("media"), dict) else {}
            if media.get("src"):
                cands.append(str(media["src"]))
            vid = vis.get("video") if isinstance(vis.get("video"), dict) else {}
            for fb in (vid.get("fallbackImages") or []):
                cands.append(str(fb))
            for rel in cands:
                for base_dir in (public_dir, repo_root, os.path.dirname(config_path) if config_path else ""):
                    if not base_dir:
                        continue
                    full = os.path.join(base_dir, rel)
                    if os.path.isfile(full):
                        out["screenshot"] = full
                        break
                if out.get("screenshot"):
                    break
            if out.get("screenshot"):
                break
    return out


if __name__=="__main__":
    import sys
    sys.path.insert(0, BASE)
    from style_engine import render_style, convert_3x4_to_6x7, convert_3x4_to_4x3

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template", default="", help="Override template (auto | S01..S20 | legacy)")
    ap.add_argument("--genre", default="", help="Override genre for auto randomizer")
    ap.add_argument("--all-ratios", action="store_true", help="Emit 3:4, 6:7, and 4:3 sibling covers")
    a = ap.parse_args()
    cfg = adapt_cover_config(json.load(open(a.config, encoding="utf-8")), config_path=a.config)
    if a.template:
        cfg["template"] = a.template
    if a.genre:
        cfg["genre"] = a.genre

    legacy = {
        "stars": stars,
        "vs": vs,
        "hook": hook,
        "result": result,
        "channels_science": channels_science,
        "channels_psych": channels_psych,
        "channels_news": channels_news,
    }
    tpl = str(cfg.get("template") or "auto").strip()
    if tpl in legacy:
        img = legacy[tpl](cfg)
        chosen = tpl
    else:
        chosen, img = render_style(cfg)

    out_dir = os.path.dirname(os.path.abspath(a.out))
    os.makedirs(out_dir, exist_ok=True)
    img.save(a.out, "PNG", optimize=True)
    print(f"saved {a.out} (style={chosen})")
    if a.all_ratios and img.size == (W, H):
        img.save(os.path.join(out_dir, "cover_shipinhao_3x4.png"), "PNG", optimize=True)
        c34 = os.path.join(out_dir, "cover_3x4.png")
        if os.path.exists(c34):
            img.save(c34, "PNG", optimize=True)
        convert_3x4_to_6x7(img).save(os.path.join(out_dir, "cover_shipinhao_6x7.png"), "PNG", optimize=True)
        convert_3x4_to_4x3(img).save(os.path.join(out_dir, "cover_shipinhao_4x3.png"), "PNG", optimize=True)
        print(f"saved multi-ratio covers in {out_dir}")
