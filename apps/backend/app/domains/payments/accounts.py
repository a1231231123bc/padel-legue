"""Which Ziina account a game's money goes to, and how players pay to it."""

from app.config import ZiinaAccount, settings
from app.models.tournament import Tournament


def game_account(tournament: Tournament) -> int:
    """The account the admin has chosen for the game; the first one by default."""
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
    if any(a.no == no for a in settings.ziina_ready):
        return None
    return next((a for a in settings.pay_accounts if a.no == no), None)


def pay_link(tournament: Tournament) -> str | None:
    account = link_account(tournament)
    return account.link if account else None
