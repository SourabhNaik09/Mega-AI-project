from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "dev"
    database_url: str
    worker_poll_interval_seconds: int = 2
    default_agent_budget_tokens: int = 2200
    max_tool_retries: int = 2

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
