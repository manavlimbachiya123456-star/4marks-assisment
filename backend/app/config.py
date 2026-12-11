"""All settings come from environment variables or the .env file."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
IST = ZoneInfo("Asia/Kolkata")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    mongo_admin_uri: str = "mongodb://localhost:27017"
    mongo_app_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "eduquery"

    jwt_secret: str
    jwt_expire_minutes: int = 60
    demo_password: str = "Demo@123"

    planner: str = "auto"  # auto, gemini or offline
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_input_price_per_m: Decimal = Decimal("0.30")
    gemini_output_price_per_m: Decimal = Decimal("2.50")

    reference_date: date | None = None
    cors_origins: str = "http://localhost:5173"
    query_timeout_ms: int = 3000
    max_rows: int = 50

    @field_validator("reference_date", mode="before")
    @classmethod
    def empty_means_today(cls, value):
        return value or None

    @field_validator("jwt_secret")
    @classmethod
    def secret_must_be_long(cls, value):
        if len(value) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    def today(self) -> date:
        return self.reference_date or datetime.now(IST).date()

    def planner_name(self) -> str:
        if self.planner == "auto":
            return "gemini" if self.gemini_api_key else "offline"
        return self.planner


settings = Settings()
