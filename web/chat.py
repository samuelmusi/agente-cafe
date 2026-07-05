"""
web/chat.py
Endpoint principal del chat web. Orquesta el agente IA completo.
REUTILIZA todo el código existente del agente (classifier, parser, llm, queries).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

# ── Reutilizar agente existente ────────────────────────────────────────────
from agent.classifier import Intencion, clasificar_intencion
from agent.llm import generate_text
from agent.parser import parsear_mensaje

# ── Reutilizar base de datos ───────────────────────────────────────────────
from database import queries

# ── Reutilizar helpers ────────────────────────────────────────────────────
from utils.helpers import formato_usd, nombre_mes

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat"])

# Almacén de sesiones en memoria (para producción considerar Redis)
_sessions: dict[str, list[dict]] = {}


# ===========================================================================
# Modelos Pydantic
# ===========================================================================

class ChatRequest(BaseModel):
    """Mensaje entrante desde el navegador."""
    mensaje: str = Field(..., min_length=1, max_length=4000, description="Texto del usuario")
    session_id: Optional[str] = Field(None, description="ID de sesión para mantener historial")


class ChatResponse(BaseModel):
    """Respuesta del agente hacia el navegador."""
    respuesta: str = Field(..., description="Texto de respuesta del agente")
    session_id: str = Field(..., description="ID de sesión")
    intencion: str = Field(..., description="Intención detectada")
    timestamp: str = Field(..., description="ISO timestamp")


# ===========================================================================
# Funciones auxiliares de sesión
# ===========================================================================

def _get_or_create_session(body: ChatRequest) -> str:
    """Obtiene sesión existente o crea una nueva."""
    return body.session_id or str(uuid.uuid4())


def _get_history(session_id: str) -> list[dict]:
    """Obtiene historial de mensajes de una sesión."""
    return _sessions.get(session_id, [])


def _save_message(session_id: str, role: str, content: str) -> None:
    """Guarda mensaje en historial de sesión (máximo 20 mensajes)."""
    if session_id not in _sessions:
        _sessions[session_id] = []

    _sessions[session_id].append({
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    })

    # Evitar consumo ilimitado de memoria
    if len(_sessions[session_id]) > 20:
        _sessions[session_id] = _sessions[session_id][-20:]


# ===========================================================================
# Construcción de contexto desde la BD (reutiliza database/queries.py)
# ===========================================================================

async def _build_context(intencion: Intencion, texto: str) -> str:
    """
    Consulta la base de datos según la intención detectada.
    Devuelve un bloque de texto para enriquecer la respuesta de Gemini.
    """
    lineas: list[str] = []

    try:
        if intencion == Intencion.INVENTARIO:
            productos = queries.listar_productos()
            if productos:
                lineas.append("📦 STOCK ACTUAL:")
                for p in productos:
                    lineas.append(
                        f"  • {p['nombre']}: {p['stock']} {p.get('unidad', 'kg')} | "
                        f"Precio venta: {formato_usd(p.get('precio_venta', 0))}"
                    )
            else:
                lineas.append("No hay productos registrados en inventario.")

        elif intencion == Intencion.CLIENTE:
            clientes = queries.listar_clientes()
            if clientes:
                from database.supabase_client import get_client
                db = get_client()
                lineas.append("👥 CLIENTES REGISTRADOS:")
                for c in clientes:
                    # Calcular deuda real sumando el monto pendiente de sus ventas
                    ventas_resp = db.table("ventas").select("monto_pendiente").eq("cliente_id", c["id"]).execute()
                    deuda = sum(float(v["monto_pendiente"] or 0.0) for v in ventas_resp.data) if ventas_resp.data else 0.0
                    lineas.append(
                        f"  • {c['nombre']} | "
                        f"Tel: {c.get('telefono', 'N/A')} | "
                        f"Deuda: {formato_usd(deuda)}"
                    )
            else:
                lineas.append("No hay clientes registrados.")

        elif intencion == Intencion.REPORTE:
            entidades = parsear_mensaje(texto)
            if entidades.mes and entidades.anio:
                reporte = queries.obtener_reporte(entidades.mes, entidades.anio)
                lineas.append(
                    f"📊 REPORTE CONTABLE {nombre_mes(entidades.mes).upper()} {entidades.anio}:"
                )
                lineas.append(f"  💰 Ingresos por ventas:   {formato_usd(reporte['ingresos'])}")
                lineas.append(f"  📥 Compras a proveedores: {formato_usd(reporte['total_compras'])}")
                lineas.append(f"  💸 Gastos operativos:     {formato_usd(reporte['total_gastos'])}")
                lineas.append(f"  📈 Utilidad neta:         {formato_usd(reporte['utilidad'])}")
                lineas.append(f"  🛒 Total ventas:          {reporte['num_ventas']}")
                lineas.append(f"  📦 Total compras:         {reporte['num_compras']}")
            else:
                lineas.append("Período no especificado. Ejemplo: 'reporte junio 2026'")

        elif intencion == Intencion.VENTA:
            productos = queries.listar_productos()
            clientes = queries.listar_clientes()
            if productos:
                lineas.append("☕ PRODUCTOS DISPONIBLES PARA VENTA:")
                for p in productos:
                    lineas.append(
                        f"  • ID:{p['id']} | {p['nombre']} | "
                        f"Stock: {p['stock']} {p.get('unidad', 'kg')} | "
                        f"Precio: {formato_usd(p.get('precio_venta', 0))}"
                    )
            if clientes:
                lineas.append("👥 CLIENTES:")
                for c in clientes:
                    lineas.append(f"  • ID:{c['id']} | {c['nombre']}")

        elif intencion == Intencion.COMPRA:
            cafe_verde = queries.listar_cafe_verde()
            if cafe_verde:
                lineas.append("📥 INVENTARIO DE CAFÉ VERDE (MATERIA PRIMA):")
                for cv in cafe_verde:
                    prov_nombre = cv.get("proveedores", {}).get("nombre", "Desconocido") if cv.get("proveedores") else "Desconocido"
                    lineas.append(
                        f"  • ID:{cv['id']} | {cv['variedad']} ({cv['calidad']} - {cv['etapa']}) | "
                        f"Stock actual: {cv['cantidad_disponible_kg']} kg | Prov: {prov_nombre}"
                    )

        elif intencion == Intencion.GASTO:
            lineas.append("💸 Para registrar un gasto, indica: monto y descripción.")
            lineas.append("Ejemplo: 'Gasto de $100 en empaque' o 'Pagué $50 de luz'")

        elif intencion == Intencion.CIERRE:
            lineas.append("🔒 CIERRE DE MES:")
            lineas.append(
                "Al cerrar el mes se archivarán todos los datos del período "
                "y se calculará la utilidad neta."
            )
            lineas.append(
                "Stock remanente y deudas pendientes se arrastrarán al mes siguiente."
            )
            lineas.append("¿Deseas ver el resumen antes de confirmar el cierre?")

    except Exception as exc:
        logger.error("Error construyendo contexto BD: %s", exc, exc_info=True)
        lineas.append(f"[Error consultando base de datos: {exc}]")

    return "\n".join(lineas)


# ===========================================================================
# Endpoint principal: POST /api/chat
# ===========================================================================

@router.post("/chat", response_model=ChatResponse, summary="Enviar mensaje al agente")
async def chat_endpoint(request: Request, body: ChatRequest):
    """
    Endpoint principal del chat web.
    Recibe mensaje del usuario → clasifica intención → consulta BD
    → genera respuesta con Gemini → devuelve JSON al frontend.
    """
    session_id = _get_or_create_session(body)
    texto = body.mensaje.strip()

    # Guardar mensaje del usuario en historial de sesión
    _save_message(session_id, "user", texto)

    # ── 1. Clasificar intención (reutilizar agente existente) ───────────────
    intencion = clasificar_intencion(texto)
    logger.info(
        "[Chat %s] Intención: %s | Mensaje: %.100s",
        session_id[:8], intencion.value, texto,
    )

    # ── 2. Construir contexto desde BD (reutilizar queries existentes) ──────
    contexto_bd = await _build_context(intencion, texto)

    # ── 3. Generar respuesta con Gemini (reutilizar LLM existente) ──────────
    respuesta = generate_text(
        user_message=texto,
        context=contexto_bd,
        history=_get_history(session_id),
    )

    # Guardar respuesta del agente en historial
    _save_message(session_id, "assistant", respuesta)

    return ChatResponse(
        respuesta=respuesta,
        session_id=session_id,
        intencion=intencion.value,
        timestamp=datetime.utcnow().isoformat(),
    )


# ===========================================================================
# Endpoint: GET /api/history/{session_id}
# ===========================================================================

@router.get("/history/{session_id}", summary="Historial de conversación")
async def get_history(session_id: str):
    """Obtener historial de conversación de una sesión."""
    return {
        "session_id": session_id,
        "messages": _get_history(session_id),
        "count": len(_get_history(session_id)),
    }


# ===========================================================================
# Endpoint: DELETE /api/history/{session_id}
# ===========================================================================

@router.delete("/history/{session_id}", summary="Limpiar historial de sesión")
async def clear_history(session_id: str):
    """Elimina el historial de conversación de una sesión."""
    if session_id in _sessions:
        del _sessions[session_id]
    return {"status": "cleared", "session_id": session_id}
