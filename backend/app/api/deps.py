import secrets
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DatabaseUnavailableError, UnauthorizedError
from app.core.security import decode_access_token, hash_password
from app.db.session import get_db
from app.models.user import User

settings = get_settings()
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_PREFIX}/auth/login",
    auto_error=False,
)

DbSession = Annotated[Session, Depends(get_db)]

DEFAULT_WORKSPACE_EMAIL = "workspace@researchiq.local"


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Resolve and validate the currently authenticated user from a Bearer JWT."""
    if not token:
        raise UnauthorizedError("Authentication token missing")

    subject = decode_access_token(token)
    if subject is None:
        raise UnauthorizedError("Invalid or expired authentication token")

    try:
        user_id = int(subject)
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject") from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise UnauthorizedError("User account not found or inactive")

    return user


def get_workspace_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Resolve Bearer JWT user, or return the local workspace user unless REQUIRE_AUTH is set."""
    if token:
        return get_current_user(token=token, db=db)

    if get_settings().REQUIRE_AUTH:
        raise UnauthorizedError("Authentication is required in this deployment")

    try:
        user = db.scalar(select(User).where(User.email == DEFAULT_WORKSPACE_EMAIL))
        if user is None:
            user = User(
                email=DEFAULT_WORKSPACE_EMAIL,
                full_name="ResearchIQ Workspace",
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                is_active=True,
            )
            db.add(user)
            try:
                db.commit()
                db.refresh(user)
            except IntegrityError:
                db.rollback()
                user = db.scalar(select(User).where(User.email == DEFAULT_WORKSPACE_EMAIL))
                if user is None:
                    raise
        return user
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseUnavailableError(
            "Database connection is temporarily unavailable."
        ) from exc


CurrentUser = Annotated[User, Depends(get_current_user)]
WorkspaceUser = Annotated[User, Depends(get_workspace_user)]
