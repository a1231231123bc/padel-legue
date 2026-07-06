"""Identity providers — pluggable verification of an external login.

Each provider takes an opaque credential from the client (an OAuth code or
id_token) and returns a normalized identity. Adding a real provider later is
just implementing ``verify()`` — the router, JWT, and identity-linking code
above it don't change.

Status: ``dev`` works now (so the app runs on real JWT sessions). ``apple`` /
``google`` / ``vk`` are stubs that raise ``ProviderNotConfigured`` until wired.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.domains.auth.models.identity import AuthProvider


class ProviderNotConfigured(Exception):
    """Raised by a stubbed provider that isn't wired yet."""


class ProviderAuthError(Exception):
    """Raised when a real provider rejects the credential."""


@dataclass
class ProviderIdentity:
    provider: str
    uid: str  # stable external user id (what we store in AuthIdentity)
    first_name: str = ""
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None


class IdentityProvider(Protocol):
    name: str

    async def verify(self, credential: str) -> ProviderIdentity:
        """Validate the client credential and return the external identity."""
        ...


class DevProvider:
    """Dev login: credential is the raw telegram-style id, e.g. "1".

    Only enabled in development. Lets the whole app run on real JWT sessions
    before any OAuth provider is wired.
    """

    name = AuthProvider.dev.value

    async def verify(self, credential: str) -> ProviderIdentity:
        uid = (credential or "1").strip()
        if not uid.isdigit():
            uid = "1"
        return ProviderIdentity(
            provider=self.name, uid=uid, first_name=f"Dev {uid}"
        )


class _StubProvider:
    """Base for not-yet-wired OAuth providers.

    To enable: replace ``verify`` with real token validation
    (Apple JWKS / Google tokeninfo / VK ID) returning a ProviderIdentity.
    """

    name = "stub"

    async def verify(self, credential: str) -> ProviderIdentity:
        raise ProviderNotConfigured(
            f"Provider '{self.name}' is not configured yet. "
            f"Implement {type(self).__name__}.verify()."
        )


class AppleProvider(_StubProvider):
    name = AuthProvider.apple.value


class GoogleProvider(_StubProvider):
    name = AuthProvider.google.value


class VKProvider(_StubProvider):
    name = AuthProvider.vk.value


_REGISTRY: dict[str, IdentityProvider] = {
    p.name: p
    for p in (DevProvider(), AppleProvider(), GoogleProvider(), VKProvider())
}


def get_provider(name: str) -> IdentityProvider:
    provider = _REGISTRY.get(name)
    if provider is None:
        raise ProviderNotConfigured(f"Unknown provider '{name}'")
    return provider


def available_providers() -> dict[str, bool]:
    """Map provider name → whether it's wired (dev + telegram are; OAuth aren't yet)."""
    return {
        AuthProvider.dev.value: True,
        AuthProvider.telegram.value: True,  # via existing initData path
        AuthProvider.phone.value: True,  # SMS OTP (console provider in dev)
        AuthProvider.apple.value: False,
        AuthProvider.google.value: False,
        AuthProvider.vk.value: False,
    }
