from pathlib import Path
import math
import random
import re

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
MD = ROOT / "Codex正在偷偷写爆你的硬盘.md"
DOCX = ROOT / "Codex正在偷偷写爆你的硬盘.docx"
PACK_MD = ROOT / "资料包" / "Codex磁盘写入检查清单.md"
PACK_DOCX = ROOT / "资料包" / "Codex磁盘写入检查清单.docx"
FONT_PATH = "/System/Library/Fonts/STHeiti Medium.ttc"


def font(size):
    return ImageFont.truetype(FONT_PATH, size)


def jitter_line(draw, points, fill=(18, 18, 18), width=4):
    pts = []
    for x, y in points:
        pts.append((x + random.randint(-2, 2), y + random.randint(-2, 2)))
    draw.line(pts, fill=fill, width=width, joint="curve")


def label(draw, text, xy, color, size=34):
    draw.text(xy, text, fill=color, font=font(size))


def xiaohei(draw, x, y, scale=1.0, pose="stand"):
    w, h = int(70 * scale), int(96 * scale)
    draw.ellipse((x, y, x + w, y + h), fill=(10, 10, 10))
    eye = int(9 * scale)
    draw.ellipse((x + int(22 * scale), y + int(28 * scale), x + int(22 * scale) + eye, y + int(28 * scale) + eye), fill="white")
    draw.ellipse((x + int(43 * scale), y + int(28 * scale), x + int(43 * scale) + eye, y + int(28 * scale) + eye), fill="white")
    leg_y = y + h
    jitter_line(draw, [(x + int(25 * scale), leg_y), (x + int(14 * scale), leg_y + int(36 * scale))], width=max(3, int(4 * scale)))
    jitter_line(draw, [(x + int(48 * scale), leg_y), (x + int(60 * scale), leg_y + int(36 * scale))], width=max(3, int(4 * scale)))
    if pose == "push":
        jitter_line(draw, [(x + w - 3, y + int(47 * scale)), (x + w + int(55 * scale), y + int(38 * scale))], width=max(3, int(4 * scale)))
    elif pose == "carry":
        jitter_line(draw, [(x + int(8 * scale), y + int(45 * scale)), (x - int(45 * scale), y + int(18 * scale))], width=max(3, int(4 * scale)))
        jitter_line(draw, [(x + w - int(8 * scale), y + int(45 * scale)), (x + w + int(45 * scale), y + int(18 * scale))], width=max(3, int(4 * scale)))
    elif pose == "write":
        jitter_line(draw, [(x + w - 4, y + int(45 * scale)), (x + w + int(70 * scale), y + int(72 * scale))], width=max(3, int(4 * scale)))
    else:
        jitter_line(draw, [(x - 6, y + int(50 * scale)), (x - int(34 * scale), y + int(74 * scale))], width=max(3, int(4 * scale)))
        jitter_line(draw, [(x + w + 6, y + int(50 * scale)), (x + w + int(34 * scale), y + int(74 * scale))], width=max(3, int(4 * scale)))


def canvas():
    img = Image.new("RGB", (1280, 720), "white")
    return img, ImageDraw.Draw(img)


def image_01():
    img, d = canvas()
    jitter_line(d, [(250, 470), (1000, 470)], width=5)
    d.rounded_rectangle((430, 270, 850, 450), radius=24, outline=(18, 18, 18), width=5)
    d.rectangle((480, 310, 800, 390), outline=(18, 18, 18), width=4)
    label(d, "SSD", (590, 328), (18, 18, 18), 44)
    for x in [520, 585, 650, 715]:
        jitter_line(d, [(x, 245), (x + 20, 210), (x + 45, 245)], fill=(220, 60, 45), width=4)
    xiaohei(d, 280, 310, 1.0, "write")
    jitter_line(d, [(370, 378), (458, 358)], fill=(235, 135, 35), width=5)
    label(d, "后台写入", (220, 210), (235, 135, 35), 36)
    label(d, "硬盘不出声", (830, 215), (45, 100, 205), 36)
    label(d, "先体检", (930, 390), (220, 60, 45), 38)
    img.save(ASSETS / "01-ssd-sweat.png")


def image_02():
    img, d = canvas()
    for row in range(4):
        for col in range(5 - row):
            x = 520 + col * 95 + row * 45
            y = 410 - row * 55
            d.rounded_rectangle((x, y, x + 82, y + 42), radius=8, outline=(18, 18, 18), width=4)
            label(d, "log", (x + 16, y + 6), (18, 18, 18), 24)
    xiaohei(d, 300, 360, 1.05, "carry")
    d.rounded_rectangle((255, 284, 405, 340), radius=8, outline=(18, 18, 18), width=4)
    label(d, "67GB", (275, 292), (220, 60, 45), 32)
    jitter_line(d, [(405, 312), (520, 390)], fill=(235, 135, 35), width=5)
    label(d, "日志变砖", (520, 220), (220, 60, 45), 40)
    label(d, "不是越多越安全", (740, 490), (45, 100, 205), 32)
    img.save(ASSETS / "02-log-brick.png")


def image_03():
    img, d = canvas()
    jitter_line(d, [(420, 160), (690, 160), (690, 250)], width=7)
    d.arc((635, 210, 745, 320), 180, 360, fill=(18, 18, 18), width=7)
    for i in range(5):
        x = 650 + i * 28
        jitter_line(d, [(x, 335), (x - 12, 380), (x + 4, 424)], fill=(45, 100, 205), width=4)
    d.rounded_rectangle((470, 470, 850, 555), radius=20, outline=(18, 18, 18), width=5)
    label(d, "logs_2.sqlite", (520, 494), (18, 18, 18), 32)
    xiaohei(d, 290, 438, 0.9, "push")
    label(d, "空闲也写", (265, 350), (220, 60, 45), 36)
    label(d, "看水表", (760, 290), (235, 135, 35), 36)
    img.save(ASSETS / "03-background-tap.png")


def image_04():
    img, d = canvas()
    centers = [(350, 390, "macOS"), (640, 300, "Linux"), (930, 410, "Windows")]
    for x, y, name in centers:
        d.ellipse((x - 105, y - 60, x + 105, y + 60), outline=(18, 18, 18), width=5)
        label(d, name, (x - 55, y - 18), (18, 18, 18), 30)
        jitter_line(d, [(x + 70, y - 65), (x + 70, y - 125)], width=4)
        d.polygon([(x + 72, y - 125), (x + 145, y - 105), (x + 72, y - 85)], outline=(220, 60, 45), fill=None)
    xiaohei(d, 600, 480, 0.95, "stand")
    label(d, "不是单点小毛病", (440, 160), (220, 60, 45), 40)
    label(d, "同一个写入问题", (700, 540), (45, 100, 205), 34)
    jitter_line(d, [(470, 390), (565, 330), (750, 350), (825, 410)], fill=(235, 135, 35), width=5)
    img.save(ASSETS / "04-platform-alerts.png")


def image_05():
    img, d = canvas()
    d.rounded_rectangle((420, 150, 850, 575), radius=22, outline=(18, 18, 18), width=5)
    d.rounded_rectangle((540, 115, 730, 170), radius=15, outline=(18, 18, 18), width=5)
    items = ["看版本", "看日志", "看写入"]
    for i, item in enumerate(items):
        y = 245 + i * 100
        d.rectangle((490, y, 530, y + 40), outline=(18, 18, 18), width=4)
        jitter_line(d, [(496, y + 20), (512, y + 36), (538, y - 4)], fill=(220, 60, 45), width=5)
        label(d, item, (560, y - 4), (18, 18, 18), 34)
    xiaohei(d, 275, 410, 1.0, "write")
    label(d, "先停再查", (780, 610), (235, 135, 35), 34)
    label(d, "别硬删", (250, 310), (220, 60, 45), 34)
    img.save(ASSETS / "05-checklist.png")


def build_docx():
    doc = Document()
    styles = doc.styles
    styles["Normal"].font.name = "STHeiti"
    styles["Normal"].font.size = Pt(12)
    for raw in MD.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# "):
            p = doc.add_heading(line[2:], level=1)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            continue
        match = re.match(r"!\[[^\]]*\]\(([^)]+)\)", line)
        if match:
            img_path = ROOT / match.group(1)
            if img_path.exists():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run()
                run.add_picture(str(img_path), width=Inches(5.9))
            continue
        if line.startswith("> "):
            p = doc.add_paragraph(line[2:])
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.runs[0].italic = True
            continue
        doc.add_paragraph(line)
    doc.save(DOCX)


def build_pack_docx():
    doc = Document()
    doc.styles["Normal"].font.name = "STHeiti"
    doc.styles["Normal"].font.size = Pt(11)
    in_code = False
    code_lines = []
    for raw in PACK_MD.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                p = doc.add_paragraph("\n".join(code_lines))
                for run in p.runs:
                    run.font.name = "Menlo"
                    run.font.size = Pt(9)
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        if not line:
            continue
        if line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        else:
            doc.add_paragraph(line)
    doc.save(PACK_DOCX)


if __name__ == "__main__":
    random.seed(24)
    ASSETS.mkdir(exist_ok=True)
    image_01()
    image_02()
    image_03()
    image_04()
    image_05()
    build_docx()
    build_pack_docx()
