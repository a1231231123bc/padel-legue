"""Pictures for game announcements: upload by organizers, public download.

Telegram fetches the picture by URL, so reading needs no login; the random
token is what keeps it unlisted.
"""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_tournament_creator
from app.i18n import tr
from app.models.announcement_image import AnnouncementImage
from app.models.user import User

router = APIRouter()

MAX_BYTES = 2 * 1024 * 1024
_JPEG_MAGIC = b"\xff\xd8\xff"


@router.post("/", status_code=201)
async def upload_image(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_tournament_creator),
) -> dict:
    """Store the JPEG sent as the request body (the app converts and shrinks it)."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(status_code=413, detail=tr("Картинка больше 2 МБ"))
    if not data.startswith(_JPEG_MAGIC):
        raise HTTPException(status_code=400, detail=tr("Нужна картинка в формате JPEG"))

    # Pictures uploaded but never saved with a game, or replaced since.
    await db.execute(text("""
        DELETE FROM announcement_images i
        WHERE i.created_at < now() - interval '1 day'
          AND NOT EXISTS (
            SELECT 1 FROM tournaments t WHERE t.format_settings->>'announcement_image' = i.token
          )
    """))
    image = AnnouncementImage(token=secrets.token_hex(16), data=bytes(data))
    db.add(image)
    await db.commit()
    return {"token": image.token}


@router.get("/{token}.jpg")
async def get_image(token: str, db: AsyncSession = Depends(get_db)) -> Response:
    image = await db.get(AnnouncementImage, token)
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found")
    return Response(
        image.data,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
