"""Argon2id password hashing, JWT authentication, and Project RBAC guards."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .edition import effective_auth_mode
from .models import Organization, OrgMembership, Project, ProjectMembership, User

LOCAL_USER_EMAIL = "local@sciplatform.local"
LOCAL_USER_NAME = "Local Researcher"
LOCAL_ORG_SLUG = "local-workspace"
LOCAL_PROJECT_SLUG = "my-research-workspace"

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)

ROLE_ORDER = {"viewer": 1, "researcher": 2, "maintainer": 3, "owner": 4}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: str, email: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_exp_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def ensure_local_single_user_workspace(db: Session) -> User:
    """Idempotently provision the zero-login local researcher, org, and starter project."""
    user = db.scalars(select(User).where(User.email == LOCAL_USER_EMAIL)).first()
    if user is None:
        user = User(
            email=LOCAL_USER_EMAIL,
            full_name=LOCAL_USER_NAME,
            password_hash="!local-single-user-no-login",
            is_active=True,
        )
        db.add(user)
        db.flush()

    org = db.scalars(select(Organization).where(Organization.slug == LOCAL_ORG_SLUG)).first()
    if org is None:
        org = Organization(name="Local Workspace", slug=LOCAL_ORG_SLUG, plan_tier="community")
        db.add(org)
        db.flush()

    org_mem = db.scalars(
        select(OrgMembership).where(OrgMembership.org_id == org.id, OrgMembership.user_id == user.id)
    ).first()
    if org_mem is None:
        db.add(OrgMembership(org_id=org.id, user_id=user.id, role="org_admin"))
        db.flush()

    existing_proj = db.scalars(select(Project).where(Project.org_id == org.id)).first()
    if existing_proj is None:
        proj = Project(
            org_id=org.id,
            slug=LOCAL_PROJECT_SLUG,
            title="My Research Workspace",
            description="Local open-source computational science & provenance workspace (no login required).",
            allow_external_ai_egress=False,
            created_by=user.id,
        )
        db.add(proj)
        db.flush()
        db.add(ProjectMembership(project_id=proj.id, user_id=user.id, role="owner"))

    db.commit()
    return user


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    if effective_auth_mode(settings) == "local_single_user":
        return ensure_local_single_user_workspace(db)
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")
    try:
        payload = jwt.decode(
            creds.credentials, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
        user_id = str(payload["sub"])
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not active.")
    return user


def assert_project_role(db: Session, project_id: str, user_id: str, min_role: str = "viewer") -> ProjectMembership:
    if min_role not in ROLE_ORDER:
        raise ValueError(f"Invalid role threshold '{min_role}'.")
    stmt = select(ProjectMembership).where(
        ProjectMembership.project_id == project_id,
        ProjectMembership.user_id == user_id,
    )
    membership = db.scalars(stmt).first()
    if membership is None and effective_auth_mode() == "local_single_user":
        proj = db.get(Project, project_id)
        if proj is not None:
            membership = ProjectMembership(project_id=project_id, user_id=user_id, role="owner")
            db.add(membership)
            db.commit()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project access denied.")
    if ROLE_ORDER.get(membership.role, 0) < ROLE_ORDER[min_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires project role '{min_role}' or higher.",
        )
    return membership


def assert_org_role(
    db: Session,
    org_id: str,
    user_id: str,
    *,
    require_admin: bool = False,
) -> OrgMembership:
    stmt = select(OrgMembership).where(OrgMembership.org_id == org_id, OrgMembership.user_id == user_id)
    membership = db.scalars(stmt).first()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization access denied.")
    if require_admin and membership.role != "org_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Requires organization admin privileges.")
    return membership
