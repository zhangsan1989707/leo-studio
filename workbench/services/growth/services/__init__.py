"""Growth infrastructure, Stage 2 decision engines, Stage 3 read model, and Stage 4 closed-loop services."""

from .backup_restore import (
    BackupError,
    BackupManifest,
    GrowthBackupManager,
    RecoveryDrillReport,
    RestoreError,
)
from .baseline_calculator import (
    BaselineBucketResult,
    BaselineComputationReport,
    compute_platform_baselines,
)
from .calibration_audit import (
    CalibrationAuditReport,
    PlatformCalibrationResult,
    compute_spearman_rho,
    run_clean_calibration_audit,
)
from .closed_loop import (
    create_controlled_experiment,
    promote_signal_action,
    run_daily_decisions_all_platforms,
    sync_and_refresh_growth_state,
    update_decision_status,
    update_opportunity_status,
)
from .experiment_engine import (
    ExperimentEvaluationResult,
    evaluate_experiment,
)
from .experiment_lifecycle_service import (
    PLATFORM_PRIMARY_METRIC_WHITELIST,
    ExperimentLifecycleService,
    MetricSpec,
    PlatformMetricPolicyError,
    validate_platform_primary_metric,
)
from .historical_migration import (
    HistoricalMigrationReport,
    LocalAsset,
    match_publication_to_local,
    migrate_historical_data,
    normalize_title,
    scan_local_assets,
)
from .market_signal_service import (
    SignalIngestionReport,
    ingest_local_x_scan_markdown,
    ingest_market_signals,
    parse_x_scan_markdown,
    promote_signals_to_opportunity,
)
from .publish_decision_engine import (
    DailyDecisionOutcome,
    generate_daily_publish_decision,
)
from .read_model import (
    get_decision_snapshot_detail,
    get_growth_baselines,
    get_growth_calibration_summary,
    get_growth_decisions,
    get_growth_overview,
    get_growth_signals_and_opportunities,
    get_growth_tracks_and_experiments,
)
from .sync_bridge import (
    IncrementalSyncResult,
    sync_snapshots_and_refresh_baselines,
)
from .track_discovery_engine import (
    TrackPlatformEvaluation,
    evaluate_track_platform_state,
)

__all__ = [
    "BackupError",
    "BackupManifest",
    "BaselineBucketResult",
    "BaselineComputationReport",
    "CalibrationAuditReport",
    "DailyDecisionOutcome",
    "ExperimentEvaluationResult",
    "ExperimentLifecycleService",
    "GrowthBackupManager",
    "HistoricalMigrationReport",
    "IncrementalSyncResult",
    "LocalAsset",
    "MetricSpec",
    "PLATFORM_PRIMARY_METRIC_WHITELIST",
    "PlatformCalibrationResult",
    "PlatformMetricPolicyError",
    "RecoveryDrillReport",
    "RestoreError",
    "SignalIngestionReport",
    "TrackPlatformEvaluation",
    "compute_platform_baselines",
    "compute_spearman_rho",
    "create_controlled_experiment",
    "evaluate_experiment",
    "evaluate_track_platform_state",
    "generate_daily_publish_decision",
    "get_decision_snapshot_detail",
    "get_growth_baselines",
    "get_growth_calibration_summary",
    "get_growth_decisions",
    "get_growth_overview",
    "get_growth_signals_and_opportunities",
    "get_growth_tracks_and_experiments",
    "ingest_local_x_scan_markdown",
    "ingest_market_signals",
    "match_publication_to_local",
    "migrate_historical_data",
    "normalize_title",
    "parse_x_scan_markdown",
    "promote_signal_action",
    "promote_signals_to_opportunity",
    "run_clean_calibration_audit",
    "run_daily_decisions_all_platforms",
    "scan_local_assets",
    "sync_and_refresh_growth_state",
    "sync_snapshots_and_refresh_baselines",
    "update_decision_status",
    "update_opportunity_status",
    "validate_platform_primary_metric",
]
