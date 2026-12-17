"""Base repository enforcing unified GrowthDB access."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from ..constants import PLATFORM_SET
from ..db import GrowthDB


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def require_valid_platform(platform: str, *, allow_none: bool = False) -> Optional[str]:
    if platform is None and allow_none:
        return None
    if platform not in PLATFORM_SET:
        raise ValueError(f"Invalid platform '{platform}'; allowed: {sorted(PLATFORM_SET)}")
    return platform


class BaseRepository:
    """All domain repositories inherit from BaseRepository and talk exclusively through GrowthDB."""

    def __init__(self, db: GrowthDB) -> None:
        self._db = db

    @property
    def db(self) -> GrowthDB:
        return self._db
