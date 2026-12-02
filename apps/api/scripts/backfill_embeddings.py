"""Explicit, auditable semantic-vector backfill (ADR-0032).

Usage:
    cd apps/api
    uv run python scripts/backfill_embeddings.py --workspace <uuid> [--limit 100]

This is an operator action, not a startup/list hook. It never writes raw provider
output or credentials to stdout; the status counter is safe to retain in deployment logs.
"""

from __future__ import annotations

import argparse
import uuid

from app.db.session import SessionLocal
from app.domains.identity.models import Workspace
from app.domains.knowledge import semantic


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill approved knowledge/memory embeddings")
    parser.add_argument("--workspace", required=True, type=uuid.UUID)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    db = SessionLocal()
    try:
        if db.get(Workspace, args.workspace) is None:
            parser.error("workspace not found")
        result = semantic.backfill(db, args.workspace, user_id=None, limit=args.limit)
        print("updated={updated} model={model} statuses={statuses}".format(**result))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
