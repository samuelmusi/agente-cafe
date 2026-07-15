"""
agent/classifier.py
Clasifica la intención del mensaje del usuario usando palabras clave.
Sirve como pre-filtro rápido antes de llamar al modelo, reduciendo
latencia y uso de tokens en casos sencillos.

Intenciones reconocidas:
  - VENTA:       el usuario quiere registrar una venta
  - COMPRA:      el usuario quiere registrar una compra
  - INVENTARIO:  consulta de stock o productos
  - CLIENTE:     consulta o registro de clientes
  - PROVEEDOR:   consulta o registro de proveedores
  - GASTO:       registro de un gasto
  - REPORTE:     solicita un reporte contable
  - CIERRE:      quiere cerrar el mes contable
  - SALUDO:      saludo genérico
  - DESCONOCIDO: no se pudo clasificar
"""

from __future__ import annotations

import re
from enum import Enum


class Intencion(str, Enum):
    VENTA = "VENTA"
    COMPRA = "COMPRA"
    INVENTARIO = "INVENTARIO"
    CLIENTE = "CLIENTE"
    PROVEEDOR = "PROVEEDOR"
    GASTO = "GASTO"
    REPORTE = "REPORTE"
    CIERRE = "CIERRE"
    SALUDO = "SALUDO"
    DESCONOCIDO = "DESCONOCIDO"


# Mapa de palabras clave por intención (orden importa: el primero que coincida gana)
_KEYWORDS: list[tuple[Intencion, list[str]]] = [
    (Intencion.CIERRE,     ["cerrar mes", "cierre de mes", "cierre mensual", "cerrar periodo"]),
    (Intencion.REPORTE,    ["reporte", "balance", "resumen", "informe", "cuanto gane", "ganancia"]),
    (Intencion.VENTA,      ["vend", "vendí", "vendi", "venta", "le vendí", "cobré", "cobrar", "factur", "café tostado", "cafe tostado"]),
    (Intencion.COMPRA,     ["compr", "pedido", "abastec", "llegó", "llego mercancia", "café verde", "cafe verde"]),
    (Intencion.INVENTARIO, ["stock", "inventario", "cuanto hay", "cuánto hay", "existencia", "disponible", "queda"]),
    (Intencion.GASTO,      ["gasto", "pagué", "pague", "egreso", "servicio", "alquiler", "luz", "agua", "internet"]),
    (Intencion.CLIENTE,    ["cliente", "clientes", "quién me debe", "quien me debe", "nuevo cliente"]),
    (Intencion.PROVEEDOR,  ["proveedor", "proveedores", "nuevo proveedor", "registrar proveedor"]),
    (Intencion.SALUDO,     ["hola", "buenos", "buenas", "hey", "hi", "saludos"]),
]


def clasificar_intencion(texto: str) -> Intencion:
    """
    Clasifica el texto en una intención de negocio.

    Args:
        texto: Mensaje del usuario (ya en texto plano).

    Returns:
        Intencion enum value.
    """
    texto_normalizado = texto.lower().strip()

    for intencion, keywords in _KEYWORDS:
        for kw in keywords:
            if kw in texto_normalizado:
                return intencion

    return Intencion.DESCONOCIDO
