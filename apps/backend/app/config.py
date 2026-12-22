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
    environment: str = "development"
    log_level: str = "info"
    cors_origins: str = "http://localhost:5173"
    admin_telegram_ids: str = ""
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

    # Ziina (payments domain)
    ziina_api_key: str = ""
    ziina_webhook_secret: str = ""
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
