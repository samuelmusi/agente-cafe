"""
database/queries.py v4.0
Funciones CRUD sobre el esquema event-sourcing real.

Tablas: eventos_negocio, entidades, inventario_snapshot, lotes_tostado,
        finanzas_snapshot, log_agente, config_agente
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from postgrest.exceptions import APIError

from database.supabase_client import get_client
from database.models import EventoNegocioCreate
from utils.helpers import asegurar_uuid

logger = logging.getLogger(__name__)

# Errores transitorios de red/HTTP que se pueden reintentar
# (p. ej. httpx.RemoteProtocolError: ConnectionTerminated, HTTP/2 que se cae).
_RETRYABLE_ERRORS = (
    httpx.TransportError,
    httpx.RemoteProtocolError,
    httpx.ConnectError,
    httpx.ReadTimeout,
)


def _ejecutar_con_reintentos(fn, intentos: int = 3, pausa: float = 0.6):
    """Ejecuta una consulta reintentando ante errores de red/HTTP intermitentes."""
    ultimo_error = None
    for i in range(intentos):
        try:
            return fn()
        except _RETRYABLE_ERRORS as exc:
            ultimo_error = exc
            logger.warning(
                "Error de conexión con Supabase (intento %s/%s): %s",
                i + 1, intentos, exc,
            )
            if i < intentos - 1:
                time.sleep(pausa * (i + 1))
    raise ultimo_error


# ---------------------------------------------------------------------------
# Eventos de Negocio (eventos_negocio)
# ---------------------------------------------------------------------------

def insertar_evento(datos: EventoNegocioCreate) -> dict:
    """
    Inserta un evento en eventos_negocio.
    El trigger de PostgreSQL procesa automáticamente el evento.
    
    Args:
        datos: EventoNegocioCreate con tipo_evento, payload_json, session_id
        
    Returns:
        dict con el evento insertado o {} si falla
    """
    db = get_client()
    payload = {
        "id": str(uuid.uuid4()),
        "tipo_evento": datos.tipo_evento,
        "payload_json": datos.payload_json or {},
        "mensaje_original_usuario": datos.mensaje_original_usuario,
        "session_id": asegurar_uuid(datos.session_id) if datos.session_id else None,
        "estado_procesamiento": "pendiente",
    }

    def _insertar():
        return db.table("eventos_negocio").insert(payload).execute()

    try:
        resp = _ejecutar_con_reintentos(_insertar)
        logger.info("Evento insertado: %s - %s", payload["id"], datos.tipo_evento)
        return resp.data[0] if resp.data else {}
    except APIError as exc:
        # Si el primer intento SÍ se insertó pero la conexión se cayó al responder,
        # el reintento viola la PK. Recuperar el evento existente en vez de fallar.
        if "duplicate key" in str(exc).lower():
            logger.warning("Evento duplicado tras reintento; recuperando %s", payload["id"])
            return obtener_evento(payload["id"]) or {}
        raise
    except Exception as exc:
        logger.error("Error insertando evento en eventos_negocio: %s", exc, exc_info=True)
        raise


def obtener_evento(evento_id: str) -> dict | None:
    """Obtiene un evento por su ID."""
    db = get_client()

    def _consultar():
        return db.table("eventos_negocio").select("*").eq("id", evento_id).execute()

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data[0] if resp.data else None


def listar_eventos_recientes(limit: int = 10) -> list[dict]:
    """Lista eventos recientes con su estado de procesamiento."""
    db = get_client()

    def _consultar():
        return (
            db.table("eventos_negocio")
            .select("*")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data or []


def listar_eventos_por_session(session_id: str, limit: int = 50) -> list[dict]:
    """Lista todos los eventos de una sesión."""
    db = get_client()

    def _consultar():
        return (
            db.table("eventos_negocio")
            .select("*")
            .eq("session_id", session_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data or []


def actualizar_evento(evento_id: str, **kwargs) -> dict:
    """Actualiza campos de un evento."""
    db = get_client()
    # Mapear nombres si es necesario
    if "estado" in kwargs:
        kwargs["estado_procesamiento"] = kwargs.pop("estado")

    def _actualizar():
        return db.table("eventos_negocio").update(kwargs).eq("id", evento_id).execute()

    resp = _ejecutar_con_reintentos(_actualizar)
    return resp.data[0] if resp.data else {}


# ---------------------------------------------------------------------------
# Entidades (clientes y proveedores)
# ---------------------------------------------------------------------------

def listar_entidades(tipo: str, activo: bool = True) -> list[dict]:
    """Lista entidades por tipo (cliente o proveedor)."""
    db = get_client()

    def _consultar():
        query = db.table("entidades").select("*").eq("tipo", tipo)
        if activo:
            query = query.eq("activo", True)
        return query.order("nombre").execute()

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data or []


def buscar_entidad_por_nombre(tipo: str, nombre: str) -> dict | None:
    """Busca entidad por nombre (búsqueda parcial con ilike)."""
    db = get_client()
    nombre_sanitizado = nombre.replace("%", "\\%").replace("_", "\\_")

    def _consultar():
        return (
            db.table("entidades")
            .select("*")
            .eq("tipo", tipo)
            .eq("activo", True)
            .ilike("nombre", f"%{nombre_sanitizado}%")
            .execute()
        )

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data[0] if resp.data else None


# ---------------------------------------------------------------------------
# Inventario Snapshot
# ---------------------------------------------------------------------------

def obtener_inventario(tipo_producto: str | None = None) -> list[dict]:
    """
    Consulta el inventario desde inventario_snapshot.
    Si tipo_producto es None, devuelve todo (verde y tostado).
    """
    db = get_client()

    def _consultar():
        query = db.table("inventario_snapshot").select("*")
        if tipo_producto:
            query = query.eq("tipo_producto", tipo_producto)
        # Supabase order() solo acepta un argumento, encadenar múltiples llamadas
        return query.order("tipo_producto").order("nombre_producto").execute()

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data or []


# ---------------------------------------------------------------------------
# Finanzas Snapshot
# ---------------------------------------------------------------------------

def obtener_finanzas_mes(mes: int, anio: int) -> dict | None:
    """Obtiene el resumen financiero de un mes específico."""
    db = get_client()

    def _consultar():
        return (
            db.table("finanzas_snapshot")
            .select("*")
            .eq("mes", mes)
            .eq("anio", anio)
            .execute()
        )

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data[0] if resp.data else None


# ---------------------------------------------------------------------------
# Consultas de Resumen
# ---------------------------------------------------------------------------

def obtener_eventos_hoy(tipos: list[str] | None = None) -> list[dict]:
    """Lista los eventos de HOY (tiempo real) de los tipos indicados.
    Solo eventos COMPLETADOS (estado_procesamiento='completo')."""
    db = get_client()
    inicio_hoy = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ).isoformat()

    def _consultar():
        query = (
            db.table("eventos_negocio")
            .select("*")
            .gte("created_at", inicio_hoy)
            .eq("estado_procesamiento", "completo")
        )
        if tipos:
            query = query.in_("tipo_evento", tipos)
        return query.order("created_at", desc=False).execute()

    resp = _ejecutar_con_reintentos(_consultar)
    return resp.data or []


def obtener_resumen_hoy() -> dict:
    """
    Obtiene el resumen de eventos de hoy usando la vista vw_resumen_hoy.
    Retorna un dict con totales por tipo de evento.
    """
    db = get_client()
    try:
        resp = db.table("vw_resumen_hoy").select("*").execute()
        # Convertir a dict con totales
        resumen = {
            "ventas": 0,
            "compras": 0,
            "gastos": 0,
            "total_ventas_monto": 0,
            "total_compras_monto": 0,
            "total_gastos_monto": 0,
            "eventos_por_tipo": [],
        }
        for row in resp.data or []:
            resumen["eventos_por_tipo"].append({
                "tipo": row.get("tipo_evento"),
                "cantidad": row.get("cantidad_eventos", 0),
                "monto": row.get("total_monto", 0),
            })
            if row.get("tipo_evento") == "venta":
                resumen["ventas"] = row.get("cantidad_eventos", 0)
                resumen["total_ventas_monto"] = row.get("total_monto", 0)
            elif row.get("tipo_evento") == "compra":
                resumen["compras"] = row.get("cantidad_eventos", 0)
                resumen["total_compras_monto"] = row.get("total_monto", 0)
            elif row.get("tipo_evento") == "gasto":
                resumen["gastos"] = row.get("cantidad_eventos", 0)
                resumen["total_gastos_monto"] = row.get("total_monto", 0)
        return resumen
    except Exception as exc:
        logger.warning("Error obteniendo resumen de hoy: %s", exc)
        return {
            "ventas": 0,
            "compras": 0,
            "gastos": 0,
            "total_ventas_monto": 0,
            "total_compras_monto": 0,
            "total_gastos_monto": 0,
            "eventos_por_tipo": [],
        }