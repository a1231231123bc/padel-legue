"""Internal API for bot-to-backend communication.

Also exposes admin-tier endpoints (under the same X-Bot-Secret guard) for
wallet reconciliation. The legacy ``/refund-tournament-on-cancel`` from the
former payments service is gone — that flow is now invoked directly via
``app.domains.payments.services.refunds.refund_tournament_on_cancel`` when
a tournament is cancelled in the same DB transaction.
"""

import logging
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.domains.accounting.service import player_price_fils
from app.domains.payments.accounts import pay_link
from app.domains.payments.services import receipts
from app.domains.payments.services.balance import return_all_fees
from app.domains.payments.services.leave_refund import leave_money_text, refund_on_leave
from app.domains.payments.services.post_payment import edit_tournament_pay_dm_to_paid
from app.domains.payments.services.wallet_reconcile import (
    find_mismatches,
)
from app.domains.payments.services.wallet_reconcile import (
    summary as wallet_summary,
)
from app.i18n import Msg, lang_of, normalize_lang, tr, use_user_language
from app.models.user import User
from app.repositories.court import CourtRepository
from app.repositories.notification import NotificationRepository
from app.repositories.tournament import TournamentRepository
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate
from app.services.attendance import confirm_attendance
from app.services.notifications import enqueue_telegram_broadcast, enqueue_telegram_message
from app.services.roster_notices import (
    invited_line,
    joined_line,
    left_line,
    notify_organizer,
)
from app.services.telegram_notifications import (
    announcement_image_url,
    community_announcement_reply_markup,
    edit_pay_dm_to_paid,
    edit_telegram_message,
    format_community_announcement,
    format_pay_or_decline_dm,
    refresh_community_announcement_for_tournament,
    send_paid_dm,
    send_pay_or_decline_message,
    tournament_deep_link,
    tournament_pay_link,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class OrganizerCommunityChatBody(BaseModel):
    telegram_id: int
    chat_id: int
    message_thread_id: int | None = None
    auto: bool = False  # the bot was added to the group, nobody typed /link


class JoinFromCallbackBody(BaseModel):
    telegram_id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    tournament_code: str
    chat_id: int
    message_id: int
    language_code: str | None = None


class SetLanguageBody(BaseModel):
    telegram_id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    language: Literal["ru", "en"]


class LeaveFromCallbackBody(BaseModel):
    telegram_id: int
    tournament_code: str


class ConfirmAttendanceBody(BaseModel):
    telegram_id: int
    tournament_code: str


class EditTournamentPayDmBody(BaseModel):
    user_id: int
    tournament_id: int


def _verify_bot_secret(x_bot_secret: str | None = Header(None, alias="X-Bot-Secret")) -> None:
    if not settings.bot_secret:
        raise HTTPException(status_code=503, detail="Bot integration not configured")
    if x_bot_secret != settings.bot_secret:
        raise HTTPException(status_code=401, detail="Invalid bot secret")


@router.post("/organizer-community-chat")
async def set_organizer_community_chat(
    body: OrganizerCommunityChatBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """Link a group/channel chat to an organizer: on /link, or when they add the bot."""
    if body.auto and not settings.community_chat_shared:
        return {"ok": False}
    repo = UserRepository(db)
    user = await repo.get_by_telegram_id(body.telegram_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.can_link_community_chat:
        raise HTTPException(status_code=403, detail="Only approved organizers can link community chat")
    current = await repo.community_chat(user)
    # Added again to the same group: keep the topic chosen with /link.
    if not (body.auto and current and current[0] == body.chat_id):
        await repo.link_community_chat(user, body.chat_id, body.message_thread_id)
    await db.commit()
    return {
        "ok": True,
        "chat_id": body.chat_id,
        "language": lang_of(user),
        "shared": settings.community_chat_shared,
    }


class CommunityChatMovedBody(BaseModel):
    old_chat_id: int
    new_chat_id: int


@router.post("/community-chat-moved")
async def community_chat_moved(
    body: CommunityChatMovedBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """Telegram gave the group a new id (it became a supergroup)."""
    await UserRepository(db).move_community_chat(body.old_chat_id, body.new_chat_id)
    await db.commit()
    return {"ok": True}


@router.post("/join-from-callback")
async def join_from_callback(
    body: JoinFromCallbackBody,
    background_tasks: BackgroundTasks,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """
    Add participant when user taps "Записаться" in community announcement.
    Bot calls this on callback_query. Backend adds participant, edits message, sends DM.
    """
    from app.models.tournament import ParticipantStatus

    user_repo = UserRepository(db)
    user, _ = await user_repo.upsert(
        UserCreate(
            telegram_id=body.telegram_id,
            first_name=body.first_name,
            last_name=body.last_name,
            username=body.username,
            language=normalize_lang(body.language_code),
        )
    )
    use_user_language(user)
    await db.commit()

    tournament_repo = TournamentRepository(db)
    tournament = await tournament_repo.get_by_code(body.tournament_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    already_registered = False
    is_waitlisted = False
    try:
        participant = await tournament_repo.join(tournament, user.id)
        is_waitlisted = participant.status == ParticipantStatus.waitlisted.value
    except ValueError as exc:
        if "Already registered" in str(exc):
            already_registered = True
        else:
            raise HTTPException(status_code=400, detail=str(exc))

    await db.commit()
    tournament = await tournament_repo.get(tournament.id)
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    participants_count = await tournament_repo.count_participants(tournament.id)
    participant_names = await tournament_repo.get_confirmed_participant_names(tournament.id)
    waitlist_names = await tournament_repo.get_waitlisted_participant_names(tournament.id)
    court_repo = CourtRepository(db)
    court = await court_repo.get_by_name(tournament.venue_name or "")
    venue_maps_url = court.maps_url if court else None

    new_text = format_community_announcement(
        tournament,
        participants_count=participants_count,
        venue_maps_url=venue_maps_url,
        participant_names=participant_names,
        waitlist_names=waitlist_names,
        lang=lang_of(tournament.organizer),
    )
    reply_markup = community_announcement_reply_markup(tournament.entry_code, lang_of(tournament.organizer))
    await edit_telegram_message(
        chat_id=body.chat_id,
        message_id=body.message_id,
        text=new_text,
        parse_mode="HTML",
        reply_markup=reply_markup,
        image_url=announcement_image_url(tournament),
    )
    chat = await user_repo.community_chat(tournament.organizer)
    # A button in a chat that is no longer linked must not become the main post.
    if not tournament.community_announcement_message_id and chat and chat[0] == body.chat_id:
        tournament.community_announcement_message_id = body.message_id

    deep_link = tournament_deep_link(tournament.entry_code)
    tournament_price = (
        (tournament.format_settings or {}).get("participation_price_aed")
        or (tournament.format_settings or {}).get("participation_price")
    )
    has_price = isinstance(tournament_price, int | float) and tournament_price > 0

    if not already_registered:
        await notify_organizer(
            db, tournament, joined_line(user, waitlisted=is_waitlisted), actor_id=user.id
        )
        notif_repo = NotificationRepository(db)
        lang = lang_of(user)
        if is_waitlisted:
            await notif_repo.create_many(
                user_ids=[user.id],
                type="tournament_waitlisted",
                title=Msg("⏳ Вы в листе ожидания: {title}", title=tournament.title),
                body=Msg("📅 {date} {time}\nМесто освободится — пришлём уведомление.", date=tournament.date, time=tournament.start_time[:5] if tournament.start_time else ''),
                link_url=deep_link,
            )
            await enqueue_telegram_broadcast(
                db,
                chat_ids=[user.telegram_id],
                text=Msg("⏳ Вы в листе ожидания: {title}\nМесто освободится — пришлём уведомление.", title=tournament.title).render(lang),
                button_text=tr("Открыть турнир", lang),
                button_url=deep_link,
            )
        elif has_price:
            price = player_price_fils(tournament, user.id) // 100
            dm_text = format_pay_or_decline_dm(
                tournament_title=tournament.title,
                date=tournament.date,
                start_time=tournament.start_time or "",
                price_aed=price,
                venue_name=tournament.venue_name,
                venue_maps_url=venue_maps_url,
                by_link=pay_link(tournament) is not None,
                lang=lang,
            )
            await notif_repo.create_many(
                user_ids=[user.id],
                type="tournament_join_pay",
                title=Msg("✅ Вы записались на {title}", title=tournament.title),
                body=dm_text,
                link_url=tournament_pay_link(tournament.entry_code),
            )
            msg_id = await send_pay_or_decline_message(
                chat_id=user.telegram_id,
                text=dm_text,
                entry_code=tournament.entry_code,
                pay_link=pay_link(tournament),
                lang=lang,
            )
            if msg_id:
                participant = next(
                    (p for p in tournament.participants if p.user_id == user.id),
                    None,
                )
                if participant:
                    participant.pay_dm_message_id = msg_id
        else:
            await notif_repo.create_many(
                user_ids=[user.id],
                type="tournament_join_free",
                title=Msg("✅ Вы записались на {title}", title=tournament.title),
                body=f"📅 {tournament.date} {tournament.start_time[:5] if tournament.start_time else ''}",
                link_url=deep_link,
            )
            await enqueue_telegram_broadcast(
                db,
                chat_ids=[user.telegram_id],
                text=Msg("✅ Вы записались на {title}!", title=tournament.title).render(lang),
                button_text=tr("Открыть турнир", lang),
                button_url=deep_link,
            )
    await db.commit()

    return {"ok": True, "user_id": user.id, "tournament_id": tournament.id, "language": lang_of(user)}


@router.post("/set-language")
async def set_language(
    body: SetLanguageBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """Player picked a language in the bot (/language). The app follows the same setting."""
    user, _ = await UserRepository(db).upsert(
        UserCreate(
            telegram_id=body.telegram_id,
            first_name=body.first_name,
            last_name=body.last_name,
            username=body.username,
            language=body.language,
        )
    )
    user.language = body.language
    await db.commit()
    return {"ok": True, "language": user.language}


@router.post("/leave-from-callback")
async def leave_from_callback(
    body: LeaveFromCallbackBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """
    Remove participant when user taps "Отказаться" in DM after joining via callback.
    """
    user_repo = UserRepository(db)
    user = await user_repo.get_by_telegram_id(body.telegram_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    use_user_language(user)

    tournament_repo = TournamentRepository(db)
    tournament = await tournament_repo.get_by_code(body.tournament_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    try:
        money = await refund_on_leave(db, tournament, user.id)
        promoted = await tournament_repo.leave(tournament, user.id)
    except ValueError as exc:
        if "not registered" in str(exc).lower():
            raise HTTPException(status_code=400, detail="You are not in this tournament")
        raise HTTPException(status_code=400, detail=str(exc))

    # The same record as leaving from the app: the statistics count both.
    await NotificationRepository(db).create_many(
        user_ids=[user.id],
        type="tournament_left",
        title=Msg("↩️ Вы вышли из турнира: {title}", title=tournament.title),
        body=(money_text := leave_money_text(money)),
        link_url=tournament_deep_link(tournament.entry_code),
    )
    if money_text:
        await enqueue_telegram_message(
            db, chat_id=user.telegram_id, text=money_text.render(lang_of(user))
        )
    lines = [left_line(user)]
    if promoted and promoted.user:
        lines.append(invited_line(promoted.user))
        # The freed place was offered to the next in line: tell them.
        from app.routers.tournaments import _notify_promoted_from_waitlist

        await _notify_promoted_from_waitlist(
            db=db, promoted_user=promoted.user, tournament=tournament
        )
    await notify_organizer(db, tournament, *lines, actor_id=user.id)
    await db.commit()
    await refresh_community_announcement_for_tournament(db, tournament.id)
    return {"ok": True, "language": lang_of(user)}


@router.post("/confirm-attendance")
async def confirm_attendance_from_callback(
    body: ConfirmAttendanceBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """Player tapped "Буду" under the confirmation request (DM or group)."""
    user = await UserRepository(db).get_by_telegram_id(body.telegram_id)
    use_user_language(user)
    tournament = await TournamentRepository(db).get_by_code(body.tournament_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    if not user:
        raise HTTPException(status_code=400, detail=tr("Вы не записаны на этот турнир"))
    try:
        changed = await confirm_attendance(db, tournament, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "already_confirmed": not changed, "language": lang_of(user)}


@router.post("/edit-tournament-pay-dm")
async def edit_tournament_pay_dm(
    body: EditTournamentPayDmBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """
    Edit the pay-or-decline DM to paid state. Called by payments service when tournament payment completes.
    """
    tournament_repo = TournamentRepository(db)
    user_repo = UserRepository(db)
    court_repo = CourtRepository(db)

    tournament = await tournament_repo.get(body.tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    participant = next(
        (p for p in tournament.participants if p.user_id == body.user_id),
        None,
    )
    if not participant:
        return {"ok": True, "edited": False}

    user = await user_repo.get_by_id(body.user_id)
    if not user or not user.telegram_id:
        return {"ok": True, "edited": False}

    court = await court_repo.get_by_name(tournament.venue_name or "")
    venue_maps_url = court.maps_url if court else None

    if participant.pay_dm_message_id:
        await edit_pay_dm_to_paid(
            chat_id=user.telegram_id,
            message_id=participant.pay_dm_message_id,
            tournament_title=tournament.title,
            date=tournament.date,
            start_time=tournament.start_time or "",
            venue_name=tournament.venue_name,
            venue_maps_url=venue_maps_url,
            entry_code=tournament.entry_code,
            lang=lang_of(user),
        )
        return {"ok": True, "edited": True}

    # Fallback: no message to edit (e.g. joined via app before pay_dm was stored)
    await send_paid_dm(
        chat_id=user.telegram_id,
        tournament_title=tournament.title,
        date=tournament.date,
        start_time=tournament.start_time or "",
        venue_name=tournament.venue_name,
        venue_maps_url=venue_maps_url,
        entry_code=tournament.entry_code,
        lang=lang_of(user),
    )
    return {"ok": True, "edited": True, "sent_new": True}


# ── Receipts of payments by the club's link ─────────────────────


class ReceiptBody(BaseModel):
    telegram_id: int
    file_id: Annotated[str, Field(max_length=255)]
    file_kind: Literal["photo", "document"]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    text: Annotated[str, Field(max_length=20_000)]


class ReceiptGameBody(BaseModel):
    telegram_id: int
    receipt_id: int
    tournament_id: int


class PaidClaimBody(BaseModel):
    telegram_id: int
    tournament_code: str


class ReceiptDecisionBody(BaseModel):
    telegram_id: int
    receipt_id: int
    action: Literal["accept", "reject", "undo"]


async def _bot_user(db: AsyncSession, telegram_id: int) -> User:
    user = await UserRepository(db).get_by_telegram_id(telegram_id)
    use_user_language(user)
    if user is None:
        raise HTTPException(
            status_code=404, detail=tr("Сначала откройте приложение и запишитесь на игру.")
        )
    return user


async def _receipt_answer(db: AsyncSession, user: User, outcome: receipts.Outcome) -> dict:
    lang = lang_of(user)
    await db.commit()
    if outcome.paid:  # Telegram may be slow: after the commit, holding no locks
        user_id, tournament_id = outcome.paid
        await edit_tournament_pay_dm_to_paid(
            db, user_id=user_id, tournament_id=tournament_id, or_send=False
        )
    return {
        "text": outcome.text,
        "buttons": [{"text": label, "data": data} for label, data in outcome.choices],
        "language": lang,
    }


@router.post("/receipts")
async def receive_receipt(
    body: ReceiptBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A player sent the bot a picture or a PDF; ``text`` is what the bot read on it."""
    user = await _bot_user(db, body.telegram_id)
    file = receipts.SentFile(body.file_id, body.file_kind, body.sha256, body.text)
    return await _receipt_answer(db, user, await receipts.submit(db, user, file))


@router.post("/receipts/paid")
async def claim_paid(
    body: PaidClaimBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """«Я оплатил» under the message about the sign-up."""
    return await _about_the_fee(db, body, receipts.claim)


@router.post("/receipts/cash")
async def choose_cash(
    body: PaidClaimBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """«Наличными на месте» under the message about the sign-up."""
    return await _about_the_fee(db, body, receipts.pay_in_cash)


async def _about_the_fee(db: AsyncSession, body: PaidClaimBody, action: Callable) -> dict:
    user = await _bot_user(db, body.telegram_id)
    tournament = await TournamentRepository(db).get_by_code(body.tournament_code.upper())
    if tournament is None:
        raise HTTPException(status_code=404, detail=tr("Турнир не найден"))
    try:
        outcome = await action(db, user, tournament)
    except receipts.ReceiptError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return await _receipt_answer(db, user, outcome)


@router.post("/receipts/game")
async def choose_receipt_game(
    body: ReceiptGameBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user = await _bot_user(db, body.telegram_id)
    try:
        outcome = await receipts.choose_game(db, user, body.receipt_id, body.tournament_id)
    except receipts.ReceiptError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return await _receipt_answer(db, user, outcome)


@router.post("/receipts/decide")
async def decide_receipt(
    body: ReceiptDecisionBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user = await _bot_user(db, body.telegram_id)
    try:
        outcome = await receipts.decide(db, user, body.receipt_id, body.action)
    except receipts.ReceiptError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return await _receipt_answer(db, user, outcome)


# ── Wallet reconciliation (audit / pre-ledger preflight) ────────


@router.get("/wallet-reconcile/summary")
async def wallet_reconcile_summary(
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Aggregate health snapshot: total wallets, mismatches, total drift."""
    return await wallet_summary(db)


@router.get("/wallet-reconcile/mismatches")
async def wallet_reconcile_mismatches(
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Detailed per-user mismatch report — for forensic audits."""
    rows = await find_mismatches(db)
    return {
        "count": len(rows),
        "items": [
            {
                "user_id": m.user_id,
                "stored_balance": m.stored_balance,
                "computed_balance": m.computed_balance,
                "diff": m.diff,
            }
            for m in rows
        ],
    }


# ── Tournament cancel refund ───────────────────────────────────
# Kept here for backwards-compat with the former payments-service
# ``/api/v1/internal/refund-tournament-on-cancel`` URL.
# New code calls ``refund_tournament_on_cancel_inline`` directly inside
# the same transaction as the cancel.


class _RefundTournamentOnCancelBody(BaseModel):
    tournament_id: int


@router.post("/refund-tournament-on-cancel")
async def refund_tournament_on_cancel(
    body: _RefundTournamentOnCancelBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    credited = await refund_tournament_on_cancel_inline(db, body.tournament_id)
    return {"status": "ok", "refunded_count": credited}


async def refund_tournament_on_cancel_inline(
    db: AsyncSession, tournament_id: int, actor_id: int | None = None
) -> int:
    """Return every fee, cash ones included, to the participants' balances.

    Returns count of refunded payments. Caller controls the transaction.
    """
    credited = await return_all_fees(
        db, tournament_id, f"Турнир отменён — возврат за турнир #{tournament_id}", actor_id
    )
    await db.flush()
    return credited
