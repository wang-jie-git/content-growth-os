"""Foreign-trade AI output must fit bounded database fields."""

from __future__ import annotations

from app.ai.schemas.base import objective_code
from app.domains.topics.service import _normalize_content_goal, _normalize_topic_format
from app.main import app as shared_app  # noqa: F401 -- registers all ORM models for the autouse DB fixture


def test_objective_code_maps_english_buyer_journey_phrases() -> None:
    assert objective_code("Increase brand visibility in target markets") == "awareness"
    assert objective_code("Collect qualified buyer inquiries") == "leads"
    assert objective_code("Explain the small-batch production process") == "education"
    assert objective_code("Encourage comments and shares") == "engagement"
    assert objective_code("Drive purchase orders from distributors") == "sales"


def test_topic_normalizers_keep_short_database_enums() -> None:
    assert _normalize_topic_format("Reel (Short-form video)") == "short_video"
    assert _normalize_topic_format("Carousel (4-5 slides)") == "carousel"
    assert _normalize_content_goal("Demonstrate reliable handling of small-batch orders") == "sales"
    assert _normalize_content_goal("Guide buyers through the sourcing process") == "leads"
    assert len(_normalize_content_goal("Buyer sourcing inquiry " * 20)) <= 80
