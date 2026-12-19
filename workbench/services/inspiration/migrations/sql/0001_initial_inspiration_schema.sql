-- Leo Studio Inspiration Hub - Migration 0001 (I1: Read-only Asset Layer)
-- Scope: 5 core tables (inspiration_scan_runs, inspiration_assets,
--        inspiration_asset_aliases, inspiration_asset_contents,
--        inspiration_conversion_events) + indexes + append-only triggers.
-- (schema_migrations is bootstrapped by MigrationRunner.)
-- Execution mode: atomic (transactional DDL in SQLite)
--
-- Key invariants incorporated from I1 design review:
-- 1. Empty files / empty semantic skeletons do NOT collide on global SHA-256:
--    - Non-empty assets (is_empty_content = 0): UNIQUE(file_sha256)
--    - Empty assets     (is_empty_content = 1): UNIQUE(rel_path)
-- 2. File content edits create a NEW asset version linked via supersedes_asset_id;
--    old asset hash, extracted content, and review state are never overwritten.
-- 3. Asset presence (is_file_present) is derived from ALL aliases:
--    primary path missing with an active alias keeps is_file_present = 1.
-- 4. Raw files in inbox/ are strictly read-only.

-- ============================================================================
-- 1. inspiration_scan_runs (Scan batch audit ledger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_scan_runs (
    scan_run_id TEXT PRIMARY KEY,
    root_dir TEXT NOT NULL,
    trigger_source TEXT NOT NULL CHECK(trigger_source IN ('manual_api', 'cli', 'daemon_poll', 'test')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('running', 'succeeded', 'partial', 'failed')),
    scanned_files INTEGER NOT NULL DEFAULT 0 CHECK(scanned_files >= 0),
    new_assets INTEGER NOT NULL DEFAULT 0 CHECK(new_assets >= 0),
    new_versions INTEGER NOT NULL DEFAULT 0 CHECK(new_versions >= 0),
    duplicate_files INTEGER NOT NULL DEFAULT 0 CHECK(duplicate_files >= 0),
    skipped_empty INTEGER NOT NULL DEFAULT 0 CHECK(skipped_empty >= 0),
    skipped_files INTEGER NOT NULL DEFAULT 0 CHECK(skipped_files >= 0),
    missing_marked INTEGER NOT NULL DEFAULT 0 CHECK(missing_marked >= 0),
    restored_count INTEGER NOT NULL DEFAULT 0 CHECK(restored_count >= 0),
    error_count INTEGER NOT NULL DEFAULT 0 CHECK(error_count >= 0),
    error_summary TEXT
);

CREATE INDEX IF NOT EXISTS idx_insp_scan_runs_started
    ON inspiration_scan_runs(started_at DESC);

-- ============================================================================
-- 2. inspiration_assets (Immutable-origin raw asset registry)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_assets (
    asset_id TEXT PRIMARY KEY,
    rel_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_ext TEXT NOT NULL,
    file_type TEXT NOT NULL CHECK(file_type IN (
        'markdown', 'text', 'image', 'pdf', 'docx', 'html', 'json', 'video', 'url_bookmark', 'other'
    )),
    detected_mime TEXT,
    mime_verified INTEGER NOT NULL DEFAULT 0 CHECK(mime_verified IN (0, 1)),
    source_type TEXT NOT NULL DEFAULT 'inbox_file' CHECK(source_type IN (
        'inbox_file', 'other_agent', 'screenshot', 'web_clip', 'personal_note', 'video_case', 'manual_upload'
    )),
    file_sha256 TEXT NOT NULL CHECK(length(file_sha256) = 64),
    file_size_bytes INTEGER NOT NULL CHECK(file_size_bytes >= 0),
    file_mtime_ns INTEGER NOT NULL CHECK(file_mtime_ns >= 0),
    is_empty_content INTEGER NOT NULL DEFAULT 0 CHECK(is_empty_content IN (0, 1)),
    empty_reason TEXT,
    is_file_present INTEGER NOT NULL DEFAULT 1 CHECK(is_file_present IN (0, 1)),
    -- Version chain (content changes create a new asset row, never overwrite old)
    source_alias_rel_path TEXT,
    supersedes_asset_id TEXT REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    version_num INTEGER NOT NULL DEFAULT 1 CHECK(version_num >= 1),
    -- Classification & summary (I1 fills baseline title/category; I2 adds AI)
    primary_category TEXT NOT NULL DEFAULT 'unclassified' CHECK(primary_category IN (
        'unclassified', 'market_signal', 'content_topic', 'workflow_method',
        'growth_strategy', 'prompt_asset', 'production_pack', 'agent_collab',
        'visual_reference', 'methodology', 'other'
    )),
    title TEXT NOT NULL,
    summary TEXT,
    quality_score REAL CHECK(quality_score IS NULL OR (quality_score >= 0.0 AND quality_score <= 1.0)),
    -- Orthogonal two-axis state machine
    ingest_status TEXT NOT NULL DEFAULT 'discovered' CHECK(ingest_status IN (
        'discovered', 'extracted', 'analyzing', 'analyzed', 'failed', 'skipped_empty'
    )),
    review_status TEXT NOT NULL DEFAULT 'pending_review' CHECK(review_status IN (
        'unready', 'pending_review', 'adopted', 'deferred', 'rejected', 'archived'
    )),
    retry_count INTEGER NOT NULL DEFAULT 0 CHECK(retry_count >= 0),
    last_error TEXT,
    first_seen_scan_id TEXT REFERENCES inspiration_scan_runs(scan_run_id) ON DELETE RESTRICT,
    last_seen_scan_id TEXT REFERENCES inspiration_scan_runs(scan_run_id) ON DELETE RESTRICT,
    latest_run_id TEXT,
    collected_at TEXT NOT NULL,
    analyzed_at TEXT,
    reviewed_at TEXT,
    reviewed_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Non-empty files deduplicate by content SHA-256
CREATE UNIQUE INDEX IF NOT EXISTS uq_insp_assets_nonempty_sha256
    ON inspiration_assets(file_sha256)
    WHERE is_empty_content = 0;

-- Empty files / empty semantic skeletons register independently by rel_path
CREATE UNIQUE INDEX IF NOT EXISTS uq_insp_assets_empty_rel_path
    ON inspiration_assets(rel_path)
    WHERE is_empty_content = 1;

CREATE INDEX IF NOT EXISTS idx_insp_assets_status
    ON inspiration_assets(ingest_status, review_status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_insp_assets_category
    ON inspiration_assets(primary_category, review_status);

CREATE INDEX IF NOT EXISTS idx_insp_assets_rel_path
    ON inspiration_assets(rel_path);

CREATE INDEX IF NOT EXISTS idx_insp_assets_supersedes
    ON inspiration_assets(supersedes_asset_id)
    WHERE supersedes_asset_id IS NOT NULL;

-- ============================================================================
-- 3. inspiration_asset_aliases (Multi-path tracking for dedup & presence)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_asset_aliases (
    alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    rel_path TEXT NOT NULL UNIQUE,
    file_sha256 TEXT NOT NULL CHECK(length(file_sha256) = 64),
    file_size_bytes INTEGER NOT NULL CHECK(file_size_bytes >= 0),
    file_mtime_ns INTEGER NOT NULL CHECK(file_mtime_ns >= 0),
    is_primary INTEGER NOT NULL DEFAULT 0 CHECK(is_primary IN (0, 1)),
    is_present INTEGER NOT NULL DEFAULT 1 CHECK(is_present IN (0, 1)),
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_insp_aliases_asset
    ON inspiration_asset_aliases(asset_id, is_present DESC, is_primary DESC);

-- ============================================================================
-- 4. inspiration_asset_contents (Extracted text & metadata snapshots)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_asset_contents (
    content_id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    file_sha256 TEXT NOT NULL CHECK(length(file_sha256) = 64),
    extractor_name TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    extracted_text TEXT NOT NULL,
    char_count INTEGER NOT NULL CHECK(char_count >= 0),
    metadata_json TEXT,
    extracted_at TEXT NOT NULL,
    UNIQUE(asset_id, file_sha256, extractor_name, extractor_version)
);

CREATE INDEX IF NOT EXISTS idx_insp_contents_asset
    ON inspiration_asset_contents(asset_id, extracted_at DESC);

-- ============================================================================
-- 5. inspiration_conversion_events (Append-only immutable audit log)
-- ============================================================================
CREATE TABLE IF NOT EXISTS inspiration_conversion_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    insight_id TEXT,
    event_type TEXT NOT NULL CHECK(event_type IN (
        'asset_discovered',
        'asset_version_created',
        'asset_duplicate_linked',
        'asset_skipped_empty',
        'asset_file_missing',
        'asset_file_restored',
        'asset_primary_switched',
        'content_extracted',
        'extraction_failed',
        'analysis_started',
        'analysis_succeeded',
        'analysis_failed',
        'insight_revised',
        'review_adopted',
        'review_deferred',
        'review_rejected',
        'review_archived',
        'conversion_requested',
        'conversion_succeeded',
        'conversion_failed'
    )),
    target_type TEXT,
    target_entity_id TEXT,
    idempotency_key TEXT UNIQUE,
    actor TEXT NOT NULL CHECK(length(trim(actor)) > 0),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_insp_events_asset_time
    ON inspiration_conversion_events(asset_id, created_at DESC);

CREATE TRIGGER IF NOT EXISTS trg_insp_events_no_update
BEFORE UPDATE ON inspiration_conversion_events
BEGIN
    SELECT RAISE(ABORT, 'inspiration_conversion_events is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_insp_events_no_delete
BEFORE DELETE ON inspiration_conversion_events
BEGIN
    SELECT RAISE(ABORT, 'inspiration_conversion_events is append-only: DELETE is forbidden');
END;
