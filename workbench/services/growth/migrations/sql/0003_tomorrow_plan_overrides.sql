-- Leo Studio 2.0 Growth OS — S1.5.4 Tomorrow Plan Manual Confirmation & Override Columns
-- Strictly additive migration on content_platform_targets (zero destructive changes).
-- Preserves all existing rows; defaults existing rows to plan_source='system'.

ALTER TABLE content_platform_targets
    ADD COLUMN plan_source TEXT NOT NULL DEFAULT 'system'
        CHECK(plan_source IN ('system', 'manual'));

ALTER TABLE content_platform_targets
    ADD COLUMN override_action TEXT
        CHECK(override_action IS NULL OR override_action IN ('adopt', 'defer', 'expedite', 'replace', 'skip', 'unconfirm'));

ALTER TABLE content_platform_targets
    ADD COLUMN override_reason TEXT;

ALTER TABLE content_platform_targets
    ADD COLUMN confirmed_at TEXT;

ALTER TABLE content_platform_targets
    ADD COLUMN confirmed_by TEXT;

CREATE INDEX IF NOT EXISTS idx_content_platform_targets_date_source
    ON content_platform_targets(planned_publish_date, platform, plan_source, target_status);
