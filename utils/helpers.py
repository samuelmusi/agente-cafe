"""
utils/helpers.py
Funciones de utilidad compartidas por toda la aplicación.
Incluye formateo de moneda, fechas y texto para respuestas del agente.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional


# ---------------------------------------------------------------------------
# Formateo de moneda
# ---------------------------------------------------------------------------

def formato_usd(valor: float) -> str:
    """
    Formatea un número como moneda USD con 2 decimales.
    Ejemplo: 1234.5 → '$1,234.50'
    """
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
        # Intentar parsear string ISO
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return d  # Devolver tal cual si no se puede parsear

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
# Formateo de listas para WhatsApp
# ---------------------------------------------------------------------------

def lista_whatsapp(items: list[str], titulo: Optional[str] = None) -> str:
    """
    Formatea una lista de items para enviar por WhatsApp.
    Usa viñetas y opcionalmente un título en negrita.
    """
    lineas = []
    if titulo:
        lineas.append(f"*{titulo}*")
    for item in items:
        lineas.append(f"• {item}")
    return "\n".join(lineas)


def tabla_whatsapp(filas: list[dict], columnas: list[str]) -> str:
    """
    Formatea una tabla simple (sin bordes) para WhatsApp.
    Ideal para reportes cortos.
    """
    lineas = []
    for fila in filas:
        partes = [str(fila.get(col, "")) for col in columnas]
        lineas.append(" | ".join(partes))
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Truncado seguro de texto
# ---------------------------------------------------------------------------

def truncar(texto: str, max_chars: int = 4000) -> str:
    """
    Trunca un texto al máximo de caracteres permitido.
    WhatsApp acepta hasta ~65,536 caracteres, pero para respuestas
    del agente conviene limitarlo a ~4000 para legibilidad.
    """
    if len(texto) <= max_chars:
        return texto
    return texto[:max_chars - 3] + "..."
