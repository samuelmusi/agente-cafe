"""
utils/helpers.py
Funciones de utilidad compartidas por toda la aplicación.
Formateo de moneda, fechas y texto para respuestas del agente.
"""

from __future__ import annotations

from datetime import date, datetime


# ---------------------------------------------------------------------------
# Formateo de moneda
# ---------------------------------------------------------------------------

def formato_usd(valor: float) -> str:
    """
    Formatea un número como moneda USD con 2 decimales.
    Negativos se prefijan con signo (ej: -50.25 → '-$50.25').
    Ejemplo: 1234.5 → '$1,234.50'.
    """
    if valor < 0:
        return f"-${abs(valor):,.2f}"
    return f"${valor:,.2f}"


def formato_monto(valor: float, simbolo: str = "$") -> str:
    """Formatea un monto con símbolo personalizado."""
    return f"{simbolo}{valor:,.2f}"


# ---------------------------------------------------------------------------
# Formateo de fechas
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Nombres de meses
# ---------------------------------------------------------------------------

_NOMBRES_MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


def nombre_mes(mes: int) -> str:
    """
    Devuelve el nombre del mes en español.
    Args:
        mes: Número del mes (1-12).
    Returns:
        Nombre del mes con primera letra mayúscula.
    """
    if 1 <= mes <= 12:
        return _NOMBRES_MESES[mes - 1]
    raise ValueError(f"Mes inválido: {mes}. Debe ser entre 1 y 12.")


# ---------------------------------------------------------------------------
# Truncado seguro de texto
# ---------------------------------------------------------------------------

def truncar(texto: str, max_chars: int = 4000) -> str:
    """
    Trunca un texto al máximo de caracteres permitido para mantener
    respuestas legibles.
    """
    if len(texto) <= max_chars:
        return texto
    return texto[:max_chars - 3] + "..."
