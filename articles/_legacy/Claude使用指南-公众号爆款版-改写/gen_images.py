#!/usr/bin/env python3
"""生成封面图和内容结构图"""
import os
import math
import random
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))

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


def draw_xiaohei(draw, cx, cy, size=40):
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


def draw_label(draw, x, y, text, color=RED, font=FONT_SM):
    draw.text((x, y), text, fill=color, font=font)


def arrow(draw, x1, y1, x2, y2, color=ORANGE, width=2):
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    ahl = 12
    draw.line([(x2, y2), (x2 - ahl * math.cos(angle - 0.4), y2 - ahl * math.sin(angle - 0.4))], fill=color, width=width)
    draw.line([(x2, y2), (x2 - ahl * math.cos(angle + 0.4), y2 - ahl * math.sin(angle + 0.4))], fill=color, width=width)


def gen_cover():
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)
    random.seed(42)

    # 左侧：垃圾桶 + 被扔掉的prompt卡片
    bx, by = 300, 400
    # 垃圾桶
    wobble_rect(draw, (bx - 60, by - 30, bx + 60, by + 80), BLACK, 3)
    # 垃圾桶口
    draw.line([(bx - 70, by - 30), (bx + 70, by - 30)], fill=BLACK, width=4)
    # 垃圾桶盖
    wobble_rect(draw, (bx - 50, by - 50, bx + 50, by - 30), BLACK, 2)

    # 飞出去的prompt卡片
    cards = [(180, 250), (120, 180), (220, 140)]
    for i, (cx, cy) in enumerate(cards):
        # 卡片
        wobble_rect(draw, (cx - 30, cy - 15, cx + 30, cy + 15), GRAY, 2)
        # 卡片上的文字
        draw.text((cx - 20, cy - 5), "P" + str(i+1), fill=GRAY, font=FONT_SM)
        # 飞出去的弧线
        arrow(draw, bx - 20, by - 50, cx + 30, cy + 15, LIGHT_GRAY, 1)

    # 右侧：整齐的markdown文件夹
    fx, fy = 800, 350
    # 文件夹
    wobble_rect(draw, (fx - 80, fy - 100, fx + 80, fy + 100), BLUE, 3)
    # 文件夹标签
    draw.rectangle([fx - 30, fy - 100, fx + 30, fy - 80], fill=BLUE)
    draw.text((fx - 25, fy - 95), ".md", fill=WHITE, font=FONT_SM)

    # 文件夹里的文件
    for i in range(4):
        iy = fy - 70 + i * 45
        wobble_rect(draw, (fx - 60, iy, fx + 60, iy + 35), LIGHT_GRAY, 1)
        draw.text((fx - 45, iy + 5), f"文件{i+1}.md", fill=GRAY, font=FONT_SM)

    # 小黑站在文件夹旁，竖大拇指
    draw_xiaohei(draw, 960, 350, size=30)
    draw.text((980, 280), "👍", fill=ORANGE, font=FONT_LG)

    # 标题
    draw_label(draw, 80, 60, "用了三个月 Claude", BLACK, FONT_XL)
    draw_label(draw, 80, 120, "我删掉了 200 条 Prompt", RED, FONT_XL)

    # 副标题
    draw_label(draw, 80, 190, "之前花大量时间整理的 Prompt 模板，现在用不上了", GRAY, FONT_MD)

    # 连接箭头
    arrow(draw, 450, 400, 700, 400, ORANGE, 3)
    draw_label(draw, 520, 370, "替代", ORANGE, FONT_MD)

    img.save(os.path.join(OUT, "cover.png"))
    print("  [OK] cover.png")


def gen_structure():
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)
    random.seed(42)

    # 中心标题
    cx, cy = 640, 360
    wobble_rect(draw, (cx - 200, cy - 40, cx + 200, cy + 40), RED, 3)
    draw_label(draw, cx - 180, cy - 25, "Claude 用法：文本文件 > Prompt", RED, FONT_LG)

    # 四个分支
    branches = [
        (200, 180, "核心思路", [
            "用 Markdown 文件替代 Prompt",
            "给 AI 提供持续上下文",
            "不用每次重新解释背景",
        ], RED),
        (1050, 180, "三个关键功能", [
            "Cowork：读本地文件",
            "Extended Thinking：先想再说",
            "Artifacts：输出可交互内容",
        ], BLUE),
        (1050, 530, "实际效果", [
            "省掉反复调整 Prompt 的时间",
            "输出语气更贴近个人风格",
            "工作流从6步缩到3步",
        ], ORANGE),
        (200, 530, "核心观点", [
            "AI 竞争从'谁更聪明'",
            "变成'谁更理解上下文'",
        ], (80, 160, 80)),
    ]

    for bx, by, title, items, color in branches:
        arrow(draw, bx, by, cx + (200 if bx > cx else -200), cy, color, 2)

        tw = len(title) * 22 + 30
        wobble_rect(draw, (bx - tw//2, by - 25, bx + tw//2, by + 25), color, 2)
        draw_label(draw, bx - tw//2 + 15, by - 15, title, color, FONT_MD)

        for i, item in enumerate(items):
            iy = by + 50 + i * 35
            draw.text((bx - 80, iy), "•", fill=color, font=FONT_SM)
            draw.text((bx - 60, iy), item, fill=BLACK, font=FONT_SM)

    # 装饰箭头
    arrow(draw, 350, 180, 950, 180, LIGHT_GRAY, 1)
    arrow(draw, 1050, 250, 1050, 500, LIGHT_GRAY, 1)
    arrow(draw, 950, 530, 350, 530, LIGHT_GRAY, 1)
    arrow(draw, 200, 500, 200, 250, LIGHT_GRAY, 1)

    draw_xiaohei(draw, 640, 60, size=25)
    draw_label(draw, 560, 20, "一篇文章的骨架", GRAY, FONT_SM)

    img.save(os.path.join(OUT, "structure.png"))
    print("  [OK] structure.png")


if __name__ == "__main__":
    print("生成配图...\n")
    gen_cover()
    gen_structure()
    print("\n全部完成！")
