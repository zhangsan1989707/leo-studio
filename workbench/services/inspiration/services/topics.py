"""S1.4.5 topic -> video production promotion logic.

Converts an *adopted* candidate topic into a traceable video production task,
reusing the existing `create_video_task` (S1.4.1) and passing `topic_id` so the
full chain 灵感素材 -> 洞察 -> 选题 -> 视频任务 remains reconstructable.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from pathlib import Path

from ..db import InspirationDB
from ..repo.topics import TopicRepo

_VALID_VIDEO_PLATFORMS = ("wechat_channels", "douyin", "wechat_mp", "all")


def _coerce_platform(raw: Optional[str]) -> str:
    p = (raw or "").strip()
    return p if p in _VALID_VIDEO_PLATFORMS else "wechat_channels"


def promote_topic_to_video_task(
    db: InspirationDB,
    topic_id: str,
    *,
    engine_type: str = "cinematic_v3",
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Create a video production task from an *adopted* topic.

    - Refuses topics whose review_status != 'adopted'.
    - Uses a stable slug derived from topic_id, so repeated clicks are idempotent
      (reuses the existing task via `create_video_task`'s slug-uniqueness guard).
    - Stores topic/insight/asset provenance in `topic_id` + `config_json`.
    """
    repo = TopicRepo(db)
    detail = repo.get_topic(topic_id)
    if detail is None:
        raise KeyError(f"Topic not found: {topic_id}")
    topic = detail["topic"]
    if str(topic["review_status"]) != "adopted":
        raise ValueError("只有已通过审核（adopted）的选题才能创建视频生产任务")

    # Stable, slug-safe, human-readable: topic_id = top_<hex10> -> topic-<hex10>
    slug = f"topic-{str(topic_id)[4:]}"

    # Local import avoids a module-level cycle with services.video_production.
    from services.video_production import create_video_task

    return create_video_task(
        db,
        slug=slug,
        title=str(topic["title"] or "未命名选题")[:200],
        engine_type=engine_type,
        target_platform=_coerce_platform(topic.get("target_platform")),
        source_type="inspiration_asset",
        source_ref_id=str(topic["asset_id"]),
        topic_id=topic_id,
        config={
            "topic_id": topic_id,
            "insight_id": topic["insight_id"],
            "asset_id": topic["asset_id"],
            "angle": topic.get("angle"),
            "summary": topic.get("summary"),
            "expected_value": topic.get("expected_value"),
            "evidence": topic.get("evidence"),
        },
        repo_root=repo_root,
    )
