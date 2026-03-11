from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    environment: str = "development"
    log_level: str = "info"
    cors_origins: str = "http://localhost:5173"

    # Ziina
    ziina_api_key: str = ""
    ziina_webhook_secret: str = ""
    ziina_test_mode: bool = True
    ziina_base_url: str = "https://api-v2.ziina.com/api"

    # Telegram auth (shared with backend for user verification)
    bot_token: str = ""

    # Backend URL + secret for internal API calls (e.g. edit tournament pay DM)
    backend_url: str = "http://localhost:8000"
    bot_secret: str = ""

    # URLs for Ziina redirect (frontend base)
    frontend_url: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        if isinstance(self.cors_origins, list):
            return self.cors_origins  # type: ignore[return-value]
        return [s.strip() for s in self.cors_origins.split(",")]


settings = Settings()  # type: ignore[call-arg]
