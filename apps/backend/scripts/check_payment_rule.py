"""Pavel's hard rule (23 Dec 2026): in a paid game with a payment link the bot
offers a player BOTH the link and cash on site.

Run by deploy/bloom/deploy.sh on the freshly built image, before it goes live:
    python -m scripts.check_payment_rule
Needs no database. If it fails, bring the button back; do not change the check
without Pavel's word.
"""

from app.models.tournament import Tournament
from app.services.game_reminder import _keyboard
from app.services.telegram_notifications import _pay_or_decline_reply_markup

LINK = "https://pay.ziina.com/club/test"
CODE = "ABCD1234"


def missing_ways(markup: dict | None, link: str = LINK, code: str = CODE) -> list[str]:
    """Which of the two ways to pay a message does not offer."""
    buttons = [b for row in (markup or {}).get("inline_keyboard", []) for b in row]
    ways = {
        "the payment link": any(b.get("url") == link for b in buttons),
        "cash on site": any(b.get("callback_data") == f"rcpt:cash:{code}" for b in buttons),
    }
    return [way for way, offered in ways.items() if not offered]


def main() -> None:
    game = Tournament(title="x", entry_code=CODE)
    problems = [
        f"{message} ({lang}): no {way}"
        for lang in ("ru", "en")
        for message, markup in (
            ("message after the sign-up", _pay_or_decline_reply_markup(CODE, lang, LINK)),
            ("reminder before the game", _keyboard(game, lang, LINK)),
        )
        for way in missing_ways(markup)
    ]
    if problems:
        raise SystemExit("PAYMENT RULE BROKEN, do not deploy:\n" + "\n".join(problems))
    print("payment rule: the bot offers both the link and cash")


if __name__ == "__main__":
    main()
