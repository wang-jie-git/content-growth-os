"""Root router for /api/v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai_settings,
    ai_tasks,
    auth,
    brands,
    connectors,
    content,
    director,
    evals,
    feedback,
    insights,
    knowledge,
    memories,
    production,
    projects,
    publishing,
    reviews,
    skills,
    staleness,
    topics,
    workspaces,
)
from app.domains.dashboard import api as dashboard

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(ai_tasks.router)
api_router.include_router(ai_settings.router)
api_router.include_router(brands.router)
api_router.include_router(projects.router)
api_router.include_router(topics.router)
api_router.include_router(content.router)
api_router.include_router(director.router)
api_router.include_router(evals.router)
api_router.include_router(feedback.router)
api_router.include_router(skills.router)
api_router.include_router(reviews.router)
api_router.include_router(dashboard.router)
api_router.include_router(production.router)
api_router.include_router(publishing.router)
api_router.include_router(insights.router)
api_router.include_router(knowledge.router)
api_router.include_router(memories.router)
api_router.include_router(staleness.router)
api_router.include_router(connectors.router)
api_router.include_router(publishing.storage_router)
