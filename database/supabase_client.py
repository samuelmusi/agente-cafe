"""
database/supabase_client.py
Gestiona la conexión singleton al cliente de Supabase.
La instancia se inicializa una sola vez al arrancar la app y se
reutiliza en todos los módulos que la importen.

Usa la service_role key (configurada) si está disponible - permite
bypassar RLS para operaciones del agente. Si no, usa la anon key.
"""

import logging
from supabase import create_client, Client
from config.settings import settings

logger = logging.getLogger(__name__)

_client: Client | None = None
_key_type: str | None = None


def init_supabase() -> None:
    """Inicializa el cliente de Supabase. Llamar solo una vez en el lifespan.
    
    Si hay SUPABASE_SERVICE_KEY configurada, se usa para bypassear RLS
    (operaciones del agente cálido).
    """
    global _client, _key_type
    
    key = settings.supabase_service_key or settings.supabase_key
    _key_type = "service_role" if settings.supabase_service_key else "anon"

    if _key_type == "anon":
        logger.warning(
            "SUPABASE_SERVICE_KEY no definido. Usando anon key. "
            "Las operaciones de escritura pueden fallar si RLS está activo."
        )

    _client = create_client(settings.supabase_url, key)
    logger.info(
        "Cliente Supabase inicializado para: %s (key: %s)",
        settings.supabase_url, _key_type,
    )


def is_service_role_key() -> bool:
    """Devuelve True si la aplicación se conectó con la service_role key."""
    return _key_type == "service_role"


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
