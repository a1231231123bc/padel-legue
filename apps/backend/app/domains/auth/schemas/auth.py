"""Pydantic IO for the auth domain."""

from pydantic import BaseModel, ConfigDict, computed_field


class LoginRequest(BaseModel):
    provider: str = "dev"
    # OAuth code / id_token, or the dev uid. Opaque to the router.
    credential: str = "1"


class RefreshRequest(BaseModel):
    refresh_token: str


class LinkRequest(BaseModel):
    provider: str
    credential: str


class DeviceRegister(BaseModel):
    platform: str = "web"
    token: str
    push_provider: str = "webpush"


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"


class PhoneRequestIn(BaseModel):
    phone: str


class PhoneRequestOut(BaseModel):
    # Normalized E.164 phone the code was sent to (client echoes it on verify).
    phone: str
    expires_in: int
    resend_in: int
    # Present only in development (otp_dev_echo) — never populated in prod.
    dev_code: str | None = None


class PhoneVerifyIn(BaseModel):
    phone: str
    code: str


class ProfileUpdateIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    city: str | None = None
    photo_url: str | None = None
    level: str | None = None


class AuthUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    phone: str | None = None
    city: str | None = None
    level: str | None = None
    role: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def profile_complete(self) -> bool:
        # City is set only at the onboarding profile step, so it doubles as the
        # "finished basic profile" flag for a freshly created phone account.
        return bool(self.city)


class LoginResponse(BaseModel):
    tokens: TokenPair
    user: AuthUser
