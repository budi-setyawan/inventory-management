"""Runtime settings for the inventory application."""
from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("IMS_DATABASE_URL", "sqlite:///inventory.db")
    environment: str = os.getenv("IMS_ENV", "development")

settings = Settings()
