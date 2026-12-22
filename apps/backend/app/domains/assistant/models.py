"""OAuth storage for AI assistants connected by admins. Secrets are stored hashed."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AssistantClient(Base):
    """An application that registered itself (ChatGPT, Claude…). Grants nothing by itself."""

    __tablename__ = "assistant_clients"

    client_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    info: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AssistantConnection(Base):
    """An assistant an admin has let in. Deleting the row disconnects it."""

    __tablename__ = "assistant_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assistant_clients.client_id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssistantToken(Base):
    """One-time code (kind "code", no connection yet), access or refresh token."""

    __tablename__ = "assistant_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    connection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("assistant_connections.id", ondelete="CASCADE"), nullable=True, index=True
    )
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # for codes
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
