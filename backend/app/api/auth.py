"""
Auth endpoints.
POST /api/auth/register       — creates a FARMER account only (public).
POST /api/auth/login          — validates credentials, returns JWT + refresh token.
POST /api/auth/refresh        — exchanges refresh token for new access token.
POST /api/auth/logout         — revokes a refresh token.
POST /api/auth/admin/users    — Phase 5.2: admin-only, creates official/admin accounts.

Phase 5.3.2/5.3.3: failed login attempts are tracked per (IP + phone) in
Redis via RateLimiter. Once LOGIN_FAIL_LIMIT is exceeded within the window,
the identifier is locked for LOGIN_LOCKOUT_SECONDS and further attempts get
a 429 with Retry-After, without touching the DB or bcrypt at all.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import rate_limit, require_role
from app.config import settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AdminCreateUserRequest,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RefreshTokenResponse,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.common import StandardResponse
from app.services.auth_service import (
    create_access_token,
    create_refresh_token,
    create_user,
    get_user_by_id,
    get_user_by_phone,
    revoke_refresh_token,
    verify_and_get_refresh_token,
    verify_password,
)
from app.services.audit_service import log_auth_event
from app.services.rate_limiter import RateLimiter
from app.services.redis_client import get_redis

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post(
    "/register",
    response_model=StandardResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(rate_limit("register", settings.register_limit, settings.register_window_seconds))
    ],
)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """
    Public registration — ALWAYS creates a farmer account. There is no way to
    request a different role through this endpoint (see AdminCreateUserRequest
    for how official/admin accounts get created).
    """
    existing = await get_user_by_phone(db, body.phone)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this phone number already exists.",
        )
    user = await create_user(
        db,
        name=body.name,
        phone=body.phone,
        password=body.password,
        role="farmer",  # HARDCODED — not taken from the request body anymore.
        language=body.language,
    )
    access_token = create_access_token(user.id, user.role, user.name)
    refresh_token = await create_refresh_token(db, user.id)
    return StandardResponse(
        status="success",
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            role=user.role,
            user_id=str(user.id),
            name=user.name,
        ),
    )


@router.post("/login", response_model=StandardResponse[TokenResponse])
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    limiter = RateLimiter(redis)
    ip = _client_ip(request)
    # Identifier combines IP + phone so a single attacker can't be blocked by
    # hammering one victim's phone from many IPs unnoticed, and one IP can't
    # lock out unrelated accounts by association.
    identifier = f"{ip}:{body.phone}"

    locked, retry_after = await limiter.is_locked("login_fail", identifier)
    if locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = await get_user_by_phone(db, body.phone)
    if user is None or not verify_password(body.password, user.hashed_password):
        result = await limiter.hit(
            "login_fail",
            identifier,
            limit=settings.login_fail_limit,
            window_seconds=settings.login_fail_window_seconds,
        )
        if not result.allowed:
            await limiter.lock("login_fail", identifier, settings.login_lockout_seconds)
            await log_auth_event(
                db, "login_failure", phone_attempted=body.phone, ip_address=ip,
                detail="Locked out after exceeding failed-attempt limit.",
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(settings.login_lockout_seconds)},
            )
        await log_auth_event(
            db, "login_failure", phone_attempted=body.phone, ip_address=ip,
            detail="Invalid phone number or password.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or password.",
        )

    # Successful login — clear any accumulated failure count for this identifier.
    await limiter.reset("login_fail", identifier)
    await log_auth_event(db, "login_success", user_id=user.id, phone_attempted=body.phone, ip_address=ip)

    access_token = create_access_token(user.id, user.role, user.name)
    refresh_token = await create_refresh_token(db, user.id)
    return StandardResponse(
        status="success",
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            role=user.role,
            user_id=str(user.id),
            name=user.name,
        ),
    )


@router.post(
    "/refresh",
    response_model=StandardResponse[RefreshTokenResponse],
    dependencies=[Depends(rate_limit("refresh", settings.refresh_limit, settings.refresh_window_seconds))],
)
async def refresh(body: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    record = await verify_and_get_refresh_token(db, body.refresh_token)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or revoked refresh token. Please log in again.",
        )

    user = await get_user_by_id(db, record.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists.",
        )

    # The lookup holds a row lock. create_refresh_token commits both changes together.
    record.revoked = True
    new_access_token = create_access_token(user.id, user.role, user.name)
    new_refresh_token = await create_refresh_token(db, user.id)

    return StandardResponse(
        status="success",
        data=RefreshTokenResponse(
            access_token=new_access_token,
            refresh_token=new_refresh_token,
        ),
    )


@router.post("/logout", response_model=StandardResponse[dict])
async def logout(body: LogoutRequest, request: Request, db: AsyncSession = Depends(get_db)):
    record = await verify_and_get_refresh_token(db, body.refresh_token)
    await revoke_refresh_token(db, body.refresh_token)
    await log_auth_event(
        db, "logout",
        user_id=record.user_id if record else None,
        ip_address=_client_ip(request),
    )
    return StandardResponse(status="success", data={"message": "Logged out."})


@router.post(
    "/admin/users",
    response_model=StandardResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(rate_limit("admin_users", settings.admin_users_limit, settings.admin_users_window_seconds))
    ],
)
async def admin_create_user(
    body: AdminCreateUserRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_role("admin")),  # only an authenticated admin can call this
):
    """
    Phase 5.2. Creates an OFFICIAL or ADMIN account. Only callable by an
    already-authenticated admin — enforced by the require_role dependency,
    which checks the caller's REAL role from the database via their JWT.
    """
    existing = await get_user_by_phone(db, body.phone)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this phone number already exists.",
        )
    user = await create_user(
        db,
        name=body.name,
        phone=body.phone,
        password=body.password,
        role=body.role,  # 'official' or 'admin' — validated by AdminCreateUserRequest
        language=body.language,
    )
    await log_auth_event(
        db, "account_created",
        user_id=user.id, phone_attempted=body.phone, ip_address=_client_ip(request),
        detail=f"Role '{body.role}' provisioned by admin {_admin.id}.",
    )
    access_token = create_access_token(user.id, user.role, user.name)
    refresh_token = await create_refresh_token(db, user.id)
    return StandardResponse(
        status="success",
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            role=user.role,
            user_id=str(user.id),
            name=user.name,
        ),
    )
