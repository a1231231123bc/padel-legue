from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    bot_token: str
    telegram_bot_username: str = "PadelBooking66_bot"
    telegram_app_short_name: str = ""
    webapp_url: str = ""
    secret_key: str
    # Fail-safe default: a deployment that forgets ENVIRONMENT must NOT get the
    # dev-only shortcuts (``X-Init-Data: dev:<id>`` login, OTP echo, /docs).
    # Local development sets ENVIRONMENT=development in .env explicitly.
    environment: str = "production"
    log_level: str = "info"
    cors_origins: str = "http://localhost:5173"
    admin_telegram_ids: str = ""
    bot_secret: str = ""
    # Separate secret for the /admin-tools API. Deliberately NOT the bot secret:
    # the bot only needs the narrow /internal endpoints, while admin-tools can
    # create tournaments and rewrite scores. Empty = admin-tools disabled.
    admin_tools_secret: str = ""
    # IANA timezone the tournament date/start_time strings are written in
    # (they are stored without an offset).
    tournament_timezone: str = "Asia/Dubai"
    # Currency of participation prices and wallet balances. Server-side only —
    # the client can no longer choose the currency of a payment.
    default_currency: str = "RUB"
    # Court booking is switched off until it is rebuilt (see docs/review).
    bookings_enabled: bool = False
    # NOTE: payments_url retained for backward-compat with old envs but
    # unused since payments was merged into backend (2026-05).
    payments_url: str = ""
    frontend_url: str = "http://localhost:5173"

    # Auth (own JWT sessions)
    jwt_access_ttl_minutes: int = 30
    jwt_refresh_ttl_days: int = 30

    # Phone / SMS OTP login
    # sms_provider: "console" (dev — logs the code) | "smsc"/"twilio"/… (prod)
    sms_provider: str = "console"
    otp_length: int = 4
    otp_ttl_seconds: int = 300  # code valid for 5 minutes
    otp_resend_seconds: int = 30  # min gap between requests for one phone
    otp_max_attempts: int = 5  # wrong-code guesses before a code is burned
    otp_default_country_code: str = "7"  # RU by default (design shows +7)
    # Echo the code back in the /phone/request response — dev convenience only.
    # Hard-gated to environment == "development" in the OTP service.
    otp_dev_echo: bool = True
    # Optional master code that always verifies in development (manual testing).
    otp_dev_master_code: str = ""
    # Credentials for prod SMS providers (filled per-provider when wired).
    sms_api_key: str = ""
    sms_sender: str = ""

    # Ziina (payments domain)
    ziina_api_key: str = ""
    ziina_webhook_secret: str = ""
    # Test mode accepts Ziina test cards — must be opted into explicitly.
    ziina_test_mode: bool = False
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
    def is_development(self) -> bool:
        return self.environment.strip().lower() == "development"

    @property
    def cors_origins_list(self) -> list[str]:
        if isinstance(self.cors_origins, list):
            return self.cors_origins  # type: ignore[return-value]
        return [s.strip() for s in self.cors_origins.split(",")]

    @property
    def admin_telegram_ids_set(self) -> set[int]:
        raw = self.admin_telegram_ids.strip()
        if not raw:
            return set()
        return {
            int(item.strip())
            for item in raw.split(",")
            if item.strip()
        }


settings = Settings()  # type: ignore[call-arg]
