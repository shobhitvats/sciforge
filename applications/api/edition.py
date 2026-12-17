"""Open-Core vs Enterprise edition seams, capabilities manifest, and lazy QuotaGuard (ADR-009)."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .models import Organization, Project

APP_VERSION = "5.2.0"


def effective_edition(settings: Settings | None = None) -> str:
    """Resolve normalized runtime edition ('oss' or 'enterprise')."""
    cfg = settings or get_settings()
    return "oss" if cfg.edition.strip().lower() == "oss" else "enterprise"


def effective_auth_mode(settings: Settings | None = None) -> str:
    """Resolve effective auth mode; OSS edition always runs passwordless local_single_user."""
    cfg = settings or get_settings()
    if effective_edition(cfg) == "oss" or cfg.auth_mode.strip().lower() == "local_single_user":
        return "local_single_user"
    return "jwt_rbac"


def get_system_capabilities(settings: Settings | None = None) -> dict[str, Any]:
    """Return runtime capabilities driving OSS vs Enterprise UI & route behavior."""
    cfg = settings or get_settings()
    edition = effective_edition(cfg)
    auth_mode = effective_auth_mode(cfg)
    is_enterprise = edition == "enterprise"
    return {
        "edition": edition,
        "version": APP_VERSION,
        "auth_mode": auth_mode,
        "auth_required": auth_mode != "local_single_user",
        "features": {
            "rbac": is_enterprise,
            "quotas": is_enterprise,
            "slurm": is_enterprise,
            "s3": is_enterprise,
            "platform_collab_api": is_enterprise,
            "run_approval": is_enterprise,
        },
    }


def enforce_storage_quota(db: Session, project_id: str, incoming_bytes: int) -> None:
    """Enforce org storage quota in Enterprise edition; NoOp in OSS local mode."""
    if effective_edition() == "oss":
        return
    try:
        from .quotas import get_org_storage_used_bytes
    except ImportError:
        return

    proj = db.get(Project, project_id)
    if proj is None:
        return
    org = db.get(Organization, proj.org_id)
    if org is None:
        return
    used = get_org_storage_used_bytes(db, org.id)
    if used + incoming_bytes > org.storage_quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Organization storage quota exceeded ({used + incoming_bytes} > {org.storage_quota_bytes} bytes).",
        )


def enforce_run_quota(db: Session, project_id: str, additional_runs: int = 1) -> None:
    """Enforce org monthly workflow run quota in Enterprise edition; NoOp in OSS local mode."""
    if effective_edition() == "oss":
        return
    try:
        from .quotas import get_org_monthly_runs_used
    except ImportError:
        return

    proj = db.get(Project, project_id)
    if proj is None:
        return
    org = db.get(Organization, proj.org_id)
    if org is None:
        return
    runs_this_month = get_org_monthly_runs_used(db, org.id)
    if runs_this_month + additional_runs > org.monthly_run_quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Organization monthly workflow run quota exceeded ({runs_this_month}/{org.monthly_run_quota}).",
        )


def safe_org_monthly_ai_tokens_used(db: Session, org_id: str) -> int:
    """Read metered Platform Collab AI tokens when Enterprise quotas module is present."""
    if effective_edition() == "oss":
        return 0
    try:
        from .quotas import get_org_monthly_ai_tokens_used
    except ImportError:
        return 0
    return int(get_org_monthly_ai_tokens_used(db, org_id))


def safe_resolve_primary_org(db: Session, user_id: str) -> str | None:
    """Resolve primary organization ID safely without hard dependency on quotas module."""
    if effective_edition() == "oss":
        return None
    try:
        from .quotas import resolve_user_primary_org
    except ImportError:
        return None
    pair = resolve_user_primary_org(db, user_id)
    return pair[0].id if pair else None
