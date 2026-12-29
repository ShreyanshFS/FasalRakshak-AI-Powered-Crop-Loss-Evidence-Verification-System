from pydantic import BaseModel, Field, field_validator


class NewAccount(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=7, max_length=20)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip() or len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be nonblank and at most 72 UTF-8 bytes")
        return value


class RegisterRequest(NewAccount):
    """
    Public self-registration. Phase 5.2: LOCKED to 'farmer' only.
    Officials and admins can NEVER self-register — see AdminCreateUserRequest.
    """
    language: str = "hi"
    # NOTE: 'role' field REMOVED from this schema entirely. Public registration
    # always creates a farmer account — there is no way for the client to
    # request a different role here. This is the actual fix for the
    # vulnerability: the old schema let ANY value in {'farmer','official','admin'}
    # through, so removing the field is safer than validating it, since it can't
    # be re-introduced by accident later.


class AdminCreateUserRequest(NewAccount):
    """
    NEW (Phase 5.2) — used ONLY by the admin-only endpoint to create
    official or admin accounts. Requires an authenticated admin caller.
    """
    role: str  # 'official' | 'admin' — farmer accounts don't need this endpoint
    language: str = "hi"

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        allowed = {"official", "admin"}
        if v not in allowed:
            raise ValueError(f"role must be one of {allowed} (use /auth/register for farmers)")
        return v


class LoginRequest(BaseModel):
    phone: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    user_id: str
    name: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class LogoutRequest(BaseModel):
    refresh_token: str
