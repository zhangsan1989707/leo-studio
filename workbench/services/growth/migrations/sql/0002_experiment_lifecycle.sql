-- Leo Studio 2.0 Growth Data Warehouse - Migration 0002: Formal Experiment Lifecycle (S1.3.1)
-- Execution mode: atomic (transactional DDL in SQLite)
-- Pre-migration environment requirements (enforced by MigrationRunner before BEGIN IMMEDIATE):
--   1. SQLite >= 3.26.0 (ALTER TABLE RENAME foreign-key rewrite semantics)
--   2. PRAGMA foreign_keys = 1
--   3. PRAGMA legacy_alter_table = 0
--   4. SELECT json_object('probe', 1) == '{"probe":1}'
-- Note: Triggers intentionally avoid CASE ... END; inside trigger bodies to stay
-- compatible with MigrationRunner.split_sql_statements().

-- ============================================================================
-- 1. Rebuild experiments with lifecycle timestamps, metric sets & 0001 backfill flag
--    Historical 0001 rows keep actual_started_at / actual_ended_at / stop_reason
--    as NULL (never fabricated) and carry migrated_from_version = '0001'.
-- ============================================================================
CREATE TABLE experiments_new (
    experiment_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hypothesis TEXT NOT NULL,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    variable_name TEXT NOT NULL,
    control_desc TEXT NOT NULL,
    treatment_desc TEXT NOT NULL,
    primary_metric TEXT NOT NULL,
    secondary_metrics_json TEXT,
    guardrail_metrics_json TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft', 'running', 'completed', 'stopped', 'invalidated')),
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    actual_started_at TEXT,
    actual_ended_at TEXT,
    stop_reason TEXT,
    min_sample_per_arm INTEGER NOT NULL DEFAULT 5 CHECK(min_sample_per_arm > 0),
    migrated_from_version TEXT CHECK(migrated_from_version IS NULL OR migrated_from_version = '0001'),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(end_at > start_at),
    CHECK(
        migrated_from_version = '0001'
        OR (
            (status != 'running' OR actual_started_at IS NOT NULL)
            AND (status NOT IN ('completed', 'stopped', 'invalidated') OR actual_ended_at IS NOT NULL)
            AND (status NOT IN ('stopped', 'invalidated') OR (stop_reason IS NOT NULL AND length(trim(stop_reason)) > 0))
        )
    )
);

INSERT INTO experiments_new (
    experiment_id, name, hypothesis, platform, variable_name,
    control_desc, treatment_desc, primary_metric,
    secondary_metrics_json, guardrail_metrics_json,
    status, start_at, end_at, actual_started_at, actual_ended_at, stop_reason,
    min_sample_per_arm, migrated_from_version, created_at, updated_at
)
SELECT
    experiment_id, name, hypothesis, platform, variable_name,
    control_desc, treatment_desc, primary_metric,
    NULL, NULL,
    status, start_at, end_at, NULL, NULL, NULL,
    min_sample_per_arm, '0001', created_at, updated_at
FROM experiments;

-- ============================================================================
-- 2. Rebuild experiment_assignments with exclusion semantics, content_id RESTRICT
--    and single-enrollment uniqueness per (experiment_id, content_id).
-- ============================================================================
CREATE TABLE experiment_assignments_new (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL REFERENCES experiments_new(experiment_id) ON DELETE RESTRICT,
    platform TEXT NOT NULL CHECK(platform IN ('douyin', 'wechat_channels', 'wechat_mp', 'toutiao')),
    arm TEXT NOT NULL CHECK(arm IN ('control', 'treatment')),
    content_id TEXT REFERENCES contents(content_id) ON DELETE RESTRICT,
    pub_id TEXT REFERENCES content_publications(pub_id) ON DELETE RESTRICT,
    assignment_status TEXT NOT NULL DEFAULT 'enrolled'
        CHECK(assignment_status IN ('enrolled', 'published', 'observed_valid', 'excluded')),
    obs_snapshot_id INTEGER REFERENCES publication_metrics_snapshots(snapshot_id) ON DELETE RESTRICT,
    assigned_at TEXT NOT NULL,
    published_at TEXT,
    observed_at TEXT,
    excluded_at TEXT,
    exclusion_reason TEXT,
    migrated_from_version TEXT CHECK(migrated_from_version IS NULL OR migrated_from_version = '0001'),
    notes TEXT,
    CHECK(
        (assignment_status != 'published' OR pub_id IS NOT NULL)
        AND (assignment_status != 'observed_valid' OR (pub_id IS NOT NULL AND obs_snapshot_id IS NOT NULL))
        AND (
            migrated_from_version = '0001'
            OR (
                assignment_status != 'excluded'
                OR (excluded_at IS NOT NULL AND exclusion_reason IS NOT NULL AND length(trim(exclusion_reason)) > 0)
            )
        )
    )
);

INSERT INTO experiment_assignments_new (
    assignment_id, experiment_id, platform, arm, content_id, pub_id,
    assignment_status, obs_snapshot_id, assigned_at, published_at, observed_at,
    excluded_at, exclusion_reason, migrated_from_version, notes
)
SELECT
    assignment_id, experiment_id, platform, arm, content_id, pub_id,
    assignment_status, obs_snapshot_id, assigned_at, published_at, observed_at,
    NULL, NULL, '0001', notes
FROM experiment_assignments;

DROP TABLE experiment_assignments;
DROP TABLE experiments;

ALTER TABLE experiments_new RENAME TO experiments;
ALTER TABLE experiment_assignments_new RENAME TO experiment_assignments;

-- Restore original 0001 indexes and add content_id re-enrollment guard
CREATE INDEX idx_experiments_platform_status_window
    ON experiments(platform, status, variable_name, start_at, end_at);

CREATE UNIQUE INDEX uq_experiment_assignments_exp_platform_pub
    ON experiment_assignments(experiment_id, platform, pub_id)
    WHERE pub_id IS NOT NULL;

CREATE UNIQUE INDEX uq_experiment_assignments_exp_pub
    ON experiment_assignments(experiment_id, pub_id)
    WHERE pub_id IS NOT NULL;

CREATE UNIQUE INDEX uq_experiment_assignments_exp_content
    ON experiment_assignments(experiment_id, content_id)
    WHERE content_id IS NOT NULL;

CREATE INDEX idx_experiment_assignments_exp_status
    ON experiment_assignments(experiment_id, assignment_status);

-- ============================================================================
-- 3. Lock migrated_from_version after historical backfill (prevent bypass)
-- ============================================================================
CREATE TRIGGER trg_experiments_no_new_migrated_flag
BEFORE INSERT ON experiments
WHEN NEW.migrated_from_version IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'migrated_from_version is reserved for 0001 historical backfill only');
END;

CREATE TRIGGER trg_experiments_immutable_migrated_flag
BEFORE UPDATE ON experiments
WHEN NEW.migrated_from_version IS NOT OLD.migrated_from_version
BEGIN
    SELECT RAISE(ABORT, 'migrated_from_version is immutable after migration');
END;

CREATE TRIGGER trg_experiment_assignments_no_new_migrated_flag
BEFORE INSERT ON experiment_assignments
WHEN NEW.migrated_from_version IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'migrated_from_version is reserved for 0001 historical backfill only');
END;

CREATE TRIGGER trg_experiment_assignments_immutable_migrated_flag
BEFORE UPDATE ON experiment_assignments
WHEN NEW.migrated_from_version IS NOT OLD.migrated_from_version
BEGIN
    SELECT RAISE(ABORT, 'migrated_from_version is immutable after migration');
END;

-- ============================================================================
-- 3b. DB-level experiments.status state machine guard (blocks direct-SQL bypass)
--     Valid transitions:
--       draft     -> running | stopped | invalidated
--       running   -> completed | stopped | invalidated
--       completed -> invalidated
--       stopped   -> invalidated
--       invalidated -> (terminal, no transitions)
-- ============================================================================
CREATE TRIGGER trg_experiments_valid_status_transition
BEFORE UPDATE OF status ON experiments
WHEN NOT (
    OLD.status = NEW.status
    OR (OLD.status = 'draft' AND NEW.status IN ('running', 'stopped', 'invalidated'))
    OR (OLD.status = 'running' AND NEW.status IN ('completed', 'stopped', 'invalidated'))
    OR (OLD.status IN ('completed', 'stopped') AND NEW.status = 'invalidated')
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid experiments.status transition');
END;

-- ============================================================================
-- 3c. DB-level cross-platform sample isolation triggers on experiment_assignments
--     Guarantees assignment.platform == experiment.platform AND
--     (when pub_id IS NOT NULL) assignment.platform == content_publications.platform.
-- ============================================================================
CREATE TRIGGER trg_experiment_assignments_platform_match_ins
BEFORE INSERT ON experiment_assignments
WHEN NEW.platform != (SELECT platform FROM experiments WHERE experiment_id = NEW.experiment_id)
  OR (
      NEW.pub_id IS NOT NULL
      AND NEW.platform != (SELECT platform FROM content_publications WHERE pub_id = NEW.pub_id)
  )
BEGIN
    SELECT RAISE(ABORT, 'Cross-platform experiment_assignments sample is forbidden');
END;

CREATE TRIGGER trg_experiment_assignments_platform_match_upd
BEFORE UPDATE OF experiment_id, platform, pub_id ON experiment_assignments
WHEN NEW.platform != (SELECT platform FROM experiments WHERE experiment_id = NEW.experiment_id)
  OR (
      NEW.pub_id IS NOT NULL
      AND NEW.platform != (SELECT platform FROM content_publications WHERE pub_id = NEW.pub_id)
  )
BEGIN
    SELECT RAISE(ABORT, 'Cross-platform experiment_assignments sample is forbidden');
END;

-- Prevent parent-table platform mutation from creating cross-platform assignments
CREATE TRIGGER trg_experiments_immutable_platform
BEFORE UPDATE OF platform ON experiments
WHEN NEW.platform IS NOT OLD.platform
BEGIN
    SELECT RAISE(ABORT, 'experiments.platform is immutable after creation');
END;

CREATE TRIGGER trg_content_publications_protect_assigned_platform
BEFORE UPDATE OF platform ON content_publications
WHEN NEW.platform IS NOT OLD.platform
 AND EXISTS (
     SELECT 1 FROM experiment_assignments
     WHERE pub_id = OLD.pub_id
 )
BEGIN
    SELECT RAISE(ABORT, 'Cannot modify content_publications.platform while referenced by experiment_assignments');
END;

-- ============================================================================
-- 4. experiment_evaluations (Interim & Single Final Evaluation per Experiment)
-- ============================================================================
CREATE TABLE experiment_evaluations (
    evaluation_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE RESTRICT,
    is_interim INTEGER NOT NULL DEFAULT 0 CHECK(is_interim IN (0, 1)),
    obs_window TEXT NOT NULL CHECK(obs_window IN ('t_6h', 't_24h', 't_72h', 't_7d', 't_14d', 't_30d', 'latest')),
    control_valid_n INTEGER NOT NULL CHECK(control_valid_n >= 0),
    treatment_valid_n INTEGER NOT NULL CHECK(treatment_valid_n >= 0),
    primary_metric_name TEXT NOT NULL,
    control_metric_value REAL,
    treatment_metric_value REAL,
    relative_lift REAL,
    statistical_summary_json TEXT NOT NULL,
    decision_snapshot_sha256 TEXT REFERENCES decision_input_snapshots(snapshot_sha256) ON DELETE RESTRICT,
    evaluated_at TEXT NOT NULL,
    UNIQUE (evaluation_id, experiment_id)
);

CREATE UNIQUE INDEX uq_experiment_evaluations_single_final
    ON experiment_evaluations(experiment_id)
    WHERE is_interim = 0;

CREATE INDEX idx_experiment_evaluations_exp_time
    ON experiment_evaluations(experiment_id, evaluated_at DESC);

-- ============================================================================
-- 5. experiment_events (Append-only Audit Log)
-- ============================================================================
CREATE TABLE experiment_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE RESTRICT,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL CHECK(length(trim(actor)) > 0),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_experiment_events_exp_time
    ON experiment_events(experiment_id, created_at DESC);

CREATE TRIGGER trg_experiment_events_no_update
BEFORE UPDATE ON experiment_events
BEGIN
    SELECT RAISE(ABORT, 'experiment_events is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER trg_experiment_events_no_delete
BEFORE DELETE ON experiment_events
BEGIN
    SELECT RAISE(ABORT, 'experiment_events is append-only: DELETE is forbidden');
END;

-- ============================================================================
-- 6. experiment_conclusions (Approval State Machine & Separated Declared Actors)
-- ============================================================================
CREATE TABLE experiment_conclusions (
    conclusion_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL UNIQUE REFERENCES experiments(experiment_id) ON DELETE RESTRICT,
    evaluation_id TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK(verdict IN ('treatment_wins', 'control_wins', 'inconclusive', 'invalid')),
    confidence_level TEXT NOT NULL CHECK(confidence_level IN ('low', 'medium', 'high')),
    summary TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    adoption_status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK(adoption_status IN ('pending_review', 'approved', 'rejected', 'applied', 'superseded')),
    reviewed_by TEXT,
    reviewed_at TEXT,
    applied_by TEXT,
    applied_at TEXT,
    superseded_by TEXT,
    superseded_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (evaluation_id, experiment_id)
        REFERENCES experiment_evaluations(evaluation_id, experiment_id)
        ON DELETE RESTRICT,
    CHECK(
        (adoption_status = 'pending_review'
            AND reviewed_by IS NULL AND reviewed_at IS NULL
            AND applied_by IS NULL AND applied_at IS NULL
            AND superseded_by IS NULL AND superseded_at IS NULL)
        OR (adoption_status IN ('approved', 'rejected')
            AND reviewed_by IS NOT NULL AND length(trim(reviewed_by)) > 0
            AND reviewed_at IS NOT NULL AND length(trim(reviewed_at)) > 0
            AND applied_by IS NULL AND applied_at IS NULL
            AND superseded_by IS NULL AND superseded_at IS NULL)
        OR (adoption_status = 'applied'
            AND reviewed_by IS NOT NULL AND length(trim(reviewed_by)) > 0
            AND reviewed_at IS NOT NULL AND length(trim(reviewed_at)) > 0
            AND applied_by IS NOT NULL AND length(trim(applied_by)) > 0
            AND applied_at IS NOT NULL AND length(trim(applied_at)) > 0
            AND superseded_by IS NULL AND superseded_at IS NULL)
        OR (adoption_status = 'superseded'
            AND superseded_by IS NOT NULL AND length(trim(superseded_by)) > 0
            AND superseded_at IS NOT NULL AND length(trim(superseded_at)) > 0)
    )
);

CREATE TRIGGER trg_experiment_conclusions_valid_status_transition
BEFORE UPDATE OF adoption_status ON experiment_conclusions
WHEN NOT (
    OLD.adoption_status = NEW.adoption_status
    OR (OLD.adoption_status = 'pending_review' AND NEW.adoption_status IN ('approved', 'rejected', 'superseded'))
    OR (OLD.adoption_status = 'approved' AND NEW.adoption_status IN ('applied', 'superseded'))
    OR (OLD.adoption_status = 'rejected' AND NEW.adoption_status = 'superseded')
    OR (OLD.adoption_status = 'applied' AND NEW.adoption_status = 'superseded')
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid experiment_conclusions.adoption_status transition');
END;

CREATE TRIGGER trg_experiment_conclusions_immutable_approval_fields
BEFORE UPDATE ON experiment_conclusions
WHEN (OLD.reviewed_by IS NOT NULL AND NEW.reviewed_by IS NOT OLD.reviewed_by)
  OR (OLD.reviewed_at IS NOT NULL AND NEW.reviewed_at IS NOT OLD.reviewed_at)
  OR (OLD.applied_by IS NOT NULL AND NEW.applied_by IS NOT OLD.applied_by)
  OR (OLD.applied_at IS NOT NULL AND NEW.applied_at IS NOT OLD.applied_at)
  OR (OLD.superseded_by IS NOT NULL AND NEW.superseded_by IS NOT OLD.superseded_by)
  OR (OLD.superseded_at IS NOT NULL AND NEW.superseded_at IS NOT OLD.superseded_at)
BEGIN
    SELECT RAISE(ABORT, 'Approval/application/supersede actor and timestamp fields are immutable once set');
END;

-- Auto-audit triggers: record declared_unauthenticated actor & source='db_trigger'
CREATE TRIGGER trg_experiment_conclusions_audit_reviewed
AFTER UPDATE OF adoption_status ON experiment_conclusions
WHEN OLD.adoption_status = 'pending_review'
 AND NEW.adoption_status IN ('approved', 'rejected')
BEGIN
    INSERT INTO experiment_events (
        experiment_id, event_type, actor, payload_json, created_at
    ) VALUES (
        NEW.experiment_id,
        'adoption_reviewed',
        NEW.reviewed_by,
        json_object(
            'conclusion_id', NEW.conclusion_id,
            'from_status', OLD.adoption_status,
            'to_status', NEW.adoption_status,
            'declared_actor', NEW.reviewed_by,
            'actor_role', 'reviewer',
            'actor_identity_type', 'declared_unauthenticated',
            'source', 'db_trigger'
        ),
        NEW.reviewed_at
    );
END;

CREATE TRIGGER trg_experiment_conclusions_audit_applied
AFTER UPDATE OF adoption_status ON experiment_conclusions
WHEN OLD.adoption_status = 'approved'
 AND NEW.adoption_status = 'applied'
BEGIN
    INSERT INTO experiment_events (
        experiment_id, event_type, actor, payload_json, created_at
    ) VALUES (
        NEW.experiment_id,
        'adoption_applied',
        NEW.applied_by,
        json_object(
            'conclusion_id', NEW.conclusion_id,
            'from_status', OLD.adoption_status,
            'to_status', NEW.adoption_status,
            'declared_actor', NEW.applied_by,
            'reviewed_by', NEW.reviewed_by,
            'actor_role', 'applier',
            'actor_identity_type', 'declared_unauthenticated',
            'source', 'db_trigger'
        ),
        NEW.applied_at
    );
END;

CREATE TRIGGER trg_experiment_conclusions_audit_superseded
AFTER UPDATE OF adoption_status ON experiment_conclusions
WHEN OLD.adoption_status != 'superseded'
 AND NEW.adoption_status = 'superseded'
BEGIN
    INSERT INTO experiment_events (
        experiment_id, event_type, actor, payload_json, created_at
    ) VALUES (
        NEW.experiment_id,
        'adoption_superseded',
        NEW.superseded_by,
        json_object(
            'conclusion_id', NEW.conclusion_id,
            'from_status', OLD.adoption_status,
            'to_status', NEW.adoption_status,
            'declared_actor', NEW.superseded_by,
            'reviewed_by', NEW.reviewed_by,
            'applied_by', NEW.applied_by,
            'actor_role', 'superseder',
            'actor_identity_type', 'declared_unauthenticated',
            'source', 'db_trigger'
        ),
        NEW.superseded_at
    );
END;
