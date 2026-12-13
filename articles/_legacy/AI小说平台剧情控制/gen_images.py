#!/usr/bin/env python3
"""用 PIL 生成 AI 小说平台文章的封面图和内容结构图"""
import os
import math
import random
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)

FONT_PATH = "/System/Library/Fonts/STHeiti Medium.ttc"
FONT_SM = ImageFont.truetype(FONT_PATH, 22)
FONT_MD = ImageFont.truetype(FONT_PATH, 28)
FONT_LG = ImageFont.truetype(FONT_PATH, 36)
FONT_XL = ImageFont.truetype(FONT_PATH, 48)

BLACK = (30, 30, 30)
WHITE = (255, 255, 255)
RED = (220, 50, 50)
ORANGE = (240, 140, 30)
BLUE = (60, 120, 210)
GRAY = (160, 160, 160)
LIGHT_GRAY = (230, 230, 230)


def wobble_line(draw, pts, color=BLACK, width=2):
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        jitter = lambda: random.randint(-1, 1)
        draw.line(
            [(x1 + jitter(), y1 + jitter()), (x2 + jitter(), y2 + jitter())],
            fill=color, width=width
        )


def wobble_rect(draw, bbox, color=BLACK, width=2):
    x1, y1, x2, y2 = bbox
    wobble_line(draw, [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)], color, width)


def draw_xiaohei(draw, cx, cy, size=40, action=None):
    body_w, body_h = size, int(size * 1.2)
    draw.ellipse(
        [cx - body_w, cy - body_h, cx + body_w, cy + body_h],
        fill=BLACK
    )
    eye_r = size // 5
    eye_y = cy - body_h // 3
    draw.ellipse([cx - size//3 - eye_r, eye_y - eye_r, cx - size//3 + eye_r, eye_y + eye_r], fill=WHITE)
    draw.ellipse([cx + size//3 - eye_r, eye_y - eye_r, cx + size//3 + eye_r, eye_y + eye_r], fill=WHITE)
    leg_y = cy + body_h
    leg_len = size
    draw.line([(cx - size//3, leg_y), (cx - size//3, leg_y + leg_len)], fill=BLACK, width=3)
    draw.line([(cx + size//3, leg_y), (cx + size//3, leg_y + leg_len)], fill=BLACK, width=3)
    return cx, cy


def draw_label(draw, x, y, text, color=RED, font=FONT_SM):
    draw.text((x, y), text, fill=color, font=font)


def arrow(draw, x1, y1, x2, y2, color=ORANGE, width=2):
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    ahl = 12
    draw.line([(x2, y2), (x2 - ahl * math.cos(angle - 0.4), y2 - ahl * math.sin(angle - 0.4))], fill=color, width=width)
    draw.line([(x2, y2), (x2 - ahl * math.cos(angle + 0.4), y2 - ahl * math.sin(angle + 0.4))], fill=color, width=width)


def gen_cover():
    """封面图：AI 写小说，剧情崩了"""
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)
    random.seed(42)

    # 左侧：书本 + 断裂的线
    # 一本打开的书
    bx, by = 350, 380
    # 左页
    wobble_rect(draw, (bx - 120, by - 100, bx, by + 100), BLACK, 3)
    for i in range(6):
        draw.line([(bx - 110, by - 70 + i * 28), (bx - 10, by - 70 + i * 28)], fill=GRAY, width=1)
    # 右页
    wobble_rect(draw, (bx, by - 100, bx + 120, by + 100), BLACK, 3)
    for i in range(6):
        draw.line([(bx + 10, by - 70 + i * 28), (bx + 110, by - 70 + i * 28)], fill=GRAY, width=1)
    # 书脊
    draw.line([(bx, by - 100), (bx, by + 100)], fill=BLACK, width=3)

    # 从书里冒出的剧情线（乱成一团）
    random.seed(100)
    for _ in range(15):
        sx = bx + random.randint(-100, 100)
        sy = by - 100
        ex = bx + random.randint(-200, 200)
        ey = random.randint(80, 280)
        color = random.choice([RED, ORANGE, BLUE, GRAY])
        wobble_line(draw, [(sx, sy), ((sx+ex)//2 + random.randint(-60, 60), (sy+ey)//2), (ex, ey)], color, 2)

    # 中间大红叉 - 剧情崩了
    cx, cy = 640, 350
    draw.line([(cx - 40, cy - 40), (cx + 40, cy + 40)], fill=RED, width=6)
    draw.line([(cx + 40, cy - 40), (cx - 40, cy + 40)], fill=RED, width=6)
    # 圆圈
    draw.ellipse([cx - 55, cy - 55, cx + 55, cy + 55], outline=RED, width=3)

    # 右侧：断裂的链条（象征剧情连不上）
    chain_x = 900
    for i in range(5):
        cy2 = 200 + i * 80
        # 链环
        draw.ellipse([chain_x - 20, cy2 - 15, chain_x + 20, cy2 + 15], outline=BLACK, width=2)
        if i < 4:
            draw.line([(chain_x, cy2 + 15), (chain_x, cy2 + 65)], fill=BLACK, width=2)

    # 链条断裂处
    break_y = 360
    draw.line([(chain_x - 30, break_y), (chain_x - 10, break_y)], fill=RED, width=3)
    draw.line([(chain_x + 10, break_y), (chain_x + 30, break_y)], fill=RED, width=3)
    # 断裂闪电
    draw.text((chain_x + 35, break_y - 15), "⚡", fill=RED, font=FONT_SM)

    # 小黑在链条旁边很困惑
    draw_xiaohei(draw, 1020, 350, size=30)
    # 问号
    draw.text((1050, 270), "?", fill=ORANGE, font=FONT_LG)

    # 标题
    draw_label(draw, 80, 50, "我用 AI 做小说平台后发现", BLACK, FONT_LG)
    draw_label(draw, 80, 100, "最难的是控制剧情不崩", RED, FONT_XL)

    # 底部标注
    draw_label(draw, 80, 600, "AI 能写一章精彩的文，但让它写十章不崩", GRAY, FONT_MD)
    draw_label(draw, 80, 640, "比让它写代码难十倍", RED, FONT_MD)

    img.save(os.path.join(OUT, "cover.png"))
    print("  [OK] cover.png")


def gen_structure():
    """内容结构图：文章核心要点"""
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)
    random.seed(42)

    # 中心标题
    cx, cy = 640, 360
    wobble_rect(draw, (cx - 180, cy - 40, cx + 180, cy + 40), RED, 3)
    draw_label(draw, cx - 160, cy - 25, "AI 写小说，剧情怎么控", RED, FONT_LG)

    # 四个分支 - 顺时针
    branches = [
        (200, 180, "为什么崩", [
            "上下文窗口有限",
            "没有故事观",
            "天生爱重复",
        ], RED),
        (1050, 180, "三个方案", [
            "剧情圣经",
            "分段+审核",
            "只给大纲",
        ], BLUE),
        (1050, 530, "意外发现", [
            "擅长氛围，不擅长编故事",
            "人定骨架，AI 写血肉",
        ], ORANGE),
        (200, 530, "核心启示", [
            "一致性是 AI 产品护城河",
            "搞清边界比硬冲更重要",
        ], (80, 160, 80)),
    ]

    for bx, by, title, items, color in branches:
        # 连接线到中心
        arrow(draw, bx, by, cx + (180 if bx > cx else -180), cy, color, 2)

        # 标题框
        tw = len(title) * 22 + 30
        wobble_rect(draw, (bx - tw//2, by - 25, bx + tw//2, by + 25), color, 2)
        draw_label(draw, bx - tw//2 + 15, by - 15, title, color, FONT_MD)

        # 子项
        for i, item in enumerate(items):
            iy = by + 50 + i * 35
            draw.text((bx - 80, iy), "•", fill=color, font=FONT_SM)
            draw.text((bx - 60, iy), item, fill=BLACK, font=FONT_SM)

    # 左上角小黑
    draw_xiaohei(draw, 100, 80, size=25)
    draw_label(draw, 130, 60, "一篇文章的骨架", GRAY, FONT_SM)

    # 装饰 - 流程箭头连接各分支
    arrow(draw, 350, 180, 950, 180, LIGHT_GRAY, 1)
    arrow(draw, 1050, 250, 1050, 500, LIGHT_GRAY, 1)
    arrow(draw, 950, 530, 350, 530, LIGHT_GRAY, 1)
    arrow(draw, 200, 500, 200, 250, LIGHT_GRAY, 1)

    img.save(os.path.join(OUT, "structure.png"))
    print("  [OK] structure.png")


if __name__ == "__main__":
    print("生成 AI 小说平台文章配图...\n")
    gen_cover()
    gen_structure()
    print("\n全部完成！")
