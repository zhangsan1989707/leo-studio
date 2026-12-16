"""Unified Python interpreter resolution for all workbench routes & services."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_HOMEBREW_PY313 = "/opt/homebrew/bin/python3.13"


def resolve_python_bin() -> str:
    env_override = os.environ.get("WORKBENCH_PYTHON", "").strip()
    if env_override and Path(env_override).exists():
        return env_override
    if Path(_HOMEBREW_PY313).exists():
        return _HOMEBREW_PY313
    return sys.executable or "python3"


PYTHON_BIN: str = resolve_python_bin()
