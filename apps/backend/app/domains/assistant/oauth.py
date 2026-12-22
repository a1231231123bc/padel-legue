"""OAuth for AI assistants, on top of the MCP SDK's endpoints.

1. The assistant registers itself (/register) and opens /authorize in the
   admin's browser.
2. ``authorize`` signs the request into a short-lived token and sends the
   browser to /accounting/connect. That page uses the accounting login (bot
   link + number) and asks the admin to allow access (see ``router.py``).
3. The assistant trades the one-time code for a 1-hour access token and a
   refresh token that is replaced on every use.

Admin rights are checked on every request, so a former admin loses access at
once.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from jose import JWTError, jwt
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.config import settings
from app.domains.accounting.auth import is_admin
from app.domains.assistant.models import AssistantClient, AssistantConnection, AssistantToken
from app.models.user import User

SCOPE = "games"
REQUEST_TTL = timedelta(minutes=30)  # time to log in and press "allow"
CODE_TTL = timedelta(minutes=5)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=90)
# A replaced refresh token works a little longer: the answer with the new one
# may have been lost on the way.
REFRESH_GRACE = timedelta(minutes=1)
UNUSED_CLIENT_TTL = timedelta(days=30)
MAX_UNUSED_CLIENTS = 1000  # registration is open to anyone, so it is capped
_AUDIENCE = "assistant-connect"
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def public_url() -> str:
    return settings.webapp_url.strip().rstrip("/")


def server_url() -> str:
    """The address an admin gives to the assistant."""
    return f"{public_url()}/mcp"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _is_loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and parts.hostname in _LOOPBACK


def redirect_allowed(uri: str) -> bool:
    parts = urlsplit(uri)
    return _is_loopback(uri) or (
        parts.scheme == "https"
        and parts.port in (None, 443)
        and (parts.hostname or "") in settings.mcp_redirect_hosts_set
    )


class _Client(OAuthClientInformationFull):
    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        try:
            return super().validate_redirect_uri(redirect_uri)
        except InvalidRedirectUriError:
            # RFC 8252 7.3: programs on a computer get a new local port each time.
            if redirect_uri is not None and _is_loopback(str(redirect_uri)):
                for known in self.redirect_uris or []:
                    if _is_loopback(str(known)) and (known.host, known.path, known.query) == (
                        redirect_uri.host, redirect_uri.path, redirect_uri.query
                    ):
                        return redirect_uri
            raise


# ── The browser page's side ──────────────────────────────────────────────────


def read_request(token: str) -> dict[str, Any] | None:
    """The signed /authorize request, or None if forged or too old."""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"], audience=_AUDIENCE)
    except JWTError:
        return None


async def allow(db: AsyncSession, request: dict[str, Any], user: User) -> str:
    """Issue a one-time code; returns the address to send the browser to."""
    code = secrets.token_urlsafe(32)
    fields = ("client_id", "redirect_uri", "explicit", "challenge")
    db.add(
        AssistantToken(
            token_hash=_hash(code),
            kind="code",
            data={**{k: request[k] for k in fields}, "user_id": user.id},
            expires_at=_now() + CODE_TTL,
        )
    )
    return construct_redirect_uri(request["redirect_uri"], code=code, state=request["state"])


def deny(request: dict[str, Any]) -> str:
    return construct_redirect_uri(
        request["redirect_uri"], error="access_denied", state=request["state"]
    )


# ── The assistant's side (called by the MCP SDK) ─────────────────────────────


class OAuthProvider:
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        async with database.AsyncSessionFactory() as db:
            row = await db.get(AssistantClient, client_id)
        return _Client.model_validate(row.info) if row else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        uris = [str(u) for u in client_info.redirect_uris or []]
        if not uris or not all(redirect_allowed(u) for u in uris):
            raise RegistrationError(
                "invalid_redirect_uri", "This assistant's address is not on the allowed list"
            )
        # There is one kind of access; asking for other scopes is not an error.
        scopes = dict.fromkeys([SCOPE, *(client_info.scope or "").split()])
        client_info.scope = " ".join(scopes)
        async with database.AsyncSessionFactory.begin() as db:
            in_use = select(AssistantConnection.client_id)
            unused = AssistantClient.client_id.not_in(in_use)
            await db.execute(
                delete(AssistantClient).where(
                    unused, AssistantClient.created_at < _now() - UNUSED_CLIENT_TTL
                )
            )
            count = await db.scalar(
                select(func.count()).select_from(AssistantClient).where(unused)
            )
            if (count or 0) >= MAX_UNUSED_CLIENTS:
                raise RegistrationError("invalid_client_metadata", "Too many registrations")
            db.add(
                AssistantClient(
                    client_id=client_info.client_id,
                    info=client_info.model_dump(mode="json", exclude_none=True),
                )
            )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if params.resource and params.resource.rstrip("/") != server_url():
            raise AuthorizeError("invalid_target", "Unknown resource")
        request = jwt.encode(
            {
                "aud": _AUDIENCE,
                "exp": _now() + REQUEST_TTL,
                "client_id": client.client_id,
                "client_name": (client.client_name or "")[:80],
                "redirect_uri": str(params.redirect_uri),
                "explicit": params.redirect_uri_provided_explicitly,
                "challenge": params.code_challenge,
                "state": params.state,
            },
            settings.secret_key,
            algorithm="HS256",
        )
        return f"{public_url()}/accounting/connect?request={request}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        async with database.AsyncSessionFactory() as db:
            row = await db.get(AssistantToken, _hash(authorization_code))
        if row is None or row.kind != "code" or row.data is None:
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=[SCOPE],
            expires_at=row.expires_at.timestamp(),
            client_id=row.data["client_id"],
            code_challenge=row.data["challenge"],
            redirect_uri=AnyUrl(row.data["redirect_uri"]),
            redirect_uri_provided_explicitly=row.data["explicit"],
            resource=server_url(),
            subject=str(row.data["user_id"]),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        async with database.AsyncSessionFactory.begin() as db:
            used = await db.scalar(
                delete(AssistantToken)
                .where(AssistantToken.token_hash == _hash(authorization_code.code))
                .returning(AssistantToken.token_hash)
            )
            if used is None:  # two exchanges at once: only the first one wins
                raise TokenError("invalid_grant", "authorization code already used")
            await db.execute(delete(AssistantToken).where(AssistantToken.expires_at < _now()))
            connection = AssistantConnection(
                user_id=int(authorization_code.subject or 0),
                client_id=authorization_code.client_id,
            )
            db.add(connection)
            await db.flush()
            return _issue(db, connection.id)

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        async with database.AsyncSessionFactory() as db:
            found = await _find(db, refresh_token, "refresh")
        if found is None:
            return None
        row, connection, user = found
        return RefreshToken(
            token=refresh_token,
            client_id=connection.client_id,
            scopes=[SCOPE],
            expires_at=int(row.expires_at.timestamp()),
            subject=str(user.id),
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        async with database.AsyncSessionFactory.begin() as db:
            row = await db.get(AssistantToken, _hash(refresh_token.token), with_for_update=True)
            if row is None or row.connection_id is None or row.expires_at <= _now():
                raise TokenError("invalid_grant", "refresh token does not exist")
            row.expires_at = min(row.expires_at, _now() + REFRESH_GRACE)
            return _issue(db, row.connection_id)

    async def load_access_token(self, token: str) -> AccessToken | None:
        async with database.AsyncSessionFactory.begin() as db:
            found = await _find(db, token, "access")
            if found is None:
                return None
            row, connection, user = found
            if connection.last_used_at is None or (
                _now() - connection.last_used_at > timedelta(minutes=5)
            ):
                connection.last_used_at = _now()
            return AccessToken(
                token=token,
                client_id=connection.client_id,
                scopes=[SCOPE],
                expires_at=int(row.expires_at.timestamp()),
                resource=server_url(),
                subject=str(user.id),
            )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        async with database.AsyncSessionFactory.begin() as db:
            row = await db.get(AssistantToken, _hash(token.token))
            if row and row.connection_id:
                await db.execute(
                    delete(AssistantConnection).where(AssistantConnection.id == row.connection_id)
                )


async def _find(
    db: AsyncSession, token: str, kind: str
) -> tuple[AssistantToken, AssistantConnection, User] | None:
    """A valid token whose owner is still an admin."""
    found = (
        await db.execute(
            select(AssistantToken, AssistantConnection, User)
            .join(AssistantConnection, AssistantConnection.id == AssistantToken.connection_id)
            .join(User, User.id == AssistantConnection.user_id)
            .where(
                AssistantToken.token_hash == _hash(token),
                AssistantToken.kind == kind,
                AssistantToken.expires_at > _now(),
            )
        )
    ).one_or_none()
    return found._tuple() if found and is_admin(found[2]) else None


def _issue(db: AsyncSession, connection_id: int) -> OAuthToken:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    for value, kind, ttl in ((access, "access", ACCESS_TTL), (refresh, "refresh", REFRESH_TTL)):
        db.add(
            AssistantToken(
                token_hash=_hash(value),
                kind=kind,
                connection_id=connection_id,
                expires_at=_now() + ttl,
            )
        )
    return OAuthToken(
        access_token=access,
        refresh_token=refresh,
        expires_in=int(ACCESS_TTL.total_seconds()),
        scope=SCOPE,
    )
