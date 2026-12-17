"""Validation and fallback resolution for resource_constraints JSON Schema."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from ..constants import PLATFORMS, PLATFORM_SET


class ResourceConstraintValidationError(ValueError):
    """Raised when resource_constraints payload violates schema rules."""


# Standard JSON Schema (Draft 2020-12 compatible) for documentation & external tooling
RESOURCE_CONSTRAINTS_JSON_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "LeoStudioResourceConstraints",
    "type": "object",
    "required": ["schema_version", "platforms"],
    "additionalProperties": False,
    "properties": {
        "schema_version": {"type": "string", "minLength": 1},
        "global_daily_max": {"type": "integer", "minimum": 0},
        "allow_zero_publish": {"type": "boolean"},
        "platforms": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                platform: {
                    "type": "object",
                    "required": ["soft_target_min", "hard_max"],
                    "additionalProperties": False,
                    "properties": {
                        "soft_target_min": {"type": "integer", "minimum": 0},
                        "hard_max": {"type": "integer", "minimum": 0},
                        "min_interval_hours": {"type": "number", "minimum": 0},
                        "enabled": {"type": "boolean"},
                    },
                }
                for platform in PLATFORMS
            },
        },
    },
}

# Safe conservative fallback when config is missing or omits a platform.
# Allows zero publishing (soft_target_min=0) so dynamic cadence never forces spam.
DEFAULT_PLATFORM_CONSTRAINT: Dict[str, Any] = {
    "soft_target_min": 0,
    "hard_max": 1,
    "min_interval_hours": 12.0,
    "enabled": True,
}

DEFAULT_RESOURCE_CONSTRAINTS: Dict[str, Any] = {
    "schema_version": "1.0",
    "global_daily_max": 4,
    "allow_zero_publish": True,
    "platforms": {
        platform: copy.deepcopy(DEFAULT_PLATFORM_CONSTRAINT)
        for platform in PLATFORMS
    },
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_resource_constraints(payload: Any) -> Dict[str, Any]:
    """Strictly validate a resource_constraints dictionary.

    Enforces:
    1. Allowed top-level fields and types.
    2. Platform keys strictly belong to PLATFORMS (douyin, wechat_channels, wechat_mp, toutiao).
    3. soft_target_min >= 0, hard_max >= 0, and soft_target_min <= hard_max.
    """
    if not isinstance(payload, dict):
        raise ResourceConstraintValidationError("resource_constraints must be a JSON object")

    allowed_top = {"schema_version", "global_daily_max", "allow_zero_publish", "platforms"}
    unknown_top = set(payload.keys()) - allowed_top
    if unknown_top:
        raise ResourceConstraintValidationError(
            f"Unknown top-level keys in resource_constraints: {sorted(unknown_top)}"
        )

    schema_version = payload.get("schema_version")
    if not isinstance(schema_version, str) or not schema_version.strip():
        raise ResourceConstraintValidationError("schema_version must be a non-empty string")

    if "global_daily_max" in payload:
        gdm = payload["global_daily_max"]
        if not _is_int(gdm) or gdm < 0:
            raise ResourceConstraintValidationError("global_daily_max must be an integer >= 0")

    if "allow_zero_publish" in payload and not isinstance(payload["allow_zero_publish"], bool):
        raise ResourceConstraintValidationError("allow_zero_publish must be a boolean")

    platforms_cfg = payload.get("platforms")
    if not isinstance(platforms_cfg, dict) or not platforms_cfg:
        raise ResourceConstraintValidationError("platforms must be a non-empty object")

    allowed_platform_keys = {"soft_target_min", "hard_max", "min_interval_hours", "enabled"}
    for platform, cfg in platforms_cfg.items():
        if platform not in PLATFORM_SET:
            raise ResourceConstraintValidationError(
                f"Invalid platform '{platform}'; allowed: {sorted(PLATFORM_SET)}"
            )
        if not isinstance(cfg, dict):
            raise ResourceConstraintValidationError(
                f"Platform config for '{platform}' must be an object"
            )
        unknown_p = set(cfg.keys()) - allowed_platform_keys
        if unknown_p:
            raise ResourceConstraintValidationError(
                f"Unknown keys for platform '{platform}': {sorted(unknown_p)}"
            )
        if "soft_target_min" not in cfg or "hard_max" not in cfg:
            raise ResourceConstraintValidationError(
                f"Platform '{platform}' requires both soft_target_min and hard_max"
            )
        soft_min = cfg["soft_target_min"]
        hard_max = cfg["hard_max"]
        if not _is_int(soft_min) or soft_min < 0:
            raise ResourceConstraintValidationError(
                f"Platform '{platform}' soft_target_min must be an integer >= 0"
            )
        if not _is_int(hard_max) or hard_max < 0:
            raise ResourceConstraintValidationError(
                f"Platform '{platform}' hard_max must be an integer >= 0"
            )
        if soft_min > hard_max:
            raise ResourceConstraintValidationError(
                f"Platform '{platform}' violates soft_target_min ({soft_min}) <= hard_max ({hard_max})"
            )
        if "min_interval_hours" in cfg:
            mih = cfg["min_interval_hours"]
            if isinstance(mih, bool) or not isinstance(mih, (int, float)) or mih < 0:
                raise ResourceConstraintValidationError(
                    f"Platform '{platform}' min_interval_hours must be a number >= 0"
                )
        if "enabled" in cfg and not isinstance(cfg["enabled"], bool):
            raise ResourceConstraintValidationError(
                f"Platform '{platform}' enabled must be a boolean"
            )

    return copy.deepcopy(payload)


def resolve_resource_constraints(
    payload: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Resolve resource_constraints with explicit, safe degradation when missing.

    Degradation policy:
    - If payload is None or empty: return DEFAULT_RESOURCE_CONSTRAINTS with degraded=True.
    - If payload is provided: validate strictly (invalid payloads still raise),
      and fill any omitted platform with conservative DEFAULT_PLATFORM_CONSTRAINT
      (soft_target_min=0, hard_max=1) while recording degraded_platforms.
    """
    if payload is None or payload == {}:
        resolved = copy.deepcopy(DEFAULT_RESOURCE_CONSTRAINTS)
        return {
            "constraints": resolved,
            "degraded": True,
            "degraded_reason": "missing_config_fallback_to_defaults",
            "degraded_platforms": list(PLATFORMS),
        }

    validated = validate_resource_constraints(payload)
    degraded_platforms: List[str] = []
    for platform in PLATFORMS:
        if platform not in validated["platforms"]:
            validated["platforms"][platform] = copy.deepcopy(DEFAULT_PLATFORM_CONSTRAINT)
            degraded_platforms.append(platform)

    if "global_daily_max" not in validated:
        validated["global_daily_max"] = DEFAULT_RESOURCE_CONSTRAINTS["global_daily_max"]
    if "allow_zero_publish" not in validated:
        validated["allow_zero_publish"] = True

    return {
        "constraints": validated,
        "degraded": bool(degraded_platforms),
        "degraded_reason": "partial_platform_fallback" if degraded_platforms else None,
        "degraded_platforms": degraded_platforms,
    }
