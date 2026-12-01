"""Brand-scoped context section for the Context Builder.

Brand data must flow through the Context Builder (blueprint §12 / §27.10), not only
inside a free-form instruction string, so that every agent downstream gets the same
bounded, inspectable view of the approved Brand DNA.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session


def load_brand_section(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID) -> dict[str, Any] | None:
    """Return the brand context payload, or None when the brand is not in this workspace."""
    from app.domains.brands.models import Brand
    from app.domains.brands.service import brand_context

    brand = db.get(Brand, brand_id)
    if brand is None or brand.workspace_id != workspace_id:
        return None
    return brand_context(db, brand)


def load_project_section(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, Any] | None:
    """Project setup + approved strategy + pillars, workspace-scoped."""
    from app.domains.projects.models import ContentProject
    from app.domains.projects.service import current_strategy, list_pillars, strategy_context

    project = db.get(ContentProject, project_id)
    if project is None or project.workspace_id != workspace_id:
        return None
    ctx = strategy_context(db, project)
    approved = current_strategy(db, project.id)
    pillars = list_pillars(db, workspace_id, project.id, limit=100)
    return {
        "project": ctx["project"],
        "approved_strategy": approved.strategy_json if approved else None,
        "approved_strategy_version": approved.version if approved else None,
        "pillars": [{"key": p.key, "name": p.name, "description": p.description, "objective": p.objective} for p in pillars],
        "prior_strategy": ctx["prior_strategy"],
        "research_available": ctx["research_available"],
        "research_note": ctx["research_note"],
    }
