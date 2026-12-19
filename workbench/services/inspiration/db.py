"""Independent InspirationDB wrapper reusing GrowthDB concurrency primitives.

Always points to a separate directory (`data/inspiration/inspiration.sqlite3` by default)
so lock files never collide with `data/growth.sqlite3`.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Union

try:
    from workbench.services.growth.db import GrowthDB
    from workbench.services.growth.migrations import MigrationRunner
except ModuleNotFoundError:
    from services.growth.db import GrowthDB
    from services.growth.migrations import MigrationRunner

from .constants import DEFAULT_INSPIRATION_DB_PATH

INSPIRATION_SQL_DIR = Path(__file__).resolve().parent / "migrations" / "sql"


class InspirationDB(GrowthDB):
    """Isolated SQLite + WAL database manager for Inspiration Hub."""

    def __init__(
        self,
        db_path: Union[str, Path] = DEFAULT_INSPIRATION_DB_PATH,
        **kwargs,
    ) -> None:
        super().__init__(db_path, **kwargs)


def create_inspiration_migration_runner(
    db: InspirationDB,
    sql_dir: Optional[Path] = None,
) -> MigrationRunner:
    """Create a MigrationRunner scoped strictly to Inspiration Hub SQL migrations."""
    return MigrationRunner(db, sql_dir=sql_dir or INSPIRATION_SQL_DIR)


def apply_inspiration_migrations(db: InspirationDB) -> List[str]:
    """Apply pending Inspiration Hub migrations atomically and return applied versions."""
    return create_inspiration_migration_runner(db).apply_all()
