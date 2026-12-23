from dataclasses import dataclass, field

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class ZiinaAccount:
    no: int
    title: str
    api_key: str = field(repr=False)
    webhook_secret: str = field(repr=False)
    link: str = ""  # a payment link, for paying without the API
    payee: str = ""  # who a receipt says was paid


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    bot_token: str
    telegram_bot_username: str = "PadelBooking66_bot"
    telegram_app_short_name: str = ""
    webapp_url: str = ""
    secret_key: str
    environment: str = "development"
    log_level: str = "info"
    cors_origins: str = "http://localhost:5173"
    admin_telegram_ids: str = ""
    # Admins who get the "God mode" switch. The others are always admins.
    god_mode_telegram_ids: str = ""
    # Who sees the theme switch in the profile and picks who gets the holiday
    # theme. Empty: nobody, and the theme stays off for everyone.
    theme_telegram_ids: str = ""
    bot_secret: str = ""
    # NOTE: payments_url retained for backward-compat with old envs but
    # unused since payments was merged into backend (2026-05).
    payments_url: str = ""
    frontend_url: str = "http://localhost:5173"
    # IANA timezone the tournament date/start_time strings are written in.
    tournament_timezone: str = "Asia/Dubai"
    # Hours before the start: ask players to confirm / list those who have
    # not. 0 switches the step off.
    attendance_confirm_hours: int = 10
    attendance_report_hours: int = 3
    # Above 0: this many hours before the start silent players become
    # confirmed, and nobody is listed at report_hours.
    attendance_auto_confirm_hours: int = 0
    # Remind every player of the time, the place and an unpaid fee. 0: off.
    game_reminder_hours: int = 2

    # Paid games without their own setting: leaving later than this many hours
    # before the start is not refunded. 0: refunds until the start.
    refund_deadline_hours: int = 0
    # The same for games that start before noon: nobody finds a replacement at
    # night. None: as for the other games.
    refund_deadline_morning_hours: int | None = None

    # One group for the whole club: a chat linked by any organizer or admin gets
    # the announcements of everybody's games. Off: each organizer links their own.
    community_chat_shared: bool = False

    # MCP server: admins connect ChatGPT, Claude and other assistants. Needs
    # ``webapp_url`` (the public https address) and the /mcp, OAuth and
    # /.well-known paths proxied to the backend (see deploy/bloom).
    mcp_enabled: bool = False
    # Sites an assistant may return to after the login. Programs on the admin's
    # own computer (localhost) are always allowed.
    mcp_redirect_hosts: str = "chatgpt.com,claude.ai,claude.com"

    # Ziina (payments domain)
    ziina_api_key: str = ""
    ziina_webhook_secret: str = ""
    ziina_title: str = "Ziina"
    # The account's payment link. Without the API key players pay by the link and
    # send the bot a receipt.
    ziina_link: str = ""
    # The name after "Paid to" on the Ziina page. Empty: receipts are not checked for it.
    ziina_payee: str = ""
    # A second account: the admin picks one of the two for each game.
    ziina_2_api_key: str = ""
    ziina_2_webhook_secret: str = ""
    ziina_2_title: str = "Ziina 2"
    ziina_2_link: str = ""
    ziina_2_payee: str = ""
    # Must be switched off explicitly on a live server, see card_payments_ready.
    ziina_test_mode: bool = True
    ziina_base_url: str = "https://api-v2.ziina.com/api"

    # Sentry (errors). Empty DSN = disabled.
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.0
    sentry_profiles_sample_rate: float = 0.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, v: object) -> object:
        # Accept both JSON array and comma-separated string
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json
                return json.loads(v)
        return v

    @property
    def cors_origins_list(self) -> list[str]:
        if isinstance(self.cors_origins, list):
            return self.cors_origins  # type: ignore[return-value]
        return [s.strip() for s in self.cors_origins.split(",")]

    @property
    def ziina_accounts(self) -> list[ZiinaAccount]:
        """Accounts with a key or a link, whether they may take money or not."""
        accounts = (
            ZiinaAccount(
                1, self.ziina_title.strip() or "Ziina",
                self.ziina_api_key.strip(), self.ziina_webhook_secret.strip(),
                self._https(self.ziina_link), self.ziina_payee.strip(),
            ),
            ZiinaAccount(
                2, self.ziina_2_title.strip() or "Ziina 2",
                self.ziina_2_api_key.strip(), self.ziina_2_webhook_secret.strip(),
                self._https(self.ziina_2_link), self.ziina_2_payee.strip(),
            ),
        )
        return [a for a in accounts if a.api_key or a.link]

    @staticmethod
    def _https(link: str) -> str:
        link = link.strip()
        return link if link.startswith("https://") else ""

    @property
    def ziina_ready(self) -> list[ZiinaAccount]:
        """Accounts that may take cards. On a live server a key alone is not enough:
        without the webhook secret or in test mode payments would be lost or free.
        """
        with_key = [a for a in self.ziina_accounts if a.api_key]
        if self.environment.strip().lower() != "production":
            return with_key
        return [a for a in with_key if a.webhook_secret and not self.ziina_test_mode]

    @property
    def pay_accounts(self) -> list[ZiinaAccount]:
        """Accounts players can pay to now: by card in the app or by the link."""
        ready = self.ziina_ready
        return [a for a in self.ziina_accounts if a in ready or a.link]

    @property
    def card_payments_ready(self) -> bool:
        return bool(self.ziina_ready)

    def ziina_name(self, no: int) -> str:
        # The default is "Ziina" for the first account and "Ziina 2" for the second.
        titles = {1: self.ziina_title.strip() or "Ziina", 2: self.ziina_2_title.strip()}
        return titles.get(no) or f"Ziina {no}"

    @property
    def mcp_ready(self) -> bool:
        """Switched on and has the public address the login needs."""
        return self.mcp_enabled and self.webapp_url.strip().startswith("http")

    @property
    def mcp_redirect_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.mcp_redirect_hosts.split(",") if h.strip()}

    @property
    def admin_telegram_ids_set(self) -> set[int]:
        return self._telegram_ids(self.admin_telegram_ids)

    @property
    def god_mode_telegram_ids_set(self) -> set[int]:
        return self._telegram_ids(self.god_mode_telegram_ids)

    @property
    def theme_telegram_ids_set(self) -> set[int]:
        return self._telegram_ids(self.theme_telegram_ids)

    @staticmethod
    def _telegram_ids(raw: str) -> set[int]:
        return {int(item.strip()) for item in raw.split(",") if item.strip()}


settings = Settings()  # type: ignore[call-arg]
