from pydantic_settings import BaseSettings, SettingsConfigDict


class BotSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str
    bot_secret: str = ""
    backend_url: str = "http://localhost:8000"
    redis_url: str = "redis://localhost:6379/0"
    webapp_url: str = "https://your-app.vercel.app"


bot_settings = BotSettings()  # type: ignore[call-arg]
