"""Pages behind the accounting login: allow an assistant in, list and disconnect."""

from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.domains.accounting.auth import accounting_user
from app.domains.assistant import oauth
from app.domains.assistant.models import AssistantClient, AssistantConnection
from app.models.user import User
from app.services.notifications import enqueue_telegram_message


def _enabled() -> None:
    if not settings.mcp_ready:
        raise HTTPException(status_code=404, detail="Подключение ИИ-ассистентов выключено")


router = APIRouter(dependencies=[Depends(_enabled)])


class ConnectRequest(BaseModel):
    request: str


class ConnectAnswer(ConnectRequest):
    allow: bool


def _read(token: str) -> dict[str, Any]:
    request = oauth.read_request(token)
    if request is None:
        raise HTTPException(
            status_code=400,
            detail="Ссылка устарела. Вернитесь в ассистент и начните подключение заново",
        )
    return request


def _site(request: dict[str, Any]) -> str:
    return urlsplit(request["redirect_uri"]).hostname or ""


@router.get("")
async def connections(
    user: User = Depends(accounting_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    rows = await db.execute(
        select(AssistantConnection, AssistantClient)
        .join(AssistantClient, AssistantClient.client_id == AssistantConnection.client_id)
        .where(AssistantConnection.user_id == user.id)
        .order_by(AssistantConnection.id.desc())
    )
    return {
        "url": oauth.server_url(),
        "connections": [
            {
                "id": c.id,
                "name": client.info.get("client_name") or "Ассистент",
                "created_at": c.created_at,
                "last_used_at": c.last_used_at,
            }
            for c, client in rows
        ],
    }


@router.post("/request")
async def show_request(
    body: ConnectRequest, _: User = Depends(accounting_user)
) -> dict[str, str]:
    request = _read(body.request)
    return {"name": request["client_name"], "site": _site(request)}


@router.post("/answer")
async def answer_request(
    body: ConnectAnswer,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    request = _read(body.request)
    if not body.allow:
        return {"redirect": oauth.deny(request)}
    redirect = await oauth.allow(db, request, user)
    if user.telegram_id > 0:
        await enqueue_telegram_message(
            db,
            chat_id=user.telegram_id,
            text=(
                f"🤖 Вы разрешили ассистенту «{request['client_name'] or _site(request)}» "
                f"({_site(request)}) управлять играми. Если это были не вы, отключите его: "
                f"{oauth.public_url()}/accounting/assistant"
            ),
        )
    return {"redirect": redirect}


@router.delete("/{connection_id}")
async def disconnect(
    connection_id: int,
    user: User = Depends(accounting_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    await db.execute(
        delete(AssistantConnection).where(
            AssistantConnection.id == connection_id, AssistantConnection.user_id == user.id
        )
    )
    return {"ok": True}
