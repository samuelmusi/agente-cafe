"""
agent/intent_helpers.py
Utilidades para distinguir consultas de registros y forzar herramientas de lectura.
"""

from __future__ import annotations

import re

from agent.classifier import Intencion

_REGISTRO_KEYWORDS = [
    "registrar", "registro", "crear", "nuevo", "nueva", "agregar", "añadir",
    "anadir", "dar de alta", "inscribir",
]

_CONSULTA_KEYWORDS = [
    "cuántos", "cuantos", "cuánto", "cuanto", "cuánta", "cuanta",
    "listar", "lista", "muestra", "mostrar", "ver", "dame", "dime",
    "consultar", "consulta", "buscar", "busca", "quién", "quien",
    "cuales", "cuáles", "tengo", "hay", "existe", "información", "informacion",
    "detalle", "ficha", "debe", "deuda", "adeuda",
]


def es_intencion_registro(texto: str) -> bool:
    """True si el usuario quiere crear/registrar algo nuevo."""
    t = texto.lower()
    return any(kw in t for kw in _REGISTRO_KEYWORDS)


def es_consulta_datos(texto: str) -> bool:
    """True si el usuario pide ver/consultar datos existentes."""
    t = texto.lower()
    return any(kw in t for kw in _CONSULTA_KEYWORDS)


def extraer_nombre_propio(texto: str) -> str | None:
    """
    Intenta extraer un nombre después de patrones comunes.
    Ej: 'cuánto me debe Jesús' → 'Jesús'
    """
    patrones = [
        r"(?:debe|deuda|adeuda|cliente|buscar|busca|ficha de|información de|informacion de)\s+(.+)",
        r"(?:me pagó|me pago|pagó|pago)\s+(.+)",
    ]
    for patron in patrones:
        match = re.search(patron, texto, re.IGNORECASE)
        if match:
            nombre = match.group(1).strip().rstrip("?.!")
            if len(nombre) >= 2:
                return nombre
    return None


def herramienta_lectura_forzada(intencion: Intencion, texto: str) -> str | None:
    """
    Devuelve el nombre de la herramienta de lectura que DEBE ejecutarse,
    o None si no aplica forzar herramienta.
    
    Esta función es CRÍTICA para evitar alucinaciones: fuerza la ejecución
    de herramientas de lectura para cualquier consulta de datos.
    """
    if es_intencion_registro(texto):
        return None

    t = texto.lower()

    # INVENTARIO: siempre forzar consulta real
    if intencion == Intencion.INVENTARIO:
        if es_intencion_registro(texto):
            return None
        return "consultar_inventario"

    # CLIENTE: forzar herramientas de lectura según el tipo de consulta
    if intencion == Intencion.CLIENTE:
        if es_intencion_registro(texto):
            return None
        nombre = extraer_nombre_propio(texto)
        if nombre and ("debe" in t or "deuda" in t):
            return "consultar_deuda_cliente"
        if nombre:
            return "buscar_cliente"
        return "listar_clientes"

    # REPORTE: siempre forzar reporte real
    if intencion == Intencion.REPORTE:
        return "consultar_reporte"

    # VENTA: forzar listado de ventas si es consulta
    if intencion == Intencion.VENTA:
        if es_consulta_datos(texto):
            return "listar_ventas"

    # COMPRA: forzar listado de proveedores o compras si es consulta
    if intencion == Intencion.COMPRA:
        if es_consulta_datos(texto):
            return "listar_proveedores"

    # PROVEEDOR: forzar listado de proveedores si es consulta
    if intencion == Intencion.PROVEEDOR:
        if es_intencion_registro(texto):
            return None
        if es_consulta_datos(texto):
            return "listar_proveedores"

    # GASTO: forzar esquema si es consulta
    if intencion == Intencion.GASTO:
        if es_consulta_datos(texto):
            return "consultar_esquema_tabla"

    # DESCONOCIDO: intentar inferir si es una consulta de datos
    if intencion == Intencion.DESCONOCIDO:
        # Si es intención de registro pero classifier falló, inferir tabla
        if es_intencion_registro(texto):
            if "café verde" in t or "cafe verde" in t or "materia prima" in t or "verde" in t:
                return "consultar_esquema_tabla"
            if "café tostado" in t or "cafe tostado" in t or "tostado" in t:
                return "consultar_esquema_tabla"
            if "cliente" in t:
                return "consultar_esquema_tabla"
            if "proveedor" in t:
                return "consultar_esquema_tabla"
            if "gasto" in t:
                return "consultar_esquema_tabla"
            return "consultar_esquema_tabla"
        
        if es_consulta_datos(texto):
            # Si menciona clientes, stock, ventas, etc., forzar herramienta apropiada
            if "cliente" in t:
                nombre = extraer_nombre_propio(texto)
                if nombre and ("debe" in t or "deuda" in t):
                    return "consultar_deuda_cliente"
                if nombre:
                    return "buscar_cliente"
                return "listar_clientes"
            if "stock" in t or "inventario" in t or "café" in t:
                return "consultar_inventario"
            if "venta" in t or "vend" in t:
                return "listar_ventas"
            if "proveedor" in t:
                return "listar_proveedores"

    return None
