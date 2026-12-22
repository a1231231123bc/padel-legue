from datetime import datetime

from sqlalchemy import DateTime, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AnnouncementImage(Base):
    """JPEG shown in a game announcement.

    Kept in the database because the containers have no persistent disk, and
    this way the daily dump covers it. A tournament refers to it by token in
    ``format_settings.announcement_image``.
    """

    __tablename__ = "announcement_images"

    token: Mapped[str] = mapped_column(String(32), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
