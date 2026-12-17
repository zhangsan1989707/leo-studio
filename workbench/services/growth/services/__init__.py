"""Growth infrastructure & Stage 2 decision services."""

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
from .experiment_engine import (
    ExperimentEvaluationResult,
    evaluate_experiment,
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
    "GrowthBackupManager",
    "HistoricalMigrationReport",
    "IncrementalSyncResult",
    "LocalAsset",
    "PlatformCalibrationResult",
    "RecoveryDrillReport",
    "RestoreError",
    "SignalIngestionReport",
    "TrackPlatformEvaluation",
    "compute_platform_baselines",
    "compute_spearman_rho",
    "evaluate_experiment",
    "evaluate_track_platform_state",
    "generate_daily_publish_decision",
    "ingest_local_x_scan_markdown",
    "ingest_market_signals",
    "match_publication_to_local",
    "migrate_historical_data",
    "normalize_title",
    "parse_x_scan_markdown",
    "promote_signals_to_opportunity",
    "run_clean_calibration_audit",
    "scan_local_assets",
    "sync_snapshots_and_refresh_baselines",
]
