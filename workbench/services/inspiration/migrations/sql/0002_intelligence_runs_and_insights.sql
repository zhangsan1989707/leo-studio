-- Leo Studio Inspiration Hub - Migration 0002 (I2 Lean: Business-Value AI Analysis)
-- Scope: 2 incremental tables (inspiration_analysis_runs, inspiration_insights)
-- Does NOT alter any I1 table definitions, raw assets, or Growth OS database.
-- Execution mode: atomic (transactional DDL in SQLite)

-- ============================================================================
-- 1. inspiration_analysis_runs (Immutable log of every AI / Mock analysis run)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_analysis_runs (
    run_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    file_sha256 TEXT NOT NULL CHECK(length(file_sha256) = 64),
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_tier TEXT,                                        -- flash | pro | offline_rule | custom
    is_mock INTEGER NOT NULL DEFAULT 0 CHECK(is_mock IN (0, 1)),
    prompt_version TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'failed', 'invalid_schema')),
    value_verdict TEXT CHECK(value_verdict IS NULL OR value_verdict IN (
        'WORTH_PRODUCING', 'REFERENCE_ONLY', 'LOW_VALUE'
    )),
    value_score REAL CHECK(value_score IS NULL OR (value_score >= 0.0 AND value_score <= 1.0)),
    action_recommendation TEXT CHECK(action_recommendation IS NULL OR action_recommendation IN (
        'produce_now', 'adapt_later', 'archive_reference'
    )),
    raw_output_json TEXT,
    parsed_json TEXT,
    latency_ms INTEGER NOT NULL DEFAULT 0 CHECK(latency_ms >= 0),
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_insp_runs_asset_time
    ON inspiration_analysis_runs(asset_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_insp_runs_verdict
    ON inspiration_analysis_runs(value_verdict, action_recommendation, status);

-- ============================================================================
-- 2. inspiration_insights (Actionable topics, viral angles, prompts, workflows)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_insights (
    insight_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    run_id TEXT REFERENCES inspiration_analysis_runs(run_id) ON DELETE RESTRICT,
    origin_type TEXT NOT NULL CHECK(origin_type IN (
        'ai_extracted', 'mock_rule', 'human_revised', 'human_created'
    )),
    supersedes_insight_id TEXT REFERENCES inspiration_insights(insight_id) ON DELETE RESTRICT,
    insight_kind TEXT NOT NULL CHECK(insight_kind IN (
        'growth_opportunity', 'viral_angle', 'prompt', 'methodology', 'workflow'
    )),
    target_platform TEXT,                                   -- wechat_mp | wechat_channels | douyin | novel | workflow | general
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    payload_json TEXT,
    action_priority TEXT NOT NULL DEFAULT 'normal' CHECK(action_priority IN ('high', 'normal', 'low')),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'superseded', 'dismissed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_insp_insights_asset_active
    ON inspiration_insights(asset_id, status, insight_kind);

CREATE INDEX IF NOT EXISTS idx_insp_insights_platform
    ON inspiration_insights(target_platform, action_priority, status);
