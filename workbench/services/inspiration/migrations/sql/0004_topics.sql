-- Leo Studio S1.4.5: Candidate Topic (候选选题) review layer + video task topic traceability
-- Bridges the gap between AI insights (growth_opportunity) and video production tasks,
-- with an explicit human-review state machine (pending_review -> adopted / rejected).
-- Invariants:
--   * UNIQUE(insight_id) -> one insight converts to at most one topic (idempotent).
--   * Topic fields are snapshotted from insight on first conversion, then become
--     independently human-editable; later AI imports must NOT overwrite them.
--   * AI's expected_value is an opinion, never treated as actual operational results.
-- Execution mode: atomic (transactional DDL in SQLite)

CREATE TABLE IF NOT EXISTS inspiration_topics (
    topic_id TEXT PRIMARY KEY,
    insight_id TEXT NOT NULL UNIQUE REFERENCES inspiration_insights(insight_id) ON DELETE RESTRICT,
    asset_id TEXT NOT NULL REFERENCES inspiration_assets(asset_id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    summary TEXT,
    target_platform TEXT,
    target_audience TEXT,
    angle TEXT,
    expected_value TEXT,
    rationale TEXT,
    evidence TEXT,
    agent_provider TEXT,
    agent_model TEXT,
    review_status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK(review_status IN ('pending_review', 'adopted', 'rejected')),
    reviewed_by TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_insp_topics_review
    ON inspiration_topics(review_status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_insp_topics_asset
    ON inspiration_topics(asset_id);

-- Minimal extension: video_production_tasks gains topic_id for end-to-end traceability.
-- Kept as a plain nullable TEXT column (no FK) for SQLite ALTER TABLE portability;
-- referential integrity is enforced at the application layer.
ALTER TABLE video_production_tasks ADD COLUMN topic_id TEXT;

CREATE INDEX IF NOT EXISTS idx_vpt_topic
    ON video_production_tasks(topic_id);
