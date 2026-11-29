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
