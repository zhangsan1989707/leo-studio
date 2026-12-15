#!/opt/homebrew/bin/python3.13
"""Render the 2 WeChat Channels 3D character prototype videos (Plan A + Plan B)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from core.character_3d import composite_character_onto_video


def main() -> None:
    # 1. Plan A Demo -> dopamine-baseline-trap (1080x1920 warm parchment)
    src_a = ROOT / "out" / "dopamine-baseline-trap" / "dopamine-baseline-trap.mp4"
    dst_a = ROOT / "out" / "dopamine-baseline-trap" / "dopamine-baseline-trap_charA_demo.mp4"
    composite_character_onto_video(
        src_a,
        dst_a,
        character="A",
        bg_theme="light",
        sprite_size=(220, 290),
        pos_xy=(745, 425),
        char_fps=8,
        keyframes=[
            {"t": 0.0,  "yaw": -24.0, "pitch": 6.0, "pose": "think", "expression": "curious", "dx": 0, "dy": 0},
            {"t": 14.0, "yaw": -36.0, "pitch": 8.0, "pose": "slump", "expression": "tired",   "dx": -10, "dy": 6},
            {"t": 32.0, "yaw": -32.0, "pitch": 7.0, "pose": "slump", "expression": "tired",   "dx": -8, "dy": 6},
            {"t": 36.0, "yaw": 18.0,  "pitch": 4.0, "pose": "point", "expression": "happy",   "dx": 8, "dy": -6},
            {"t": 52.0, "yaw": 8.0,   "pitch": 4.0, "pose": "point", "expression": "happy",   "dx": 4, "dy": -4},
        ],
    )

    # 2. Plan B Demo -> lighthouse-dark-interval (1280x720 midnight gold)
    src_b = ROOT / "out" / "lighthouse-dark-interval" / "lighthouse-dark-interval.mp4"
    dst_b = ROOT / "out" / "lighthouse-dark-interval" / "lighthouse-dark-interval_charB_demo.mp4"
    composite_character_onto_video(
        src_b,
        dst_b,
        character="B",
        bg_theme="dark",
        sprite_size=(195, 255),
        pos_xy=(16, 452),
        char_fps=8,
        keyframes=[
            {"t": 0.0,  "yaw": 38.0, "pitch": 5.0, "pose": "look_horizon", "expression": "normal", "dx": 0, "dy": 0},
            {"t": 14.0, "yaw": 32.0, "pitch": 5.0, "pose": "lantern",      "expression": "normal", "dx": 6, "dy": 0},
            {"t": 36.0, "yaw": 24.0, "pitch": 4.0, "pose": "lantern_warm", "expression": "normal", "dx": 10, "dy": -4},
            {"t": 54.0, "yaw": 12.0, "pitch": 4.0, "pose": "lantern_warm", "expression": "normal", "dx": 12, "dy": -4},
        ],
    )

    # Extract verification frames
    prev = ROOT / "out" / "_char_preview"
    prev.mkdir(parents=True, exist_ok=True)
    for tag, mp4, times in [("demoA", dst_a, [6, 24, 42]), ("demoB", dst_b, [6, 24, 44])]:
        for t in times:
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(mp4), "-frames:v", "1", str(prev / f"{tag}_{t}s.png")],
                check=True,
            )
    print("ALL PROTOTYPES AND QC FRAMES COMPLETE!", flush=True)


if __name__ == "__main__":
    main()
