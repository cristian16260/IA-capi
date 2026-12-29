"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings supporting Excel/DB catalogs and Mock/Gemini/OpenAI providers."""

    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Catalog configuration ("excel" | "database")
    catalog_source: Literal["excel", "database"] = "excel"
    excel_catalog_path: str = str(BACKEND_DIR / "data" / "catalogo_productos.xlsx")
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'catalogo.db').as_posix()}"

    # AI provider configuration ("mock" | "gemini" | "openai")
    ai_provider: Literal["mock", "gemini", "openai"] = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Capi's voice (uses GEMINI_API_KEY). Leave gemini_tts_voice empty to use the browser voice
    gemini_live_model: str = "gemini-live-1"
    gemini_tts_model: str = "gemini-3.8-flash-lite-tts"
    gemini_tts_voice: str = "es-419-podcaster-14"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Currency display configuration
    currency_symbol: str = "S/"
    currency_code: str = "PEN"

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
