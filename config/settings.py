"""
config/settings.py
Configuración centralizada. Supabase + Groq + App.
"""

from __future__ import annotations

from typing import List

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de entorno requeridas por la aplicación."""

    # ── Supabase ─────────────────────────────────────────
    supabase_url: str = Field(..., min_length=10)
    # Acepta el nombre estándar y los alias habituales del dashboard de Supabase.
    supabase_key: str = Field(
        ...,
        min_length=10,
        validation_alias=AliasChoices("SUPABASE_KEY", "SUPABASE_ANON_KEY"),
    )
    supabase_service_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"
        ),
    )

    # ── Groq ─────────────────────────────────────────────────
    groq_api_key: str = Field(default="")
    groq_model: str = "llama-3.3-70b-versatile"

    # ── App ──────────────────────────────────────────────
    app_name: str = "AgenteCafe"
    debug: bool = False

    # En producción, SECRET_KEY debe ser obligatorio y robusto.
    # Por compatibilidad hacia atrás, permitimos default solo en DEBUG.
    secret_key: str = Field(default="")

    # Lista de orígenes permitidos para CORS (separados por coma en env).
    # En producción, define CORS_ORIGINS="https://tu-dominio.com,https://otro.com".
    cors_origins: List[str] = Field(default_factory=list)

    # ── Auth ─────────────────────────────────────────────────
    agent_api_key: str = Field(default="")

    # ── NVIDIA Nemotron ──────────────────────────────────────
    nvidia_api_key: str = Field(default="")
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "nvidia/nemotron-3-ultra-550b-a55b"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
    )

    @field_validator("secret_key")
    @classmethod
    def _validar_secret_key(cls, v: str, info) -> str:
        # Si no estamos en debug y la key está vacía o es el valor legacy, error.
        debug = info.data.get("debug", False)
        legacy = "cafebot-secret-key-cambiar" in v
        if not debug and (not v or legacy or len(v) < 16):
            raise ValueError(
                "SECRET_KEY es obligatorio en producción. "
                "Define una clave de al menos 16 caracteres en .env o variable de entorno."
            )
        if not v:
            return "dev-only-not-for-production"
        return v


settings = Settings()
