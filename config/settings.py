"""
config/settings.py
Configuración centralizada. Solo Supabase + Gemini + App.
Sin WPPConnect — la interfaz es web (FastAPI + HTML/JS).
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de entorno requeridas por la aplicación."""

    # ── Supabase ─────────────────────────────────────────
    supabase_url: str
    supabase_key: str
    supabase_service_key: str = ""

    # ── Gemini ───────────────────────────────────────────
    gemini_api_key: str

    # ── App ──────────────────────────────────────────────
    app_name: str = "AgenteCafe"
    debug: bool = False
    secret_key: str = "cafebot-secret-key-cambiar-en-produccion-2026"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
    )


# Instancia única compartida en toda la app (patrón Singleton via módulo)
settings = Settings()