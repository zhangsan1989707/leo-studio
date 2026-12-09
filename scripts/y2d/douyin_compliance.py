#!/usr/bin/env python3
"""
抖音 / 微信视频号内容合规与 OCR/ASR 高危词自动检测与脱敏工具。
规则库托管于 config/compliance_rules.json，支持：
- 分级拦截：block（高危红线词，默认阻断）与 warn（风格提示词）
- 全链路扫描：脚本 JSON（正文/字幕/封面/发布文案）、纯文本发布包
- 平台规范质检：抖音标题 ≤30 字、视频号短标题 6~16 字、禁用 AI 降权标签

用法:
  python3 src/douyin_compliance.py check scripts_json/life_peak_full_zh.json
  python3 src/douyin_compliance.py check output/life_peak_full_zh/douyin_publish_info.txt
  python3 src/douyin_compliance.py sanitize scripts_json/calhoun_effect_full_zh.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common.config import COMPLIANCE_RULES_PATH


@dataclass
class Finding:
    level: str  # "block" | "warn"
    location: str
    message: str


@lru_cache(maxsize=1)
def load_rules() -> dict[str, Any]:
    if not COMPLIANCE_RULES_PATH.exists():
        raise FileNotFoundError(f"找不到合规规则文件: {COMPLIANCE_RULES_PATH}")
    raw = json.loads(COMPLIANCE_RULES_PATH.read_text(encoding="utf-8"))
    # 按关键词长度降序排序，避免短词误抢长词替换
    raw["block"] = sorted(raw.get("block", []), key=lambda x: len(x[0]), reverse=True)
    raw["warn"] = sorted(raw.get("warn", []), key=lambda x: len(x[0]), reverse=True)
    return raw


def scan_text_detailed(text: str) -> tuple[list[str], list[str]]:
    """返回 (block_hits, warn_hits)。"""
    rules = load_rules()
    block_hits = [bad for bad, _ in rules["block"] if bad in text]
    warn_hits = [bad for bad, _ in rules["warn"] if bad in text]
    for tag in rules.get("forbidden_hashtags", []):
        if tag in text:
            block_hits.append(tag)
    return block_hits, warn_hits


def scan_text(text: str) -> list[str]:
    """向后兼容：返回所有命中的高危词与提示词。"""
    b, w = scan_text_detailed(text)
    return b + w


def sanitize_text(text: str, include_warn: bool = True) -> str:
    rules = load_rules()
    out = text
    pairs = list(rules["block"]) + (list(rules["warn"]) if include_warn else [])
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    for bad, good in pairs:
        out = out.replace(bad, good)
    return out


DEFAULT_WX_ALLOWED_SYMBOLS = "《》“”‘’\"\"''：:+＋？?%％℃ "


def find_invalid_wechat_short_title_chars(text: str) -> list[str]:
    """检测视频号短标题中不支持的特殊符号（仅允许中英文、数字、空格及官方支持的标点）。"""
    rules = load_rules()
    allowed = set(rules.get("limits", {}).get("wechat_short_title_allowed_symbols", DEFAULT_WX_ALLOWED_SYMBOLS))
    bad: list[str] = []
    for ch in text:
        if ("\u4e00" <= ch <= "\u9fff") or (ch.isascii() and ch.isalnum()) or ch in allowed:
            continue
        if ch not in bad:
            bad.append(ch)
    return bad


def _scan_field(location: str, text: str, findings: list[Finding]) -> None:
    if not text:
        return
    b_hits, w_hits = scan_text_detailed(text)
    if b_hits:
        findings.append(Finding("block", location, f"命中红线词: {', '.join(b_hits)}"))
    if w_hits:
        findings.append(Finding("warn", location, f"命中提示词: {', '.join(w_hits)}"))


def check_json_detailed(script_path: Path) -> list[Finding]:
    data = json.loads(script_path.read_text(encoding="utf-8"))
    rules = load_rules()
    limits = rules.get("limits", {})
    dy_max = int(limits.get("douyin_title_max", 30))
    wx_min = int(limits.get("wechat_short_title_min", 6))
    wx_max = int(limits.get("wechat_short_title_max", 16))

    findings: list[Finding] = []

    _scan_field("title", str(data.get("title", "")), findings)

    for blk in ("cold_open", "outro"):
        if isinstance(data.get(blk), dict):
            _scan_field(blk, str(data[blk].get("text", "")), findings)

    for seg in data.get("segments", []):
        seg_id = seg.get("id", "?")
        for field in ("text", "sub"):
            _scan_field(f"seg#{seg_id}.{field}", str(seg.get(field, "")), findings)

    # 扫描数据驱动打包字段（封面文案、Cold Open/Outro 卡片、发布文案与字数红线）
    pkg = data.get("package", {})
    if isinstance(pkg, dict) and pkg:
        cov = pkg.get("cover", {})
        for k in ("line1", "line2", "pill", "pill_3x4", "badge_3x4", "badge_16x9", "kicker_16x9", "tag_4x3"):
            if cov.get(k):
                _scan_field(f"package.cover.{k}", str(cov[k]), findings)

        for card_key in ("cold_open_card", "outro_card"):
            card = pkg.get(card_key, {})
            if isinstance(card, dict):
                for ck, cv in card.items():
                    if isinstance(cv, str):
                        _scan_field(f"package.{card_key}.{ck}", cv, findings)

        pub = pkg.get("publish", {})
        if isinstance(pub, dict):
            for idx, item in enumerate(pub.get("douyin_titles", []), start=1):
                t = item.get("text", "") if isinstance(item, dict) else str(item)
                _scan_field(f"package.publish.douyin_titles[{idx}]", t, findings)
                if len(t) > dy_max:
                    findings.append(
                        Finding("block", f"package.publish.douyin_titles[{idx}]", f"抖音标题超长 ({len(t)} > {dy_max} 字): {t}")
                    )
            for idx, item in enumerate(pub.get("wechat_short_titles", []), start=1):
                t = item.get("text", "") if isinstance(item, dict) else str(item)
                _scan_field(f"package.publish.wechat_short_titles[{idx}]", t, findings)
                if not (wx_min <= len(t) <= wx_max):
                    findings.append(
                        Finding(
                            "block",
                            f"package.publish.wechat_short_titles[{idx}]",
                            f"视频号短标题字数违规 ({len(t)} 字，要求 {wx_min}~{wx_max} 字): {t}",
                        )
                    )
                bad_chars = find_invalid_wechat_short_title_chars(t)
                if bad_chars:
                    findings.append(
                        Finding(
                            "block",
                            f"package.publish.wechat_short_titles[{idx}]",
                            f"视频号短标题含不支持字符 {''.join(bad_chars)}（仅支持书名号/引号/冒号/加号/问号/百分号/摄氏度，逗号请用空格代替）: {t}",
                        )
                    )
            for key in ("douyin_desc", "wechat_desc", "pin_comment"):
                if pub.get(key):
                    _scan_field(f"package.publish.{key}", str(pub[key]), findings)
            tags_str = " ".join(pub.get("hashtags", []))
            _scan_field("package.publish.hashtags", tags_str, findings)

    return findings


def check_json(script_path: Path) -> list[tuple[str, list[str]]]:
    """向后兼容旧接口，仅返回 (loc, [msg]) 列表。"""
    return [(f.location, [f.message]) for f in check_json_detailed(script_path)]


def check_text_file(file_path: Path) -> list[Finding]:
    text = file_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    # 忽略发布防呆自检栏中作为反面示例提及的禁用标签说明行
    filtered_lines = [
        line for line in lines if "防呆自检" not in line and "无 #作品由ai生成" not in line
    ]
    findings: list[Finding] = []
    _scan_field(file_path.name, "\n".join(filtered_lines), findings)

    in_wx_short = False
    for idx, line in enumerate(lines, start=1):
        if line.startswith("【1. 短标题"):
            in_wx_short = True
            continue
        if in_wx_short:
            if not line.strip() or line.startswith("【") or line.startswith("==="):
                in_wx_short = False
                continue
            m = re.match(r"^方案[A-Z]（[^）]*）：(.+)$", line.strip())
            if m:
                title_txt = m.group(1)
                bad_chars = find_invalid_wechat_short_title_chars(title_txt)
                if bad_chars:
                    findings.append(
                        Finding(
                            "block",
                            f"{file_path.name}:L{idx}",
                            f"视频号短标题含不支持字符 {''.join(bad_chars)}（逗号请用空格代替，禁用感叹号）: {title_txt}",
                        )
                    )
    return findings


def print_report(findings: list[Finding], target: Path) -> tuple[int, int]:
    blocks = [f for f in findings if f.level == "block"]
    warns = [f for f in findings if f.level == "warn"]
    if blocks:
        print(f"[BLOCK] {target.name} 检测到 {len(blocks)} 处红线违规：")
        for f in blocks:
            print(f"  - [{f.location}] {f.message}")
    if warns:
        print(f"[WARN] {target.name} 检测到 {len(warns)} 处风格提示：")
        for f in warns:
            print(f"  - [{f.location}] {f.message}")
    if not blocks and not warns:
        print(f"[OK] 合规与字数质检通过（0 红线 / 0 提示）: {target}")
    return len(blocks), len(warns)


def main() -> None:
    parser = argparse.ArgumentParser(description="抖音/视频号合规词与字数质检工具")
    parser.add_argument("cmd", choices=["check", "sanitize"])
    parser.add_argument("target", type=Path)
    parser.add_argument("--strict-warn", action="store_true", help="将 warn 提示也视为失败（非零退出）")
    args = parser.parse_args()

    if args.cmd == "check":
        if args.target.suffix == ".json":
            findings = check_json_detailed(args.target)
        else:
            findings = check_text_file(args.target)
        n_block, n_warn = print_report(findings, args.target)
        if n_block > 0 or (args.strict_warn and n_warn > 0):
            sys.exit(1)
    elif args.cmd == "sanitize":
        text = args.target.read_text(encoding="utf-8")
        cleaned = sanitize_text(text)
        args.target.write_text(cleaned, encoding="utf-8")
        print(f"[OK] 已自动脱敏: {args.target}")


if __name__ == "__main__":
    main()
