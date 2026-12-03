from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JOB_AGENT_",
        env_file=".env",
        extra="ignore",
    )

    database_url: str = "sqlite:///./data/job-agent.sqlite3"


@lru_cache
def get_settings() -> Settings:
    return Settings()
