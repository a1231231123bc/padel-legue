"""Which Ziina account a game's money goes to, and how players pay to it."""

import re
from dataclasses import replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import ZiinaAccount, settings
from app.models.tournament import Tournament

# Only Ziina's own pages: players enter their cards there.
PAYMENT_LINK = re.compile(r"https://(?:pay\.|www\.)?ziina\.com/[^\s/?#]+(?:[/?#]\S*)?")
MAX_LINK_LENGTH = 300
MAX_RECENT = 8


def is_payment_link(link: object) -> bool:
    return (
        isinstance(link, str)
        and len(link) <= MAX_LINK_LENGTH
        and PAYMENT_LINK.fullmatch(link) is not None
    )


def _handle(link: str) -> str:
    """Whose page it is: https://pay.ziina.com/<handle>/<payment>."""
    return link.split("/")[3].split("?")[0].lower() if link.count("/") > 2 else ""


def own_link(tournament: Tournament) -> str:
    """The link the admin has put into this very game."""
    link = (tournament.format_settings or {}).get("payment_link")
    return link if is_payment_link(link) else ""


def game_account(tournament: Tournament) -> int:
    """The account the game's money goes to: the owner of the game's own link, else
    the one the admin has chosen, else the first one."""
    if link := own_link(tournament):
        for account in settings.ziina_accounts:
            if account.link and _handle(account.link) == _handle(link):
                return account.no
    chosen = (tournament.format_settings or {}).get("ziina_account")
    if chosen:
        return int(chosen)
    accounts = settings.pay_accounts
    return accounts[0].no if accounts else 1


def link_account(tournament: Tournament) -> ZiinaAccount | None:
    """The account players of this game pay to by its link, sending the bot a receipt.

    None: cash only, or the card is charged in the app through the Ziina API.
    """
    no = game_account(tournament)
    account = next((a for a in settings.ziina_accounts if a.no == no), None)
    if link := own_link(tournament):
        if account is None:
            payee = {1: settings.ziina_payee, 2: settings.ziina_2_payee}.get(no, "")
            account = ZiinaAccount(no, settings.ziina_name(no), "", "", payee=payee.strip())
        return replace(account, link=link)
    if account is None or not account.link or account in settings.ziina_ready:
        return None
    return account


def pay_link(tournament: Tournament) -> str | None:
    account = link_account(tournament)
    return account.link if account else None


def fee_accounts(tournament: Tournament) -> list[ZiinaAccount]:
    """Where a fee for the game can come besides cash, the game's own account first."""
    accounts = {a.no: a for a in settings.pay_accounts}
    if own := link_account(tournament):
        accounts.setdefault(own.no, own)
    return sorted(accounts.values(), key=lambda a: a.no != game_account(tournament))


async def recent_links(db: AsyncSession) -> list[dict[str, Any]]:
    """Links used in the latest games, named after the last game with each."""
    link = Tournament.format_settings["payment_link"].as_string()
    games = await db.scalars(
        select(Tournament).where(link.is_not(None)).order_by(Tournament.id.desc()).limit(200)
    )
    found: dict[str, dict[str, Any]] = {}
    for t in games:
        if (url := own_link(t)) and url not in found:
            price = (t.format_settings or {}).get("participation_price_aed")
            found[url] = {"link": url, "title": t.title, "price_aed": price}
    return list(found.values())[:MAX_RECENT]
