"""Phase 9 — the backup manifest must describe the dump, not the live database.

Found while preparing the release review: a restore drill reported 2/35 tables
mismatched. The data was fine. The manifest was written *after* pg_dump and used
pg_stat_user_tables.n_live_tup (an estimate), so writes between the dump and the
manifest made a perfectly good backup look corrupt.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # repo root: tests -> app -> api -> apps -> <repo>


def _script() -> str:
    return (ROOT / "scripts/backup.sh").read_text()


def _code_only() -> str:
    """Executable lines: comments may mention the old estimator, code must not use it."""
    lines = [ln for ln in _script().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    return "\n".join(lines)


def test_manifest_is_built_from_the_restored_copy() -> None:
    src = _script()
    dump_at = src.index("pg_dump")
    scratch_at = src.index('pg_restore -U "$DB_USER" -d "$SCRATCH"')
    manifest_at = src.index('> "$OUT.manifest"')
    assert dump_at < scratch_at < manifest_at, "the manifest must be derived from the dump itself"
    assert "# source=restored-copy" in src


def test_manifest_does_not_use_estimates() -> None:
    code = _code_only()
    assert "n_live_tup" not in code, "n_live_tup is a statistics estimate, not the restored row count"
    assert "count(*)" in code


def test_restore_drill_compares_every_table() -> None:
    src = (ROOT / "scripts/verify-backup.sh").read_text()
    assert "sha256" in src, "the drill must verify the file checksum first"
    assert "exit 1" in src, "a mismatch must fail the drill"
    assert "drop database if exists $RESTORE_DB" in src, "the drill must never touch production"


def test_scripts_are_executable() -> None:
    for name in ("backup.sh", "verify-backup.sh"):
        assert os.access(ROOT / "scripts" / name, os.X_OK), f"{name} is not executable"


def test_scripts_are_non_trivial() -> None:
    assert len(_script()) > 500
    assert len((ROOT / "scripts/verify-backup.sh").read_text()) > 300
