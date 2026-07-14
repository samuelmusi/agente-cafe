"""
agent/parser.py
Extrae entidades estructuradas del mensaje del usuario.
Combina expresiones regulares para datos numéricos/fechas con
el modelo LLM para extracción semántica de nombres y entidades complejas.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class EntidadesExtraidas:
    """Resultado del parseo de un mensaje de usuario."""
    cantidad: Optional[float] = None
    precio: Optional[float] = None
    nombre_producto: Optional[str] = None
    nombre_cliente: Optional[str] = None
    nombre_proveedor: Optional[str] = None
    mes: Optional[int] = None
    anio: Optional[int] = None
    concepto: Optional[str] = None
    categoria_gasto: Optional[str] = None
    extras: dict = field(default_factory=dict)


# ── Patrones de expresiones regulares ──────────────────────────────────────

_RE_CANTIDAD = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:kg|kilos?|libras?|unidades?|bolsas?|paquetes?|sacos?)?",
    re.IGNORECASE,
)
_RE_PRECIO = re.compile(
    r"\$\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*(?:dólares?|dolares?|usd|bs)",
    re.IGNORECASE,
)
_RE_MES_ANIO = re.compile(
    r"(?:mes\s+)?(\d{1,2})[/\-](\d{4})",
)
_RE_ANIO_SOLO = re.compile(r"\b(202\d)\b")

_MESES_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}


def _extraer_numero(texto: str) -> Optional[float]:
    """Extrae el primer número del texto."""
    match = _RE_CANTIDAD.search(texto)
    if match:
        return float(match.group(1).replace(",", "."))
    return None


def _extraer_precio(texto: str) -> Optional[float]:
    """Extrae el primer precio mencionado en el texto."""
    match = _RE_PRECIO.search(texto)
    if match:
        valor = match.group(1) or match.group(2)
        return float(valor.replace(",", "."))
    return None


def _extraer_mes_anio(texto: str) -> tuple[Optional[int], Optional[int]]:
    """Extrae mes y año del texto (formato MM/YYYY o nombre de mes)."""
    # Formato numérico: 06/2024
    match = _RE_MES_ANIO.search(texto)
    if match:
        return int(match.group(1)), int(match.group(2))

    # Nombre de mes en español
    texto_lower = texto.lower()
    mes_encontrado = None
    for nombre, num in _MESES_ES.items():
        if nombre in texto_lower:
            mes_encontrado = num
            break

    anio_match = _RE_ANIO_SOLO.search(texto)
    anio_encontrado = int(anio_match.group(1)) if anio_match else None

    return mes_encontrado, anio_encontrado


def parsear_mensaje(texto: str) -> EntidadesExtraidas:
    """
    Extrae entidades estructuradas del mensaje del usuario.

    Args:
        texto: Mensaje en texto plano (puede ser transcripción de voz).

    Returns:
        EntidadesExtraidas con todos los campos detectados.
    """
    entidades = EntidadesExtraidas()

    entidades.cantidad = _extraer_numero(texto)
    entidades.precio = _extraer_precio(texto)
    entidades.mes, entidades.anio = _extraer_mes_anio(texto)

    logger.debug(
        "Entidades extraídas → cantidad: %s | precio: %s | mes/año: %s/%s",
        entidades.cantidad, entidades.precio, entidades.mes, entidades.anio,
    )
    return entidades
