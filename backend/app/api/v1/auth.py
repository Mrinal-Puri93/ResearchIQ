from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import ConflictError, DatabaseUnavailableError, UnauthorizedError
from app.core.logging import get_logger
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import TokenResponse, UserCreate, UserLogin, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger(__name__)


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new ResearchIQ user account",
)
def register(payload: UserCreate, db: DbSession) -> TokenResponse:
    try:
        existing = db.scalar(select(User).where(User.email == payload.email.lower()))
        if existing is not None:
            raise ConflictError("An account with this email already exists")

        user = User(
            email=payload.email.lower(),
            full_name=payload.full_name.strip(),
            hashed_password=hash_password(payload.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("register_database_error", error=str(exc))
        raise DatabaseUnavailableError() from exc

    token = create_access_token(subject=str(user.id))
    logger.info("user_registered", user_id=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse, summary="Authenticate user and issue JWT")
def login(payload: UserLogin, db: DbSession) -> TokenResponse:
    try:
        user = db.scalar(select(User).where(User.email == payload.email.lower()))
    except SQLAlchemyError as exc:
        logger.error("login_database_error", error=str(exc))
        raise DatabaseUnavailableError() from exc

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password")

    if not user.is_active:
        raise UnauthorizedError("Account is disabled")

    token = create_access_token(subject=str(user.id))
    logger.info("user_logged_in", user_id=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse, summary="Get authenticated user profile")
def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)
