-- Leo Studio Inspiration Hub - Migration 0005 (Topic Evaluations & Audit Revisions)
-- Scope: 2 incremental tables (topic_evaluations, topic_evaluation_revisions)
--        for lightweight EventHub topic evaluation & legacy IdeasPool archival.
-- Does NOT alter any existing Inspiration Hub tables or Growth OS database.
-- Execution mode: atomic (transactional DDL in SQLite)

-- ============================================================================
-- 1. topic_evaluations (Unified topic evaluation ledger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS topic_evaluations (
    evaluation_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL CHECK(source_type IN (
        'event_hub', 'manual', 'legacy_ideas_md', 'inspiration_topic'
    )),
    source_id TEXT NOT NULL,
    topic_id TEXT REFERENCES inspiration_topics(topic_id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    summary TEXT,
    source_platform TEXT,
    source_url TEXT,
    heat_text TEXT,
    -- Account dimension (evaluation is account- and platform-relative, not raw heat)
    account_positioning TEXT NOT NULL DEFAULT 'route_a_personal_geek',
    content_track TEXT NOT NULL DEFAULT 'ai_tools_practice',
    target_platform TEXT NOT NULL DEFAULT 'wechat_channels',
    -- Scoring snapshots: AI/rule baseline vs human-adjusted final score
    -- Both may be NULL when all dimensions are unknown or for legacy 4-dim archives
    ai_score REAL CHECK(ai_score IS NULL OR (ai_score >= 0.0 AND ai_score <= 100.0)),
    final_score REAL CHECK(final_score IS NULL OR (final_score >= 0.0 AND final_score <= 100.0)),
    score_breakdown_json TEXT,
    ai_breakdown_json TEXT,
    score_evidence_json TEXT,
    coverage_ratio REAL NOT NULL DEFAULT 0.0 CHECK(coverage_ratio >= 0.0 AND coverage_ratio <= 1.0),
    known_dim_count INTEGER NOT NULL DEFAULT 0 CHECK(known_dim_count >= 0 AND known_dim_count <= 6),
    confidence_level TEXT NOT NULL DEFAULT 'low' CHECK(confidence_level IN ('high', 'medium', 'low')),
    score_version TEXT NOT NULL DEFAULT 'v2_6dim_known_unknown',
    -- Evaluation workflow state machine
    evaluation_status TEXT NOT NULL DEFAULT 'pending' CHECK(evaluation_status IN (
        'pending', 'pending_review', 'approved', 'promoted', 'discarded', 'archived'
    )),
    -- Provenance, angles, human overrides & legacy 4-dim archival preservation
    recommended_angles_json TEXT,
    reviewer_adjustments_json TEXT,
    reviewer_note TEXT,
    agent_provider TEXT,
    agent_model TEXT,
    legacy_score_card_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(source_type, source_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_eval_status_score
    ON topic_evaluations(evaluation_status, final_score DESC, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_topic_eval_source
    ON topic_evaluations(source_type, source_id);

CREATE INDEX IF NOT EXISTS idx_topic_eval_topic_id
    ON topic_evaluations(topic_id)
    WHERE topic_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_topic_eval_account
    ON topic_evaluations(account_positioning, target_platform, evaluation_status);

-- ============================================================================
-- 2. topic_evaluation_revisions (Append-only immutable scoring audit history)
-- ============================================================================
CREATE TABLE IF NOT EXISTS topic_evaluation_revisions (
    revision_id TEXT PRIMARY KEY,
    evaluation_id TEXT NOT NULL REFERENCES topic_evaluations(evaluation_id) ON DELETE RESTRICT,
    revision_type TEXT NOT NULL CHECK(revision_type IN (
        'rule_eval', 'external_agent_import', 'human_adjust', 'status_change', 'legacy_archive', 'promoted'
    )),
    actor TEXT NOT NULL CHECK(length(trim(actor)) > 0),
    provider TEXT,
    model_name TEXT,
    score_version TEXT NOT NULL,
    score_value REAL,
    coverage_ratio REAL,
    confidence_level TEXT,
    breakdown_json TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_topic_eval_rev_eval_time
    ON topic_evaluation_revisions(evaluation_id, created_at DESC);

CREATE TRIGGER IF NOT EXISTS trg_topic_eval_rev_no_update
BEFORE UPDATE ON topic_evaluation_revisions
BEGIN
    SELECT RAISE(ABORT, 'topic_evaluation_revisions is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_topic_eval_rev_no_delete
BEFORE DELETE ON topic_evaluation_revisions
BEGIN
    SELECT RAISE(ABORT, 'topic_evaluation_revisions is append-only: DELETE is forbidden');
END;
