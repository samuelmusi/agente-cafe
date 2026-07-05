"""
database/supabase_client.py
Gestiona la conexión singleton al cliente de Supabase.
La instancia se inicializa una sola vez al arrancar la app y se
reutiliza en todos los módulos que la importen.
"""

import logging
from supabase import create_client, Client
from config.settings import settings

logger = logging.getLogger(__name__)

_client: Client | None = None


def init_supabase() -> None:
    """Inicializa el cliente de Supabase. Llamar solo una vez en el lifespan."""
    global _client
    _client = create_client(settings.supabase_url, settings.supabase_key)
    logger.info("Cliente Supabase inicializado para: %s", settings.supabase_url)


def get_client() -> Client:
    """
    Devuelve el cliente Supabase ya inicializado.
    Lanza RuntimeError si se llama antes de init_supabase().
    """
    if _client is None:
        raise RuntimeError(
            "El cliente Supabase no ha sido inicializado. "
            "Asegúrate de llamar init_supabase() en el lifespan de la app."
        )
    return _client
