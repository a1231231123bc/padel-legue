import logging

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import (
    get_current_user,
    require_organizer_or_admin,
    require_tournament_creator,
)
from app.domains.accounting.service import (
    fees_left,
    has_entries,
    lock_book,
    player_price_fils,
)
from app.domains.payments.accounts import pay_link
from app.domains.payments.services.leave_refund import (
    leave_money_text,
    refund_deadline_hours,
    refund_on_leave,
    refund_until,
)
from app.domains.payments.services.receipts import under_review
from app.domains.tournaments.level_groups import groups_of
from app.domains.tournaments.score import normalize_score
from app.i18n import DEFAULT_LANG, Msg, Text, join_lines, lang_of, normalize_lang, render, tr
from app.models.tournament import MatchStatus, ParticipantStatus, Tournament, TournamentStatus
from app.models.user import User, UserRole
from app.repositories.court import CourtRepository
from app.repositories.notification import NotificationRepository
from app.repositories.tournament import TournamentRepository
from app.repositories.user import UserRepository
from app.schemas.tournament import (
    AddRoundRequest,
    AnnouncementTextResponse,
    ManualParticipantAddRequest,
    MatchResponse,
    RepeatRoundRequest,
    ReplaceParticipantRequest,
    ScoreEntryRequest,
    SetLineupRequest,
    StartTournamentRequest,
    SubmitScoreRequest,
    TournamentCreate,
    TournamentDetailResponse,
    TournamentResponse,
    TournamentSetupRequest,
)
from app.services.notifications import enqueue_telegram_broadcast
from app.services.roster_notices import (
    invited_line,
    joined_line,
    left_line,
    notify_organizer,
    removed_line,
    replaced_line,
)
from app.services.telegram_notifications import (
    card_payments_enabled,
    default_announcement_intro,
    delete_telegram_message,
    format_pay_or_decline_dm,
    send_community_announcement,
    send_pay_or_decline_message,
    tournament_confirm_invite_deep_link,
    tournament_deep_link,
    tournament_pay_link,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _to_response(t, leaderboard=None, participants_paid: dict[int, bool] | None = None,
                 reviewing: set[int] | None = None) -> dict:
    """Convert ORM Tournament → dict for serialisation."""
    participants_sorted = sorted(t.participants, key=lambda participant: participant.id)
    confirmed_count = sum(
        1 for p in participants_sorted
        if p.status in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value)
    )
    waitlist_count = sum(
        1 for p in participants_sorted
        if p.status == ParticipantStatus.waitlisted.value
    )
    if participants_paid is not None:
        participants_data = [
            {
                'id': p.id,
                'user': p.user,
                'partner': p.partner,
                'seed': p.seed,
                'group_no': p.group_no,
                'status': p.status,
                'paid': participants_paid.get(p.user_id, False),
                'payment_review': p.user_id in (reviewing or ()),
                'pays_cash': p.pays_cash,
            }
            for p in participants_sorted
        ]
    else:
        participants_data = participants_sorted
    base = {
        'id': t.id,
        'title': t.title,
        'description': t.description,
        'format': t.format,
        'status': t.status,
        'date': t.date,
        'start_time': t.start_time,
        'venue_name': t.venue_name,
        'courts_count': t.courts_count,
        'court_numbers': t.court_numbers,
        'min_level': t.min_level,
        'max_level': t.max_level,
        'format_settings': t.format_settings or {},
        'payment_link': pay_link(t),
        'refund_deadline_hours': refund_deadline_hours(t),
        'refund_until': refund_until(t),
        'level_groups': groups_of(t),
        'max_participants': t.max_participants,
        'entry_code': t.entry_code,
        'announced': t.community_announcement_message_id is not None,
        'created_at': t.created_at,
        'completed_at': t.completed_at,
        'champion_user_ids': t.champion_user_ids,
        'organizer': t.organizer,
        'participant_count': confirmed_count,
        'waitlist_count': waitlist_count,
        'participants': participants_data,
        # Always include matches once they exist — the frontend uses this
        # list to render the "Матчи" tab. Pre-2026-05 we only populated it
        # when a leaderboard was passed (i.e. completed tournaments), which
        # left active tournaments without a visible bracket.
        'matches': t.matches or [],
    }
    if leaderboard is not None:
        base['leaderboard'] = leaderboard
    return base


def _participant_telegram_ids(tournament) -> list[int]:
    ids: set[int] = set()
    if tournament.organizer and tournament.organizer.telegram_id and tournament.organizer.telegram_id > 0:
        ids.add(tournament.organizer.telegram_id)
    for participant in tournament.participants:
        if participant.user and participant.user.telegram_id and participant.user.telegram_id > 0:
            ids.add(participant.user.telegram_id)
    return list(ids)


def _participant_user_ids(tournament) -> list[int]:
    ids: set[int] = set()
    if tournament.organizer and tournament.organizer.id:
        ids.add(tournament.organizer.id)
    for participant in tournament.participants:
        if participant.user and participant.user.id:
            ids.add(participant.user.id)
    return list(ids)


def _can_moderate_tournament(current_user: User, tournament) -> bool:
    if tournament.organizer_id == current_user.id:
        return True
    return current_user.acting_role in {UserRole.admin.value, UserRole.superadmin.value}


def _has_tournament_price(tournament) -> bool:
    settings = tournament.format_settings or {}
    price = settings.get("participation_price_aed") or settings.get("participation_price")
    return isinstance(price, int | float) and price > 0


async def _refresh_community_announcement_if_exists(
    db: AsyncSession, tournament
) -> None:
    """Edit community announcement message with updated participant list if we have chat_id and message_id."""
    from app.services.telegram_notifications import refresh_community_announcement_for_tournament

    await refresh_community_announcement_for_tournament(db, tournament.id)


async def _notify_promoted_from_waitlist(
    *,
    db: AsyncSession,
    promoted_user,
    tournament,
) -> None:
    """Notify user promoted from waitlist. Pay-or-decline if tournament has price, else confirm."""
    confirm_link = tournament_confirm_invite_deep_link(tournament.entry_code)
    tg_id = promoted_user.telegram_id or 0
    if tg_id <= 0:
        return
    # Cash-only instance: a priced tournament is confirmed like a free one
    # (the player pays on site), so use the confirm flow below.
    if _has_tournament_price(tournament) and card_payments_enabled():
        price = player_price_fils(tournament, promoted_user.id) // 100
        time_str = (tournament.start_time or "")[:5]
        venue_line = ""
        if (tournament.venue_name or "").strip():
            court = await CourtRepository(db).get_by_name(tournament.venue_name or "")
            maps_url = court.maps_url if court else None
            venue_escaped = tournament.venue_name.strip().replace("<", "&lt;").replace(">", "&gt;")
            if maps_url and maps_url.strip():
                venue_line = f'📍 <a href="{maps_url.strip()}">{venue_escaped}</a>\n'
            else:
                venue_line = f"📍 {venue_escaped}\n"
        lang = lang_of(promoted_user)
        dm_text = (
            tr("🎉 Место освободилось: {title}!", lang, title=tournament.title) + "\n\n"
            + "📅 " + tr("{day} в {time}", lang, day=tournament.date, time=time_str) + "\n"
            + venue_line
            + tr("💰 Участие: {price} AED", lang, price=price) + "\n\n"
            + tr("Оплатите в приложении, чтобы занять место.", lang) + "\n"
            + tr("Если передумали — нажмите «Отказаться».", lang)
        )
        await NotificationRepository(db).create_many(
            user_ids=[promoted_user.id],
            type="tournament_waitlist_invited",
            title=Msg("🎉 Место освободилось: {title}", title=tournament.title),
            body=dm_text,
            link_url=tournament_pay_link(tournament.entry_code),
        )
        msg_id = await send_pay_or_decline_message(
            chat_id=tg_id,
            text=dm_text,
            entry_code=tournament.entry_code,
            lang=lang,
        )
        if msg_id:
            participant = next(
                (p for p in tournament.participants if p.user_id == promoted_user.id),
                None,
            )
            if participant:
                participant.pay_dm_message_id = msg_id
    else:
        await _notify(
            db=db,
            user_ids=[promoted_user.id],
            chat_ids=[tg_id],
            type="tournament_waitlist_invited",
            title=Msg("🎉 Место освободилось: {title}", title=tournament.title),
            body=Msg("Подтвердите участие в приложении!"),
            link_url=confirm_link,
            button_text=Msg("Подтвердить"),
        )


async def _post_departure(
    db: AsyncSession, tournament, line: Text, promoted, actor_id: int
) -> None:
    """Tell the organizer who left and, if a place was offered on, to whom."""
    lines: list[Text] = [line]
    if promoted and promoted.user:
        lines.append(invited_line(promoted.user))
    await notify_organizer(db, tournament, *lines, actor_id=actor_id)


async def _notify(
    *,
    db: AsyncSession,
    user_ids: list[int],
    chat_ids: list[int],
    type: str,
    title: Text,
    body: Text | None,
    link_url: str | None,
    button_text: Text = Msg("Открыть"),
) -> None:
    notifications = NotificationRepository(db)
    await notifications.create_many(
        user_ids=user_ids,
        type=type,
        title=title,
        body=body,
        link_url=link_url,
    )
    # Each player gets the message in their own language.
    by_lang: dict[str, list[int]] = {}
    known = {cid for cid in chat_ids if cid}
    if known:
        rows = await db.execute(
            select(User.telegram_id, User.language).where(User.telegram_id.in_(known))
        )
        langs = {tg: normalize_lang(lang) or DEFAULT_LANG for tg, lang in rows.all()}
    else:
        langs = {}
    for cid in known:
        by_lang.setdefault(langs.get(cid, DEFAULT_LANG), []).append(cid)
    # Telegram broadcasts go through the outbox — durable retries, no
    # need to wait for Telegram inline. Same DB transaction as the
    # Notification rows above, so either both land or neither.
    for lang, ids in by_lang.items():
        await enqueue_telegram_broadcast(
            db,
            chat_ids=ids,
            text=join_lines(lang, title, body),
            button_text=render(button_text, lang),
            button_url=link_url,
        )


async def _notify_finished(db: AsyncSession, tournament: Tournament) -> None:
    """The one message players get after the start: the final table is ready."""
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=_participant_telegram_ids(tournament),
        type="tournament_completed",
        title=Msg("🏁 Турнир завершен: {title}", title=tournament.title),
        body=Msg("Проверьте итоговую таблицу"),
        link_url=tournament_deep_link(tournament.entry_code),
        button_text=Msg("Открыть турнир"),
    )


# ── List ──────────────────────────────────────────────────────────────────────

@router.get('/', response_model=list[TournamentResponse])
async def list_tournaments(
    all: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournaments = await repo.list_all() if all else await repo.list_open()
    return [_to_response(t) for t in tournaments]


# ── Create ────────────────────────────────────────────────────────────────────

@router.post('/', response_model=TournamentResponse, status_code=status.HTTP_201_CREATED)
async def create_tournament(
    body: TournamentCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tournament_creator),
):
    repo = TournamentRepository(db)
    try:
        tournament = await repo.create(
            title=body.title,
            description=body.description,
            format=body.format,
            booking_date=body.date,
            start_time=body.start_time,
            organizer_id=current_user.id,
            venue_name=body.venue_name,
            courts_count=body.courts_count,
            min_level=body.min_level,
            max_level=body.max_level,
            format_settings=body.format_settings or {},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=[current_user.id],
        chat_ids=[current_user.telegram_id],
        type="tournament_created",
        title=Msg("🏆 Турнир создан: {title}", title=tournament.title),
        body=Msg("📅 {date} {time}\n🔑 Код: {code}", date=tournament.date, time=tournament.start_time[:5], code=tournament.entry_code),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    return _to_response(tournament)


@router.patch('/{tournament_id}', response_model=TournamentResponse)
async def update_tournament(
    tournament_id: int,
    body: TournamentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
        raise HTTPException(status_code=400, detail='Only draft or registration tournament can be edited')

    was_mixed = bool((tournament.format_settings or {}).get('mixed_pairs'))
    try:
        updated = await repo.update(
            tournament,
            title=body.title,
            description=body.description,
            format=body.format,
            booking_date=body.date,
            start_time=body.start_time,
            venue_name=body.venue_name,
            courts_count=body.courts_count,
            min_level=body.min_level,
            max_level=body.max_level,
            format_settings=body.format_settings or {},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Mixed pairs switched off before the start: the per-gender limit is
    # gone, so people waiting in line take the free places right away.
    if was_mixed and not (updated.format_settings or {}).get('mixed_pairs') \
            and updated.status == TournamentStatus.registration:
        promoted = await repo.fill_from_waitlist(updated)
        for p in promoted:
            if p.user:
                await _notify(
                    db=db,
                    user_ids=[p.user.id],
                    chat_ids=[p.user.telegram_id],
                    type='tournament_joined',
                    title=Msg('✅ Вы в турнире: {title}', title=updated.title),
                    body=Msg('📅 {date} {time}\nМесто освободилось, вы переведены из листа ожидания.', date=updated.date, time=updated.start_time[:5]),
                    link_url=tournament_deep_link(updated.entry_code),
                    button_text=Msg('Открыть турнир'),
                )
        await notify_organizer(
            db, updated, *(joined_line(p.user) for p in promoted if p.user)
        )
        if promoted:
            updated = await repo.get(tournament_id)
    await _refresh_community_announcement_if_exists(db, updated)
    return _to_response(updated)


@router.post('/announcement-text', response_model=AnnouncementTextResponse)
async def default_announcement_text(
    body: TournamentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tournament_creator),
):
    """Standard group announcement for these settings, to edit before saving."""
    court = await CourtRepository(db).get_by_name(body.venue_name or '')
    maps_url = court.maps_url if court else None
    # The language the group post will use, not that of this request.
    return {'text': default_announcement_intro(body, maps_url, lang_of(current_user))}


def _participants_enter_scores(tournament) -> bool:
    """Organizer allowed match participants to enter results themselves."""
    return (tournament.format_settings or {}).get('score_entry') == 'participants'


@router.put('/{tournament_id}/score-entry', response_model=TournamentResponse)
async def set_score_entry(
    tournament_id: int,
    body: ScoreEntryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Let players enter their own scores or stop it, also while the game is on."""
    tournament = await TournamentRepository(db).get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    # A new dict: SQLAlchemy does not see changes inside a JSON value.
    tournament.format_settings = {
        **(tournament.format_settings or {}), 'score_entry': body.score_entry,
    }
    await db.commit()
    return _to_response(tournament)


# ── Get detail ────────────────────────────────────────────────────────────────

@router.get('/by-code/{entry_code}', response_model=TournamentDetailResponse)
async def get_tournament_by_code(
    entry_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get_by_code(entry_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    await repo.maybe_auto_complete_if_overdue(tournament)
    leaderboard = repo.compute_leaderboard(tournament)

    participants_paid = await _participants_paid(db, tournament)

    reviewing = await under_review(db, tournament.id)
    return {
        **_to_response(
            tournament, leaderboard=leaderboard, participants_paid=participants_paid,
            reviewing=reviewing,
        ),
        # Only their own: a discount is between the player and the admins.
        'my_price_aed': player_price_fils(tournament, current_user.id) // 100 or None,
    }


async def _participants_paid(db: AsyncSession, tournament: Tournament) -> dict[int, bool] | None:
    """user_id -> the fee is settled, in the app or in the club's books. None: a free game."""
    if not _has_tournament_price(tournament):
        return None
    left = await fees_left(db, tournament)
    return {p.user_id: left.get(p.user_id, 1) == 0 for p in tournament.participants if p.user_id}


# Declared before '/{tournament_id}' so "champions" is not parsed as an id.
@router.get('/champions')
async def list_champions(
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Recently completed tournaments with their champions.

    Returns lightweight rows for the Hall of Fame ribbon: tournament title,
    date, format, champion player names. Sorted newest first.
    """
    result = await db.execute(
        text("""
        SELECT t.id, t.title, t.format::text, t.date, t.completed_at,
               t.champion_user_ids,
               t.entry_code
        FROM tournaments t
        WHERE t.status = 'completed' AND t.champion_user_ids IS NOT NULL
        ORDER BY t.completed_at DESC NULLS LAST
        LIMIT :lim
        """),
        {'lim': max(1, min(100, limit))},
    )
    rows = result.mappings().all()
    if not rows:
        return []

    user_ids: set[int] = set()
    for r in rows:
        for uid in (r['champion_user_ids'] or []):
            user_ids.add(int(uid))
    users_result = await db.execute(
        text('SELECT id, first_name, last_name, username, photo_url, level FROM users WHERE id = ANY(:ids)'),
        {'ids': list(user_ids)},
    )
    users_by_id = {u['id']: dict(u) for u in users_result.mappings().all()}

    out = []
    for r in rows:
        champs = [users_by_id.get(int(uid)) for uid in (r['champion_user_ids'] or []) if int(uid) in users_by_id]
        out.append({
            'tournament_id': r['id'],
            'title': r['title'],
            'format': r['format'],
            'date': r['date'],
            'completed_at': r['completed_at'].isoformat() if r['completed_at'] else None,
            'entry_code': r['entry_code'],
            'champions': champs,
        })
    return out


@router.get('/{tournament_id}', response_model=TournamentDetailResponse)
async def get_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    await repo.maybe_auto_complete_if_overdue(tournament)
    leaderboard = repo.compute_leaderboard(tournament)

    participants_paid = await _participants_paid(db, tournament)

    reviewing = await under_review(db, tournament.id)
    return {
        **_to_response(
            tournament, leaderboard=leaderboard, participants_paid=participants_paid,
            reviewing=reviewing,
        ),
        # Only their own: a discount is between the player and the admins.
        'my_price_aed': player_price_fils(tournament, current_user.id) // 100 or None,
    }


# ── Open registration ─────────────────────────────────────────────────────────

@router.post('/{tournament_id}/open', response_model=TournamentResponse)
async def open_registration(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.draft:
        raise HTTPException(status_code=400, detail='Tournament is not in draft status')
    tournament = await repo.set_status(tournament, TournamentStatus.registration)
    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=_participant_telegram_ids(tournament),
        type="tournament_registration_open",
        title=Msg("🟢 Открыта регистрация: {title}", title=tournament.title),
        body=Msg("📅 {date} {time}\n🔑 Код: {code}", date=tournament.date, time=tournament.start_time[:5], code=tournament.entry_code),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    if await UserRepository(db).community_chat(tournament.organizer) is None:
        logger.warning("No community chat linked, tournament %s not announced", tournament.id)
    else:
        await _announce(db, tournament)
    return _to_response(tournament)


async def _announce(db: AsyncSession, tournament: Tournament) -> bool:
    """Post the game to the organizer's community chat, or to the club's shared one."""
    org = tournament.organizer
    chat = await UserRepository(db).community_chat(org)
    if chat is None:
        return False
    repo = TournamentRepository(db)
    court = await CourtRepository(db).get_by_name(tournament.venue_name or "")
    msg_id = await send_community_announcement(
        chat_id=chat[0],
        tournament=tournament,
        deep_link=tournament_deep_link(tournament.entry_code),
        message_thread_id=chat[1],
        participants_count=await repo.count_participants(tournament.id),
        venue_maps_url=court.maps_url if court else None,
        participant_names=await repo.get_confirmed_participant_names(tournament.id),
        waitlist_names=await repo.get_waitlisted_participant_names(tournament.id),
        lang=lang_of(org),
    )
    if not msg_id:
        return False
    tournament.community_announcement_message_id = msg_id
    await db.commit()
    return True


@router.post('/{tournament_id}/announce', response_model=TournamentResponse)
async def announce_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Post an already open game to the group; a new post replaces the previous one.

    Only the latest post follows the roster, so an old one would show a stale list.
    """
    tournament = await TournamentRepository(db).get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.registration:
        raise HTTPException(status_code=400, detail=tr('Анонс можно отправить, пока открыта запись'))
    chat = await UserRepository(db).community_chat(tournament.organizer)
    if chat is None:
        raise HTTPException(status_code=409, detail=tr('Группа не подключена. Добавьте в неё бота.'))
    previous = tournament.community_announcement_message_id
    if not await _announce(db, tournament):
        raise HTTPException(status_code=502, detail=tr('Telegram не принял анонс. Попробуйте ещё раз.'))
    if previous:
        await delete_telegram_message(chat_id=chat[0], message_id=previous)
    return _to_response(tournament)


# ── Join by entry code ────────────────────────────────────────────────────────

@router.post('/join/{entry_code}', response_model=TournamentResponse)
async def join_tournament(
    entry_code: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    court_repo = CourtRepository(db)
    notif_repo = NotificationRepository(db)
    tournament = await repo.get_by_code(entry_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    try:
        participant = await repo.join(tournament, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament.id)  # type: ignore[arg-type]
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    is_waitlisted = participant.status == ParticipantStatus.waitlisted.value

    if is_waitlisted:
        await _notify(
            db=db,
            user_ids=[current_user.id],
            chat_ids=[current_user.telegram_id],
            type="tournament_waitlisted",
            title=Msg("⏳ Вы в листе ожидания: {title}", title=tournament.title),
            body=Msg("📅 {date} {time}\nМы уведомим, когда место освободится.", date=tournament.date, time=tournament.start_time[:5]),
            link_url=deep_link,
            button_text=Msg("Открыть турнир"),
        )
    else:
        # Paid tournament: send pay-or-decline DM so we can edit it to "Оплачено" after payment
        if _has_tournament_price(tournament) and current_user.telegram_id and current_user.telegram_id > 0:
            price = player_price_fils(tournament, current_user.id) // 100
            court = await court_repo.get_by_name(tournament.venue_name or "")
            venue_maps_url = court.maps_url if court else None
            dm_text = format_pay_or_decline_dm(
                tournament_title=tournament.title,
                date=tournament.date,
                start_time=tournament.start_time or "",
                price_aed=price,
                venue_name=tournament.venue_name,
                venue_maps_url=venue_maps_url,
                by_link=pay_link(tournament) is not None,
                lang=lang_of(current_user),
            )
            await notif_repo.create_many(
                user_ids=[current_user.id],
                type="tournament_join_pay",
                title=Msg("✅ Вы записались на {title}", title=tournament.title),
                body=dm_text,
                link_url=tournament_pay_link(tournament.entry_code),
            )
            msg_id = await send_pay_or_decline_message(
                chat_id=current_user.telegram_id,
                text=dm_text,
                entry_code=tournament.entry_code,
                pay_link=pay_link(tournament),
                lang=lang_of(current_user),
            )
            if msg_id:
                participant.pay_dm_message_id = msg_id
        else:
            await _notify(
                db=db,
                user_ids=[current_user.id],
                chat_ids=[current_user.telegram_id],
                type="tournament_joined",
                title=Msg("✅ Вы зарегистрированы: {title}", title=tournament.title),
                body=Msg("📅 {date} {time}\n🔑 Код: {code}", date=tournament.date, time=tournament.start_time[:5], code=tournament.entry_code),
                link_url=deep_link,
                button_text=Msg("Открыть турнир"),
            )
    await notify_organizer(db, tournament, joined_line(current_user, waitlisted=is_waitlisted), actor_id=current_user.id)
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


@router.post('/{tournament_id}/leave', response_model=TournamentResponse)
async def leave_tournament(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    try:
        money = await refund_on_leave(db, tournament, current_user.id)
        promoted = await repo.leave(tournament, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=[current_user.id],
        chat_ids=[current_user.telegram_id],
        type="tournament_left",
        title=Msg("↩️ Вы вышли из турнира: {title}", title=tournament.title),
        body=leave_money_text(money),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    await _post_departure(db, tournament, left_line(current_user), promoted, current_user.id)
    if promoted and promoted.user and promoted.user.telegram_id:
        await _notify_promoted_from_waitlist(
            db=db,
            promoted_user=promoted.user,
            tournament=tournament,
        )
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


# ── Setup before start (level groups, fixed pairs) ────────────────────────────

@router.put('/{tournament_id}/setup', response_model=TournamentResponse)
async def set_tournament_setup(
    tournament_id: int,
    body: TournamentSetupRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Split players into level groups and/or choose fixed pairs by hand."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.set_setup(tournament, groups=body.groups, pairs=body.pairs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_response(tournament)


# ── Start tournament ──────────────────────────────────────────────────────────

@router.post('/{tournament_id}/start', response_model=TournamentDetailResponse)
async def start_tournament(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    body: StartTournamentRequest | None = Body(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if body and body.court_numbers is not None:
        if len(body.court_numbers) != tournament.courts_count:
            raise HTTPException(
                status_code=400,
                detail=f'court_numbers must have {tournament.courts_count} items (courts_count)',
            )
        tournament.court_numbers = body.court_numbers
        await db.flush()
    try:
        tournament = await repo.start(tournament)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=_participant_telegram_ids(tournament),
        type="tournament_started",
        title=Msg("🚀 Турнир начался: {title}", title=tournament.title),
        body=Msg("🎾 Проверьте матчи и вносите результаты"),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    leaderboard = repo.compute_leaderboard(tournament)
    return _to_response(tournament, leaderboard=leaderboard)


# ── Close registration (skip matches, go straight to completed) ─────────────

@router.post('/{tournament_id}/close-registration', response_model=TournamentResponse)
async def close_registration(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Close registration AND start the tournament (generate the bracket).

    Pre-2026-05 this used to flip status straight to ``completed`` without
    generating any matches — that turned out to be a footgun: organizers
    pressing "Закрыть регистрацию" expected the tournament to start, not
    to end. Now it's a thin alias of ``/start``.
    """
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.registration:
        raise HTTPException(status_code=400, detail='Only registration tournament can be closed')

    try:
        tournament = await repo.start(tournament)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=_participant_telegram_ids(tournament),
        type="tournament_started",
        title=Msg("🎾 Турнир «{title}» начался!", title=tournament.title),
        body=Msg("Сетка сформирована. Открой турнир — посмотри свой матч."),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    return _to_response(tournament)


# ── Cancel tournament ────────────────────────────────────────────────────────

@router.post('/{tournament_id}/cancel', response_model=TournamentResponse)
async def cancel_tournament(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status in (TournamentStatus.completed, TournamentStatus.cancelled):
        raise HTTPException(status_code=400, detail='Tournament cannot be cancelled')

    # One transaction: if the money can't be returned, the game is not cancelled.
    from app.routers.internal import refund_tournament_on_cancel_inline
    credited = await refund_tournament_on_cancel_inline(db, tournament.id, current_user.id)
    tournament = await repo.set_status(tournament, TournamentStatus.cancelled)
    logger.info("Tournament %s cancelled: returned %s fees", tournament.id, credited)
    deep_link = tournament_deep_link(tournament.entry_code)

    body_msg = (
        Msg("Если вы оплачивали участие — средства возвращены на баланс в приложении.")
        if credited
        else None
    )
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=_participant_telegram_ids(tournament),
        type="tournament_cancelled",
        title=Msg("⛔ Турнир отменен: {title}", title=tournament.title),
        body=body_msg,
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    return _to_response(tournament)


@router.delete('/{tournament_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Erase a tournament in any status, as if it never took place.

    Players of an unfinished one are told it is cancelled and get card payments
    back; results already counted are taken out of the players' ratings.
    Everything happens in one transaction: a failed refund keeps the tournament.
    """
    repo = TournamentRepository(db)
    await lock_book(db, tournament_id)  # before the game itself, as when a player leaves
    tournament = await repo.get_for_update(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    # Unless it is over, deleting returns the fees taken from balances.
    if await has_entries(
        db, tournament_id, besides_balance_fees=tournament.status != TournamentStatus.completed
    ):
        raise HTTPException(
            status_code=409,
            detail=tr("У этой игры есть записи в бухгалтерии. Сначала удалите их там."),
        )

    refunded = 0
    if tournament.status != TournamentStatus.completed:
        from app.routers.internal import refund_tournament_on_cancel_inline
        refunded = await refund_tournament_on_cancel_inline(db, tournament.id)
    if tournament.status in (TournamentStatus.registration, TournamentStatus.active):
        await _notify(
            db=db,
            user_ids=_participant_user_ids(tournament),
            chat_ids=_participant_telegram_ids(tournament),
            type="tournament_cancelled",
            title=Msg("⛔ Турнир отменен: {title}", title=tournament.title),
            body=Msg(
                "Если вы оплачивали участие — средства возвращены на баланс в приложении."
            ) if refunded else None,
            link_url=None,  # the page is gone
        )
    await repo.revert_player_stats(tournament)
    logger.info(
        "Tournament %s (%s) deleted by user %s, refunded %s",
        tournament.id, tournament.status.value, current_user.id, refunded,
    )
    await repo.delete(tournament)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── Complete tournament ──────────────────────────────────────────────────────

@router.post('/{tournament_id}/complete', response_model=TournamentResponse)
async def complete_tournament(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.active:
        raise HTTPException(status_code=400, detail='Only active tournament can be completed')
    playable_matches = [
        match for match in tournament.matches
        if (
            match.team1_player1_id is not None
            and match.team1_player2_id is not None
            and match.team2_player1_id is not None
            and match.team2_player2_id is not None
        )
    ]
    if not playable_matches:
        raise HTTPException(status_code=400, detail='Tournament has no matches')
    if any(match.status != MatchStatus.completed for match in playable_matches):
        raise HTTPException(status_code=400, detail='Not all matches are completed yet')

    tournament = await repo.set_status(tournament, TournamentStatus.completed)
    await _notify_finished(db, tournament)
    return _to_response(tournament)


@router.post('/{tournament_id}/finish-after-round', response_model=TournamentDetailResponse)
async def finish_after_current_round(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Organizer ends the tournament early: the round being played now is the last."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament, last_round = await repo.finish_after_current_round(tournament)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=tr(str(exc)))

    if tournament.status == TournamentStatus.completed:
        await _notify_finished(db, tournament)
    else:
        # Mid-game news stays in the app; the bot writes only at start and end.
        await _notify(
            db=db,
            user_ids=_participant_user_ids(tournament),
            chat_ids=[],
            type="tournament_last_round",
            title=Msg("⏱ Последний раунд: {title}", title=tournament.title),
            body=Msg("Организатор завершает турнир после раунда {n}", n=last_round),
            link_url=tournament_deep_link(tournament.entry_code),
        )
    leaderboard = repo.compute_leaderboard(tournament)
    return _to_response(tournament, leaderboard=leaderboard)


@router.post('/{tournament_id}/finish-now', response_model=TournamentDetailResponse)
async def finish_now(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """End the game although its last round was not played: those matches are dropped."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.finish_without_unplayed(tournament)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=tr(str(exc)))
    await _notify_finished(db, tournament)
    return _to_response(tournament, leaderboard=repo.compute_leaderboard(tournament))


@router.post('/{tournament_id}/add-round', response_model=TournamentDetailResponse)
async def add_round(
    tournament_id: int,
    body: AddRoundRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Mexicano, King of Court, Escalera, Americano: one more round, drawn by the format."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.add_round(tournament, total=body.total, group_no=body.group_no)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=tr(str(exc)))
    return _to_response(tournament, leaderboard=repo.compute_leaderboard(tournament))


@router.post('/{tournament_id}/repeat-round', response_model=TournamentDetailResponse)
async def repeat_round(
    tournament_id: int,
    body: RepeatRoundRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Fixed pairs: add one more round with the matches of an earlier one."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.repeat_round(
            tournament, round_no=body.round, last_round=body.last_round, group_no=body.group_no
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=tr(str(exc)))
    return _to_response(tournament, leaderboard=repo.compute_leaderboard(tournament))


@router.put('/{tournament_id}/rounds/{round_no}/lineup', response_model=TournamentDetailResponse)
async def set_lineup(
    tournament_id: int,
    round_no: int,
    body: SetLineupRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    """Organizer changes by hand who plays whom in the round being played."""
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.set_lineup(
            tournament,
            round_no=round_no,
            group_no=body.group_no,
            matches=body.matches,
            drop_score_ids=set(body.drop_score_ids),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=tr(str(exc)))
    return _to_response(tournament, leaderboard=repo.compute_leaderboard(tournament))


@router.post('/{tournament_id}/participants/{user_id}/kick', response_model=TournamentResponse)
async def kick_participant(
    tournament_id: int,
    user_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
        raise HTTPException(status_code=400, detail='Kick is allowed only before tournament start')
    if user_id == tournament.organizer_id:
        raise HTTPException(status_code=400, detail='Organizer cannot be removed')

    participant = next((p for p in tournament.participants if p.user_id == user_id), None)
    if not participant:
        raise HTTPException(status_code=404, detail='Participant not found')
    removed_user = participant.user

    try:
        money = await refund_on_leave(db, tournament, user_id, removed_by=current_user.id)
        promoted = await repo.kick_participant(tournament, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    if removed_user:
        await _notify(
            db=db,
            user_ids=[removed_user.id],
            chat_ids=[removed_user.telegram_id],
            type="tournament_participant_kicked",
            title=Msg("⛔ Вы исключены из турнира: {title}", title=tournament.title),
            body=leave_money_text(money),
            link_url=deep_link,
            button_text=Msg("Открыть турнир"),
        )

    if removed_user:
        await _post_departure(db, tournament, removed_line(removed_user), promoted, current_user.id)
    if promoted and promoted.user and promoted.user.telegram_id:
        await _notify_promoted_from_waitlist(
            db=db,
            promoted_user=promoted.user,
            tournament=tournament,
        )
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


@router.post('/{tournament_id}/participants/{user_id}/replace', response_model=TournamentResponse)
async def replace_participant(
    tournament_id: int,
    user_id: int,
    payload: ReplaceParticipantRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    user_repo = UserRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status not in {TournamentStatus.draft, TournamentStatus.registration}:
        raise HTTPException(status_code=400, detail='Replace is allowed only before tournament start')
    if user_id == tournament.organizer_id:
        raise HTTPException(status_code=400, detail='Organizer cannot be replaced')

    if payload.new_user_id is None and not payload.new_username:
        raise HTTPException(status_code=400, detail='Provide new_user_id or new_username')

    participant = next((p for p in tournament.participants if p.user_id == user_id), None)
    if not participant:
        raise HTTPException(status_code=404, detail='Participant not found')
    old_user = participant.user

    replacement_user = None
    if payload.new_user_id is not None:
        replacement_user = await user_repo.get_by_id(payload.new_user_id)
    elif payload.new_username:
        replacement_user = await user_repo.get_by_username(payload.new_username)
    if not replacement_user:
        raise HTTPException(status_code=404, detail='Replacement user not found')
    if not replacement_user.is_active:
        raise HTTPException(status_code=400, detail='Replacement user is disabled')

    try:
        await refund_on_leave(db, tournament, user_id, removed_by=current_user.id)
        await repo.replace_participant(tournament, user_id, replacement_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    if old_user:
        await _notify(
            db=db,
            user_ids=[old_user.id],
            chat_ids=[old_user.telegram_id],
            type="tournament_participant_replaced",
            title=Msg("♻️ Вас заменили в турнире: {title}", title=tournament.title),
            body=Msg("Новый участник: {name}", name=replacement_user.first_name),
            link_url=deep_link,
            button_text=Msg("Открыть турнир"),
        )
    await _notify(
        db=db,
        user_ids=[replacement_user.id],
        chat_ids=[replacement_user.telegram_id],
        type="tournament_participant_replaced",
        title=Msg("✅ Вы добавлены в турнир: {title}", title=tournament.title),
        body=Msg("Код: {code}", code=tournament.entry_code),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    await notify_organizer(db, tournament, replaced_line(old_user, replacement_user), actor_id=current_user.id)
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


@router.post('/{tournament_id}/participants/manual', response_model=TournamentResponse)
async def add_manual_participant(
    tournament_id: int,
    payload: ManualParticipantAddRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_organizer_or_admin),
):
    repo = TournamentRepository(db)
    user_repo = UserRepository(db)

    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Not the organizer')

    if payload.user_id is not None:
        manual_user = await user_repo.get_by_id(payload.user_id)
        if manual_user is None:
            raise HTTPException(status_code=404, detail='User not found')
    else:
        manual_user, _ = await user_repo.get_or_create_manual_participant(
            username=payload.username,
            name=payload.name,
            level=payload.level,
        )
    if not manual_user.is_active:
        raise HTTPException(status_code=400, detail='User is disabled')

    try:
        await repo.add_participant_manual(tournament, manual_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    await notify_organizer(db, tournament, joined_line(manual_user), actor_id=current_user.id)

    if manual_user.telegram_id > 0:
        await _notify(
            db=db,
            user_ids=[manual_user.id],
            chat_ids=[manual_user.telegram_id],
            type="tournament_joined",
            title=Msg("✅ Вы добавлены в турнир: {title}", title=tournament.title),
            body=Msg("📅 {date} {time}\n🔑 Код: {code}", date=tournament.date, time=tournament.start_time[:5], code=tournament.entry_code),
            link_url=deep_link,
            button_text=Msg("Открыть турнир"),
        )

    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


# ── Waitlist confirm / decline ────────────────────────────────────────────────

@router.post('/{tournament_id}/waitlist/confirm', response_model=TournamentResponse)
async def confirm_waitlist(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    try:
        await repo.confirm_waitlist(tournament, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=[current_user.id],
        chat_ids=[current_user.telegram_id],
        type="tournament_joined",
        title=Msg("✅ Вы зарегистрированы: {title}", title=tournament.title),
        body=Msg("📅 {date} {time}\n🔑 Код: {code}", date=tournament.date, time=tournament.start_time[:5], code=tournament.entry_code),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    await notify_organizer(db, tournament, joined_line(current_user), actor_id=current_user.id)
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


@router.post('/{tournament_id}/waitlist/decline', response_model=TournamentResponse)
async def decline_waitlist(
    tournament_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    try:
        money = await refund_on_leave(db, tournament, current_user.id)
        promoted = await repo.decline_waitlist(tournament, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    deep_link = tournament_deep_link(tournament.entry_code)
    await _notify(
        db=db,
        user_ids=[current_user.id],
        chat_ids=[current_user.telegram_id],
        type="tournament_left",
        title=Msg("↩️ Вы отклонили приглашение: {title}", title=tournament.title),
        body=leave_money_text(money),
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    await _post_departure(db, tournament, left_line(current_user), promoted, current_user.id)
    if promoted and promoted.user and promoted.user.telegram_id:
        await _notify_promoted_from_waitlist(
            db=db,
            promoted_user=promoted.user,
            tournament=tournament,
        )
    await _refresh_community_announcement_if_exists(db, tournament)
    return _to_response(tournament)


# ── Walkover (organizer only) ────────────────────────────────────────────────


class _WalkoverRequest(BaseModel):
    winner_team: int


@router.post('/{tournament_id}/matches/{match_id}/walkover', response_model=MatchResponse)
async def declare_walkover(
    tournament_id: int,
    match_id: int,
    body: _WalkoverRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Declare a walkover when one side didn't show up.

    Organiser-only. The winning team takes the match without a score and the
    bracket advances normally. Walkover matches are excluded from the
    leaderboard's set-difference stats.
    """
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if not _can_moderate_tournament(current_user, tournament):
        raise HTTPException(status_code=403, detail='Only organizer or admin can declare walkover')

    match = await repo.get_match(match_id)
    if not match or match.tournament_id != tournament_id:
        raise HTTPException(status_code=404, detail='Match not found')

    initial_status = tournament.status
    try:
        match = await repo.walkover(
            match, winner_team=body.winner_team, submitter_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    refreshed_tournament = await repo.get(tournament_id)
    if (
        refreshed_tournament
        and initial_status == TournamentStatus.active
        and refreshed_tournament.status == TournamentStatus.completed
    ):
        await _notify_finished(db, refreshed_tournament)
    return MatchResponse.model_validate(match) if refreshed_tournament else None


# ── Submit match score ────────────────────────────────────────────────────────

@router.post('/{tournament_id}/matches/{match_id}/score', response_model=MatchResponse)
async def submit_score(
    tournament_id: int,
    match_id: int,
    body: SubmitScoreRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    match = await repo.get_match(match_id)
    if not match or match.tournament_id != tournament_id:
        raise HTTPException(status_code=404, detail='Match not found')

    is_moderator = _can_moderate_tournament(current_user, tournament)
    match_player_ids = {
        match.team1_player1_id, match.team1_player2_id,
        match.team2_player1_id, match.team2_player2_id,
    }
    if not is_moderator and not (
        _participants_enter_scores(tournament) and current_user.id in match_player_ids
    ):
        raise HTTPException(status_code=403, detail='Only organizer or admin can submit score')

    initial_status = tournament.status
    try:
        score_team1, score_team2 = normalize_score(
            body.score_team1, body.score_team2, body.winner_team
        )
        match = await repo.submit_score(
            match,
            submitter_id=current_user.id,
            score_team1=score_team1,
            score_team2=score_team2,
            winner_team=body.winner_team,
            force_complete=True,
            allow_correction=is_moderator,
            redraw_next=body.redraw_next and is_moderator,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    deep_link = tournament_deep_link(tournament.entry_code)
    # Shown in the app only: a bot message per score is ~30 a player an evening.
    await _notify(
        db=db,
        user_ids=_participant_user_ids(tournament),
        chat_ids=[],
        type="match_completed",
        title=(
            Msg("✅ Организатор внес результат матча в турнире {title}", title=tournament.title)
            if is_moderator
            else Msg(
                "✅ {name} внес(ла) результат матча в турнире {title}",
                name=current_user.full_name,
                title=tournament.title,
            )
        ),
        body=None,
        link_url=deep_link,
        button_text=Msg("Открыть турнир"),
    )
    refreshed_tournament = await repo.get(tournament_id)
    if (
        refreshed_tournament
        and initial_status == TournamentStatus.active
        and refreshed_tournament.status == TournamentStatus.completed
    ):
        await _notify_finished(db, refreshed_tournament)
    return match


# ── Hall of fame & H2H ────────────────────────────────────────────────────────


@router.get('/h2h/{user_id}', response_model=dict)
async def head_to_head(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Personal head-to-head between current_user and user_id.

    Counts only completed, non-walkover matches in any tournament where they
    were on opposite teams.
    """
    me = current_user.id
    result = await db.execute(
        text("""
        WITH played AS (
            SELECT
              CASE WHEN :me IN (m.team1_player1_id, m.team1_player2_id) THEN 1 ELSE 2 END AS my_team,
              m.winner_team
            FROM tournament_matches m
            WHERE m.status = 'completed'
              AND m.is_walkover = false
              AND :me IN (m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id)
              AND :other IN (m.team1_player1_id, m.team1_player2_id, m.team2_player1_id, m.team2_player2_id)
              AND (
                   (:me IN (m.team1_player1_id, m.team1_player2_id) AND :other IN (m.team2_player1_id, m.team2_player2_id))
                OR (:me IN (m.team2_player1_id, m.team2_player2_id) AND :other IN (m.team1_player1_id, m.team1_player2_id))
              )
        )
        SELECT
          COUNT(*) FILTER (WHERE my_team = winner_team) AS wins,
          COUNT(*) FILTER (WHERE my_team <> winner_team) AS losses,
          COUNT(*) AS total
        FROM played
        """),
        {'me': me, 'other': user_id},
    )
    row = result.mappings().first()
    return {
        'me': me,
        'other': user_id,
        'wins': int(row['wins'] or 0),
        'losses': int(row['losses'] or 0),
        'total': int(row['total'] or 0),
    }

