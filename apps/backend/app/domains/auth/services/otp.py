"""Phone OTP: normalize phone, issue a code (rate-limited), verify a code.

Codes are stored hashed (HMAC-SHA256 keyed by SECRET_KEY) so a DB leak never
exposes a live code. Verification is constant-time and burns the code after
``otp_max_attempts`` wrong guesses.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.domains.auth.models.phone_otp import PhoneOtp
from app.domains.auth.services.sms import get_sms_provider

logger = logging.getLogger(__name__)


class OtpError(Exception):
    """User-facing OTP failure (bad/expired code, rate limited)."""


@dataclass
class OtpRequestResult:
    expires_in: int
    resend_in: int
    # Present only in development when otp_dev_echo is on — never in prod.
    dev_code: str | None = None


def normalize_phone(raw: str) -> str:
    """Return a compact E.164-ish phone (``+`` + digits).

    Accepts messy input ("+7 905 123-45-67", "8 905 …", "905…") and applies the
    default country code when the caller omits it.
    """
    if not raw:
        raise OtpError("Введите номер телефона")
    digits = re.sub(r"\D", "", raw)
    cc = settings.otp_default_country_code
    # RU habit: leading 8 is a domestic trunk prefix for +7.
    if cc == "7" and len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if len(digits) == 10:  # no country code supplied
        digits = cc + digits
    if len(digits) < 11 or len(digits) > 15:
        raise OtpError("Некорректный номер телефона")
    return "+" + digits


def _hash_code(phone: str, code: str) -> str:
    msg = f"{phone}:{code}".encode()
    return hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _generate_code() -> str:
    n = settings.otp_length
    return "".join(str(secrets.randbelow(10)) for _ in range(n))


async def _latest_active(session: AsyncSession, phone: str) -> PhoneOtp | None:
    row = (
        await session.execute(
            select(PhoneOtp)
            .where(PhoneOtp.phone == phone, PhoneOtp.consumed_at.is_(None))
            .order_by(PhoneOtp.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return row


async def request_code(session: AsyncSession, raw_phone: str) -> tuple[str, OtpRequestResult]:
    """Issue (or re-issue) a code for ``raw_phone`` and send it via SMS.

    Returns ``(normalized_phone, result)``. Rate-limited per phone by
    ``otp_resend_seconds``.
    """
    phone = normalize_phone(raw_phone)

    existing = await _latest_active(session, phone)
    if existing is not None:
        age = (_now() - existing.created_at.replace(tzinfo=UTC)).total_seconds()
        gap = settings.otp_resend_seconds
        if age < gap:
            raise OtpError(f"Запросить код можно через {int(gap - age)} с")
        # Supersede the old code.
        existing.consumed_at = _now()

    code = _generate_code()
    otp = PhoneOtp(
        phone=phone,
        code_hash=_hash_code(phone, code),
        expires_at=_now() + timedelta(seconds=settings.otp_ttl_seconds),
    )
    session.add(otp)
    await session.flush()

    await get_sms_provider().send(phone, f"Padel League: код {code}")

    is_dev = settings.environment.strip().lower() == "development"
    result = OtpRequestResult(
        expires_in=settings.otp_ttl_seconds,
        resend_in=settings.otp_resend_seconds,
        dev_code=code if (is_dev and settings.otp_dev_echo) else None,
    )
    return phone, result


async def verify_code(session: AsyncSession, raw_phone: str, code: str) -> str:
    """Validate ``code`` for ``raw_phone``. Returns the normalized phone or raises.

    Consumes the code on success. Increments attempts and burns the code once
    ``otp_max_attempts`` is exceeded.
    """
    phone = normalize_phone(raw_phone)
    code = (code or "").strip()

    is_dev = settings.environment.strip().lower() == "development"
    master = settings.otp_dev_master_code.strip()
    if is_dev and master and hmac.compare_digest(code, master):
        return phone

    otp = await _latest_active(session, phone)
    if otp is None:
        raise OtpError("Запросите код заново")
    if otp.expires_at.replace(tzinfo=UTC) < _now():
        otp.consumed_at = _now()
        await session.flush()
        raise OtpError("Код истёк. Запросите новый")
    if otp.attempts >= settings.otp_max_attempts:
        otp.consumed_at = _now()
        await session.flush()
        raise OtpError("Слишком много попыток. Запросите новый код")

    if not hmac.compare_digest(otp.code_hash, _hash_code(phone, code)):
        otp.attempts += 1
        await session.flush()
        raise OtpError("Неверный код")

    otp.consumed_at = _now()
    await session.flush()
    return phone
