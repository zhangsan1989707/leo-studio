"""Constants and enums for Leo Studio 2.0 Growth Data Warehouse (S1.2)."""

from __future__ import annotations

from typing import FrozenSet, Tuple

PLATFORMS: Tuple[str, ...] = (
    "douyin",
    "wechat_channels",
    "wechat_mp",
    "toutiao",
)
PLATFORM_SET: FrozenSet[str] = frozenset(PLATFORMS)

ASSET_TYPES: Tuple[str, ...] = (
    "short_video",
    "long_video",
    "article",
    "image_post",
)
ASSET_TYPE_SET: FrozenSet[str] = frozenset(ASSET_TYPES)

LENGTH_BUCKETS: Tuple[str, ...] = (
    "short",
    "medium",
    "long",
    "unknown",
)
LENGTH_BUCKET_SET: FrozenSet[str] = frozenset(LENGTH_BUCKETS)

OBS_WINDOWS: Tuple[str, ...] = (
    "t_6h",
    "t_24h",
    "t_72h",
    "t_7d",
    "t_14d",
    "t_30d",
    "latest",
)
OBS_WINDOW_SET: FrozenSet[str] = frozenset(OBS_WINDOWS)

DEFAULT_BUSY_TIMEOUT_MS: int = 5000
DEFAULT_MAX_RETRIES: int = 5
DEFAULT_RETRY_BASE_DELAY_SEC: float = 0.05
DEFAULT_RETRY_MAX_DELAY_SEC: float = 1.0

MIGRATION_LOCK_FILENAME: str = ".growth.migrate.lock"
WRITE_LOCK_FILENAME: str = ".growth.write.lock"
