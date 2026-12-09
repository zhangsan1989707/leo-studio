"""统一路径与配置加载（已集成至 kepu-video/scripts/y2d，支持环境变量覆盖）。"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

# scripts/y2d/common/config.py -> kepu-video 根目录
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
SRC_DIR = ROOT_DIR / "scripts" / "y2d"
CONFIG_DIR = ROOT_DIR / "config" / "y2d"
ASSETS_DIR = ROOT_DIR / "public" / "y2d"
FONTS_DIR = ASSETS_DIR / "fonts"
BGM_DIR = ASSETS_DIR / "bgm"
INPUT_DIR = ROOT_DIR / ".cache" / "y2d" / "input_audio"
OUTPUT_DIR = ROOT_DIR / "out"
SCRIPTS_DIR = ROOT_DIR / "episodes"
DOWNLOADS_DIR = ROOT_DIR / ".cache" / "y2d" / "downloads"

SETTINGS_PATH = CONFIG_DIR / "settings.json"
COMPLIANCE_RULES_PATH = CONFIG_DIR / "compliance_rules.json"

_LEGACY_PREFIX_MAP = {
    "downloads": DOWNLOADS_DIR,
    "input_audio": INPUT_DIR,
    "assets": ASSETS_DIR,
    "config": CONFIG_DIR,
    "output": OUTPUT_DIR,
}


@lru_cache(maxsize=1)
def load_settings() -> dict[str, Any]:
    if SETTINGS_PATH.exists():
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    return {}


def get_voicestudio_config() -> dict[str, str]:
    cfg = load_settings().get("voicestudio", {})
    return {
        "base_url": os.environ.get("VOICESTUDIO_BASE_URL") or cfg.get("base_url", "http://localhost:3900/v1"),
        "default_model": os.environ.get("VOICESTUDIO_MODEL") or cfg.get("default_model", "omnivoice"),
        "default_voice": os.environ.get("VOICESTUDIO_VOICE") or cfg.get("default_voice", "40f46a34"),
        "repo_hint": os.environ.get("VOICESTUDIO_REPO") or cfg.get("repo_hint", ""),
    }


def resolve_project_path(path_str: str | Path) -> Path:
    p = Path(path_str)
    if p.is_absolute():
        return p
    parts = p.parts
    if parts and parts[0] in _LEGACY_PREFIX_MAP:
        return _LEGACY_PREFIX_MAP[parts[0]].joinpath(*parts[1:])
    return ROOT_DIR / p


def resolve_bgm_path(explicit_bgm: str | None = None) -> Path | None:
    """按优先级查找 BGM：显式参数 > 环境变量 > 项目 public/y2d/bgm > kepu-video/public/bgm > settings 回退路径。"""
    candidates: list[Path] = []
    if explicit_bgm:
        candidates.append(resolve_project_path(explicit_bgm))
    env_bgm = os.environ.get("Y2D_BGM_PATH")
    if env_bgm:
        candidates.append(resolve_project_path(env_bgm))
    audio_cfg = load_settings().get("audio", {})
    if audio_cfg.get("bgm_path"):
        candidates.append(resolve_project_path(audio_cfg["bgm_path"]))
    for fb in audio_cfg.get("bgm_fallback_paths", []):
        candidates.append(resolve_project_path(fb))

    for cand in candidates:
        if cand.exists():
            return cand
    return None


def ep_output_dir(ep_id: str) -> Path:
    ep_dir = OUTPUT_DIR / ep_id
    ep_dir.mkdir(parents=True, exist_ok=True)
    return ep_dir
