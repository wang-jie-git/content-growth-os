"""Auth endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Request, status

from app.core.dependencies import CurrentUser, DbSession
from app.core.rate_limit import get_rate_limiter, get_settings
from app.domains.identity import service
from app.domains.identity.schemas import (
    LoginRequest,
    MeOut,
    ProfilePatch,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_limit(request: Request) -> None:
    # Keyed by proxy-resolved client address. No access token exists yet, so a
    # per-account key would let attackers rotate emails freely.
    address = request.client.host if request.client else "unknown"
    get_rate_limiter().hit(scope="auth", identity=address, limit=get_settings().rate_limit_auth_per_minute)


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession, request: Request) -> TokenPair:
    _auth_limit(request)
    _user, _workspace, tokens = service.register(
        db,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
        workspace_name=payload.workspace_name,
    )
    return tokens


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, db: DbSession, request: Request) -> TokenPair:
    _auth_limit(request)
    _user, tokens = service.login(db, email=payload.email, password=payload.password)
    return tokens


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: DbSession, request: Request) -> TokenPair:
    _auth_limit(request)
    return service.refresh(db, refresh_token=payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(db: DbSession, payload: RefreshRequest | None = Body(default=None)) -> None:
    if payload is None:
        return
    service.logout(db, refresh_token=payload.refresh_token)


@router.get("/me", response_model=MeOut)
def me(db: DbSession, user: CurrentUser) -> MeOut:
    return MeOut.model_validate(service.me(db, user))


@router.patch("/me", response_model=UserOut)
def patch_me(payload: ProfilePatch, db: DbSession, user: CurrentUser) -> UserOut:
    """Edit the signed-in account's display name. Email and password are not changed here."""
    return UserOut.model_validate(service.patch_profile(db, user=user, display_name=payload.display_name))
