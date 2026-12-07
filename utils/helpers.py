"""
utils/helpers.py
Funciones de utilidad compartidas por toda la aplicación.
"""

from __future__ import annotations

from datetime import date, datetime
import uuid


def asegurar_uuid(val: str | None) -> str:
    """Garantiza que un string sea un UUID válido. Si no lo es, genera un UUIDv5 determinista."""
    if not val:
        return str(uuid.uuid4())
    try:
        return str(uuid.UUID(str(val)))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, str(val)))


def formato_fecha(d: date | datetime | str) -> str:
    """
    Convierte una fecha al formato DD/MM/YYYY para mostrar al usuario.
    Acepta objetos date, datetime o strings ISO (YYYY-MM-DD).
    """
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return d

    if isinstance(d, datetime):
        return d.strftime("%d/%m/%Y %H:%M")
    return d.strftime("%d/%m/%Y")
