"""AuthIdentity (linked login methods) + DeviceToken (push targets)."""

from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AuthProvider(str, Enum):
    dev = "dev"
    telegram = "telegram"
    phone = "phone"
    apple = "apple"
    google = "google"
    vk = "vk"


class DevicePlatform(str, Enum):
    web = "web"
    ios = "ios"
    android = "android"


class AuthIdentity(Base):
    """One external login linked to a global User. A user may have several."""

    __tablename__ = "auth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_uid", name="uq_provider_identity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_uid: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<AuthIdentity user={self.user_id} {self.provider}:{self.provider_uid}>"


class DeviceToken(Base):
    """A push target (web-push / APNs / FCM) for delivering notifications
    off Telegram. Registered by PWA / native clients after login."""

    __tablename__ = "device_tokens"
    __table_args__ = (
        UniqueConstraint("token", name="uq_device_token"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    push_provider: Mapped[str] = mapped_column(String(16), nullable=False, default="webpush")
    token: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<DeviceToken user={self.user_id} {self.platform}>"
