"""Root router for /api/v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import ai_tasks, auth, workspaces

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(ai_tasks.router)
