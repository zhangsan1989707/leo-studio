-- Leo Studio 2.0 Growth Data Warehouse - Migration 0001
-- Covers 19 core tables + 2 V2.1 supplemental tables (decision_input_snapshots, content_platform_targets)
-- Execution mode: atomic (transactional DDL in SQLite)

-- ============================================================================
-- 1. schema_migrations (Core Table #1)
-- ============================================================================
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL CHECK(length(checksum_sha256) = 64),
    execution_mode TEXT NOT NULL CHECK(execution_mode IN ('atomic', 'batch-resume')),
    status TEXT NOT NULL CHECK(status IN ('applied', 'failed', 'in_progress')),
    applied_at TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0 CHECK(duration_ms >= 0),
    notes TEXT
);

-- ============================================================================
-- 2. ingestion_batches (Core Table #2)
-- Accounting invariant: total_count = inserted_count + skipped_count + failed_count
-- ============================================================================
CREATE TABLE IF NOT EXISTS ingestion_batches (
    batch_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    platform TEXT CHECK(platform IS NULL OR platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'partial', 'failed', 'rolled_back')),
    total_count INTEGER NOT NULL DEFAULT 0 CHECK(total_count >= 0),
    inserted_count INTEGER NOT NULL DEFAULT 0 CHECK(inserted_count >= 0),
    skipped_count INTEGER NOT NULL DEFAULT 0 CHECK(skipped_count >= 0),
    failed_count INTEGER NOT NULL DEFAULT 0 CHECK(failed_count >= 0),
    source_cursor TEXT,
    error_summary TEXT,
    CHECK(total_count = inserted_count + skipped_count + failed_count)
);

CREATE INDEX IF NOT EXISTS idx_ingestion_batches_source_time
    ON ingestion_batches(source_name, started_at DESC);

-- ============================================================================
-- 12. tracks (Core Table #12 - defined before contents/sub_topics for FK)
-- ============================================================================
CREATE TABLE IF NOT EXISTS tracks (
    track_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    lifecycle_stage TEXT NOT NULL DEFAULT 'discovery'
        CHECK(lifecycle_stage IN ('discovery', 'testing', 'scaling', 'mature', 'paused', 'deprecated')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- ============================================================================
-- 15. sub_topics (Core Table #15)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sub_topics (
    sub_topic_id TEXT PRIMARY KEY,
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK(status IN ('active', 'saturated', 'paused', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(track_id, name)
);

-- ============================================================================
-- 3. contents (Core Table #3 - Local content assets)
-- ============================================================================
CREATE TABLE IF NOT EXISTS contents (
    content_id TEXT PRIMARY KEY,
    local_slug TEXT UNIQUE,
    title TEXT NOT NULL,
    asset_type TEXT NOT NULL CHECK(asset_type IN ('short_video', 'long_video', 'article', 'image_post')),
    length_bucket TEXT NOT NULL CHECK(length_bucket IN ('short', 'medium', 'long', 'unknown')),
    track_id TEXT REFERENCES tracks(track_id) ON DELETE SET NULL,
    sub_topic_id TEXT REFERENCES sub_topics(sub_topic_id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('idea', 'draft', 'ready', 'published', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    metadata_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_contents_track_status
    ON contents(track_id, status);

-- ============================================================================
-- 4. content_publications (Core Table #4 - Online platform publications)
-- Decoupled from local contents; content_id is nullable for unmatched online items.
-- ============================================================================
CREATE TABLE IF NOT EXISTS content_publications (
    pub_id TEXT PRIMARY KEY,
    content_id TEXT REFERENCES contents(content_id) ON DELETE SET NULL,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    platform_item_id TEXT NOT NULL,
    title TEXT NOT NULL,
    asset_type TEXT NOT NULL CHECK(asset_type IN ('short_video', 'long_video', 'article', 'image_post')),
    length_bucket TEXT NOT NULL CHECK(length_bucket IN ('short', 'medium', 'long', 'unknown')),
    published_at TEXT NOT NULL,
    publish_status TEXT NOT NULL DEFAULT 'published'
        CHECK(publish_status IN ('published', 'deleted', 'hidden', 'unknown')),
    match_confidence TEXT NOT NULL DEFAULT 'unmatched'
        CHECK(match_confidence IN ('exact', 'verified_manual', 'unmatched', 'disputed')),
    ingestion_batch_id TEXT REFERENCES ingestion_batches(batch_id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(platform, platform_item_id)
);

CREATE INDEX IF NOT EXISTS idx_content_publications_platform_time
    ON content_publications(platform, published_at DESC);

CREATE INDEX IF NOT EXISTS idx_content_publications_content_id
    ON content_publications(content_id);

-- ============================================================================
-- 5. publication_metrics_snapshots (Core Table #5)
-- Idempotency key: UNIQUE(pub_id, obs_window, source_record_key)
-- All metric columns default to NULL (never DEFAULT 0) to distinguish NULL vs real 0.
-- ============================================================================
CREATE TABLE IF NOT EXISTS publication_metrics_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    pub_id TEXT NOT NULL REFERENCES content_publications(pub_id) ON DELETE RESTRICT,
    obs_window TEXT NOT NULL CHECK(obs_window IN ('t_6h', 't_24h', 't_72h', 't_7d', 't_14d', 't_30d', 'latest')),
    source_record_key TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    ingestion_batch_id TEXT NOT NULL REFERENCES ingestion_batches(batch_id) ON DELETE RESTRICT,
    views INTEGER CHECK(views IS NULL OR views >= 0),
    reads INTEGER CHECK(reads IS NULL OR reads >= 0),
    likes INTEGER CHECK(likes IS NULL OR likes >= 0),
    comments INTEGER CHECK(comments IS NULL OR comments >= 0),
    shares INTEGER CHECK(shares IS NULL OR shares >= 0),
    favorites INTEGER CHECK(favorites IS NULL OR favorites >= 0),
    new_followers INTEGER CHECK(new_followers IS NULL OR new_followers >= 0),
    net_followers INTEGER,
    completion_rate REAL CHECK(completion_rate IS NULL OR (completion_rate >= 0.0 AND completion_rate <= 1.0)),
    avg_watch_sec REAL CHECK(avg_watch_sec IS NULL OR avg_watch_sec >= 0.0),
    ctr REAL CHECK(ctr IS NULL OR (ctr >= 0.0 AND ctr <= 1.0)),
    raw_payload_json TEXT,
    UNIQUE(pub_id, obs_window, source_record_key)
);

CREATE INDEX IF NOT EXISTS idx_pub_metrics_pub_window_time
    ON publication_metrics_snapshots(pub_id, obs_window, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_pub_metrics_batch
    ON publication_metrics_snapshots(ingestion_batch_id);

-- ============================================================================
-- 6. account_daily_snapshots (Core Table #6)
-- ============================================================================
CREATE TABLE IF NOT EXISTS account_daily_snapshots (
    account_snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    snapshot_date TEXT NOT NULL,
    total_followers INTEGER CHECK(total_followers IS NULL OR total_followers >= 0),
    new_followers INTEGER CHECK(new_followers IS NULL OR new_followers >= 0),
    unfollows INTEGER CHECK(unfollows IS NULL OR unfollows >= 0),
    net_followers INTEGER,
    total_views INTEGER CHECK(total_views IS NULL OR total_views >= 0),
    total_reads INTEGER CHECK(total_reads IS NULL OR total_reads >= 0),
    published_count INTEGER CHECK(published_count IS NULL OR published_count >= 0),
    ingestion_batch_id TEXT NOT NULL REFERENCES ingestion_batches(batch_id) ON DELETE RESTRICT,
    captured_at TEXT NOT NULL,
    UNIQUE(platform, snapshot_date)
);

-- ============================================================================
-- 7. platform_baselines (Core Table #7)
-- Exact 5-dimension lookup: (platform, asset_type, length_bucket, obs_window, time_window_days)
-- ============================================================================
CREATE TABLE IF NOT EXISTS platform_baselines (
    baseline_id TEXT PRIMARY KEY,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    asset_type TEXT NOT NULL CHECK(asset_type IN ('short_video', 'long_video', 'article', 'image_post')),
    length_bucket TEXT NOT NULL CHECK(length_bucket IN ('short', 'medium', 'long', 'unknown')),
    obs_window TEXT NOT NULL CHECK(obs_window IN ('t_6h', 't_24h', 't_72h', 't_7d', 't_14d', 't_30d', 'latest')),
    time_window_days INTEGER NOT NULL CHECK(time_window_days > 0),
    as_of_date TEXT NOT NULL,
    sample_size INTEGER NOT NULL CHECK(sample_size >= 0),
    p50_primary_metric REAL,
    p75_primary_metric REAL,
    p90_primary_metric REAL,
    p50_new_followers REAL,
    mean_completion_rate REAL CHECK(mean_completion_rate IS NULL OR (mean_completion_rate >= 0.0 AND mean_completion_rate <= 1.0)),
    computed_at TEXT NOT NULL,
    UNIQUE(platform, asset_type, length_bucket, obs_window, time_window_days, as_of_date)
);

CREATE INDEX IF NOT EXISTS idx_platform_baselines_5dim
    ON platform_baselines(platform, asset_type, length_bucket, obs_window, time_window_days, as_of_date DESC);

-- ============================================================================
-- 8. market_signals (Core Table #8)
-- ============================================================================
CREATE TABLE IF NOT EXISTS market_signals (
    signal_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT,
    platform_hint TEXT CHECK(platform_hint IS NULL OR platform_hint IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    title TEXT NOT NULL,
    summary TEXT,
    signal_strength REAL CHECK(signal_strength IS NULL OR (signal_strength >= 0.0 AND signal_strength <= 1.0)),
    quality_score REAL CHECK(quality_score IS NULL OR (quality_score >= 0.0 AND quality_score <= 1.0)),
    dedup_hash TEXT NOT NULL UNIQUE,
    observed_at TEXT NOT NULL,
    ingestion_batch_id TEXT REFERENCES ingestion_batches(batch_id) ON DELETE RESTRICT,
    raw_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_market_signals_observed
    ON market_signals(observed_at DESC);

-- ============================================================================
-- 9. user_needs (Core Table #9)
-- ============================================================================
CREATE TABLE IF NOT EXISTS user_needs (
    need_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    pain_level REAL CHECK(pain_level IS NULL OR (pain_level >= 0.0 AND pain_level <= 1.0)),
    intent_type TEXT NOT NULL CHECK(intent_type IN ('solve_problem', 'learn_skill', 'curiosity', 'emotion', 'decision', 'other')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK(status IN ('active', 'validated', 'declining', 'archived')),
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

-- ============================================================================
-- 10. user_need_signals (Core Table #10)
-- ============================================================================
CREATE TABLE IF NOT EXISTS user_need_signals (
    need_id TEXT NOT NULL REFERENCES user_needs(need_id) ON DELETE RESTRICT,
    signal_id TEXT NOT NULL REFERENCES market_signals(signal_id) ON DELETE RESTRICT,
    relevance_score REAL NOT NULL DEFAULT 1.0 CHECK(relevance_score >= 0.0 AND relevance_score <= 1.0),
    linked_at TEXT NOT NULL,
    PRIMARY KEY(need_id, signal_id)
);

-- ============================================================================
-- 11. content_opportunities (Core Table #11)
-- ============================================================================
CREATE TABLE IF NOT EXISTS content_opportunities (
    opportunity_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    need_id TEXT REFERENCES user_needs(need_id) ON DELETE SET NULL,
    target_platform TEXT CHECK(target_platform IS NULL OR target_platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    angle_summary TEXT,
    demand_score REAL CHECK(demand_score IS NULL OR (demand_score >= 0.0 AND demand_score <= 100.0)),
    competition_score REAL CHECK(competition_score IS NULL OR (competition_score >= 0.0 AND competition_score <= 100.0)),
    overall_score REAL CHECK(overall_score IS NULL OR (overall_score >= 0.0 AND overall_score <= 100.0)),
    status TEXT NOT NULL DEFAULT 'candidate'
        CHECK(status IN ('candidate', 'approved', 'in_production', 'published', 'expired', 'rejected')),
    expires_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_content_opportunities_platform_status
    ON content_opportunities(target_platform, status, overall_score DESC);

-- ============================================================================
-- 13. track_opportunities (Core Table #13)
-- ============================================================================
CREATE TABLE IF NOT EXISTS track_opportunities (
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE RESTRICT,
    opportunity_id TEXT NOT NULL REFERENCES content_opportunities(opportunity_id) ON DELETE RESTRICT,
    fit_score REAL CHECK(fit_score IS NULL OR (fit_score >= 0.0 AND fit_score <= 1.0)),
    linked_at TEXT NOT NULL,
    PRIMARY KEY(track_id, opportunity_id)
);

-- ============================================================================
-- 14. track_platform_states (Core Table #14)
-- ============================================================================
CREATE TABLE IF NOT EXISTS track_platform_states (
    track_id TEXT NOT NULL REFERENCES tracks(track_id) ON DELETE RESTRICT,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    state TEXT NOT NULL DEFAULT 'untested'
        CHECK(state IN ('untested', 'exploring', 'promising', 'core', 'fatigued', 'paused')),
    sample_publications INTEGER NOT NULL DEFAULT 0 CHECK(sample_publications >= 0),
    win_rate REAL CHECK(win_rate IS NULL OR (win_rate >= 0.0 AND win_rate <= 1.0)),
    last_evaluated_at TEXT,
    notes TEXT,
    PRIMARY KEY(track_id, platform)
);

-- ============================================================================
-- 16. experiments (Core Table #16)
-- ============================================================================
CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hypothesis TEXT NOT NULL,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    variable_name TEXT NOT NULL,
    control_desc TEXT NOT NULL,
    treatment_desc TEXT NOT NULL,
    primary_metric TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft', 'running', 'completed', 'stopped', 'invalidated')),
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    min_sample_per_arm INTEGER NOT NULL DEFAULT 5 CHECK(min_sample_per_arm > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(end_at > start_at)
);

CREATE INDEX IF NOT EXISTS idx_experiments_platform_status_window
    ON experiments(platform, status, variable_name, start_at, end_at);

-- ============================================================================
-- 17. experiment_assignments (Core Table #17)
-- Independent sample unit = pub_id on a platform.
-- Cross-platform publications of the same content_id have distinct pub_id & platform.
-- Observation snapshots link via obs_snapshot_id and never create duplicate sample rows.
-- ============================================================================
CREATE TABLE IF NOT EXISTS experiment_assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE RESTRICT,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    arm TEXT NOT NULL CHECK(arm IN ('control', 'treatment')),
    content_id TEXT REFERENCES contents(content_id) ON DELETE SET NULL,
    pub_id TEXT REFERENCES content_publications(pub_id) ON DELETE RESTRICT,
    assignment_status TEXT NOT NULL DEFAULT 'enrolled'
        CHECK(assignment_status IN ('enrolled', 'published', 'observed_valid', 'excluded')),
    obs_snapshot_id INTEGER REFERENCES publication_metrics_snapshots(snapshot_id) ON DELETE RESTRICT,
    assigned_at TEXT NOT NULL,
    published_at TEXT,
    observed_at TEXT,
    notes TEXT,
    CHECK(
        (assignment_status != 'published' OR pub_id IS NOT NULL)
        AND (assignment_status != 'observed_valid' OR (pub_id IS NOT NULL AND obs_snapshot_id IS NOT NULL))
    )
);

-- Enforce: same pub_id cannot be counted twice within an experiment on a platform
CREATE UNIQUE INDEX IF NOT EXISTS uq_experiment_assignments_exp_platform_pub
    ON experiment_assignments(experiment_id, platform, pub_id)
    WHERE pub_id IS NOT NULL;

-- Enforce: a given pub_id belongs to a single arm in an experiment
CREATE UNIQUE INDEX IF NOT EXISTS uq_experiment_assignments_exp_pub
    ON experiment_assignments(experiment_id, pub_id)
    WHERE pub_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_experiment_assignments_exp_status
    ON experiment_assignments(experiment_id, assignment_status);

-- ============================================================================
-- 20. decision_input_snapshots (V2.1 Supplemental Table #1)
-- Content-addressed immutable snapshot of exact decision inputs.
-- Canonical JSON: sort_keys=True, separators=(",", ":"), ensure_ascii=False
-- SHA-256 computed over UTF-8 raw bytes of canonical_json.
-- ============================================================================
CREATE TABLE IF NOT EXISTS decision_input_snapshots (
    snapshot_sha256 TEXT PRIMARY KEY CHECK(length(snapshot_sha256) = 64),
    payload_type TEXT NOT NULL,
    canonical_json TEXT NOT NULL,
    byte_size INTEGER NOT NULL CHECK(byte_size >= 0),
    archive_path TEXT,
    created_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_decision_input_snapshots_no_update
BEFORE UPDATE ON decision_input_snapshots
BEGIN
    SELECT RAISE(ABORT, 'decision_input_snapshots is immutable: UPDATE is forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_decision_input_snapshots_no_delete
BEFORE DELETE ON decision_input_snapshots
BEGIN
    SELECT RAISE(ABORT, 'decision_input_snapshots is immutable: DELETE is forbidden');
END;

-- ============================================================================
-- 18. daily_publish_decisions (Core Table #18)
-- Supports dynamic cadence including zero publishing (recommended_count = 0).
-- ============================================================================
CREATE TABLE IF NOT EXISTS daily_publish_decisions (
    decision_id TEXT PRIMARY KEY,
    decision_date TEXT NOT NULL,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    recommended_count INTEGER NOT NULL CHECK(recommended_count >= 0),
    decision_action TEXT NOT NULL CHECK(decision_action IN ('publish', 'hold_zero', 'scale_up', 'scale_down', 'experiment_only')),
    rationale_summary TEXT NOT NULL,
    resource_constraints_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed'
        CHECK(status IN ('proposed', 'approved', 'executed', 'overridden', 'cancelled')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(decision_date, platform)
);

CREATE INDEX IF NOT EXISTS idx_daily_publish_decisions_date_platform
    ON daily_publish_decisions(decision_date DESC, platform);

-- ============================================================================
-- 19. decision_inputs (Core Table #19)
-- Links each publish decision to both source reference IDs and immutable content-addressed snapshots.
-- ============================================================================
CREATE TABLE IF NOT EXISTS decision_inputs (
    decision_input_id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id TEXT NOT NULL REFERENCES daily_publish_decisions(decision_id) ON DELETE RESTRICT,
    input_type TEXT NOT NULL CHECK(input_type IN (
        'ingestion_batch',
        'platform_baseline',
        'market_signal_set',
        'track_state',
        'experiment_state',
        'resource_constraints',
        'config_version',
        'other'
    )),
    input_ref_id TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL REFERENCES decision_input_snapshots(snapshot_sha256) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    UNIQUE(decision_id, input_type, input_ref_id)
);

CREATE INDEX IF NOT EXISTS idx_decision_inputs_decision
    ON decision_inputs(decision_id);

CREATE INDEX IF NOT EXISTS idx_decision_inputs_snapshot
    ON decision_inputs(snapshot_sha256);

-- ============================================================================
-- 21. content_platform_targets (V2.1 Supplemental Table #2)
-- Bridges local contents to per-platform dynamic publish targets and decisions.
-- ============================================================================
CREATE TABLE IF NOT EXISTS content_platform_targets (
    target_id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id TEXT NOT NULL REFERENCES contents(content_id) ON DELETE RESTRICT,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    planned_publish_date TEXT,
    priority_score REAL CHECK(priority_score IS NULL OR (priority_score >= 0.0 AND priority_score <= 100.0)),
    target_status TEXT NOT NULL DEFAULT 'planned'
        CHECK(target_status IN ('planned', 'queued', 'published', 'skipped', 'cancelled')),
    decision_id TEXT REFERENCES daily_publish_decisions(decision_id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(content_id, platform)
);

CREATE INDEX IF NOT EXISTS idx_content_platform_targets_platform_status
    ON content_platform_targets(platform, target_status, planned_publish_date);
