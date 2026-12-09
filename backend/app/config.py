from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://metro:metro@localhost/metro"
    test_database_url: str = ""
    broker_url: str = "amqp://guest:guest@localhost:5672//"
    opensearch_url: str = "http://localhost:9200"
    model_name: str = "intfloat/multilingual-e5-small"
    model_revision: str = "main"
    model_cache: str = "/models"
    data_dir: str = "/data"
    demo_password: str = "metro-demo-2026"
    allowed_origins: list[str] = ["http://localhost:18090", "http://localhost:18091"]


@lru_cache
def settings():
    return Settings()
