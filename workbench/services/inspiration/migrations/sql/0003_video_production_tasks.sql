-- Leo Studio S1.4.1: Video Production MVP Task & Delivery Management
-- Stored in isolated data/inspiration/inspiration.sqlite3 (zero impact on data/growth.sqlite3).
-- Key invariant: Strictly separates 4 status axes:
--   production_status | technical_qc_status | content_quality_status | publishing_status
-- Execution mode: atomic (transactional DDL in SQLite)

CREATE TABLE IF NOT EXISTS video_production_tasks (
    task_id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    engine_type TEXT NOT NULL DEFAULT 'cinematic_v3'
        CHECK(engine_type IN ('cinematic_v3', 'remotion', 'docu', 'custom_script')),
    target_platform TEXT NOT NULL DEFAULT 'wechat_channels'
        CHECK(target_platform IN ('wechat_channels', 'douyin', 'wechat_mp', 'all')),
    -- Source traceability
    source_type TEXT NOT NULL DEFAULT 'manual'
        CHECK(source_type IN ('inspiration_asset', 'article', 'episode', 'manual')),
    source_ref_id TEXT,
    source_article_slug TEXT,
    script_rel_path TEXT,
    config_json TEXT NOT NULL DEFAULT '{}',
    -- Four strictly separated status axes
    production_status TEXT NOT NULL DEFAULT 'queued'
        CHECK(production_status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
    technical_qc_status TEXT NOT NULL DEFAULT 'pending'
        CHECK(technical_qc_status IN ('pending', 'passed', 'warning', 'failed')),
    content_quality_status TEXT NOT NULL DEFAULT 'unreviewed'
        CHECK(content_quality_status IN ('unreviewed', 'needs_optimization', 'acceptable', 'flagship')),
    publishing_status TEXT NOT NULL DEFAULT 'unpublished'
        CHECK(publishing_status IN ('unpublished', 'scheduled', 'published', 'archived')),
    content_quality_notes TEXT,
    latest_run_id TEXT,
    latest_delivery_dir TEXT,
    run_count INTEGER NOT NULL DEFAULT 0 CHECK(run_count >= 0),
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_vpt_statuses
    ON video_production_tasks(production_status, technical_qc_status, content_quality_status);

CREATE INDEX IF NOT EXISTS idx_vpt_source
    ON video_production_tasks(source_type, source_ref_id);

CREATE TABLE IF NOT EXISTS video_production_runs (
    run_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES video_production_tasks(task_id) ON DELETE RESTRICT,
    attempt_num INTEGER NOT NULL CHECK(attempt_num >= 1),
    trigger_mode TEXT NOT NULL DEFAULT 'render'
        CHECK(trigger_mode IN ('render', 'archive_existing', 'qc_only')),
    production_status TEXT NOT NULL
        CHECK(production_status IN ('running', 'completed', 'failed', 'cancelled')),
    technical_qc_status TEXT NOT NULL DEFAULT 'pending'
        CHECK(technical_qc_status IN ('pending', 'passed', 'warning', 'failed')),
    delivery_dir TEXT NOT NULL,
    command_json TEXT,
    exit_code INTEGER,
    error_summary TEXT,
    qc_report_json TEXT,
    manifest_json TEXT,
    log_tail TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(task_id, attempt_num)
);

CREATE INDEX IF NOT EXISTS idx_vpr_task_attempt
    ON video_production_runs(task_id, attempt_num DESC);
