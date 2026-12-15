"""Compatibility shim: canonical module now lives at scripts/engines/cinematic_essay_v3.py."""
from pathlib import Path
import importlib
import sys

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_mod = importlib.import_module("scripts.engines.cinematic_essay_v3")
globals().update({k: v for k, v in vars(_mod).items() if k not in ("__name__", "__file__", "__package__", "__spec__", "__loader__")})
