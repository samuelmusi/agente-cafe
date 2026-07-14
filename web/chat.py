"""
web/chat.py
Endpoint principal del chat web. Orquesta el agente IA completo.
REUTILIZA todo el código existente del agente (classifier, parser, llm, queries).

Mejoras aplicadas:
  - Queries síncronas ejecutadas con run_in_executor para no bloquear el event loop
  - Contexto de ESQUEMA (no datos de negocio) para evitar alucinaciones del LLM
  - Las consultas de datos reales se fuerzan vía herramientas en agent/llm.py
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from functools import partial
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

# ── Reutilizar agente existente ────────────────────────────────────────────
from agent.classifier import Intencion, clasificar_intencion
from agent.intent_helpers import es_intencion_registro
from agent.llm import generate_text
from agent.parser import parsear_mensaje
from database.schema_info import INTENCION_TABLA, formatear_esquema_tabla

# ── Reutilizar base de datos ───────────────────────────────────────────────
# (las consultas de datos van por herramientas, no por contexto precargado)

# ── Reutilizar helpers ────────────────────────────────────────────────────
from utils.helpers import nombre_mes

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat"])

# Almacén de sesiones en memoria (para producción considerar Redis o tabla Supabase)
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

    # Evitar consumo ilimitado de memoria — ventana deslizante de 20 mensajes
    if len(_sessions[session_id]) > 20:
        _sessions[session_id] = _sessions[session_id][-20:]


# ===========================================================================
# Construcción de contexto desde la BD
# ===========================================================================

def _build_context_sync(intencion: Intencion, texto: str, session_id: str = "") -> str:
    """
    Construye contexto de ESQUEMA (estructura de tablas), NO datos de negocio.
    Los datos reales solo llegan al usuario vía herramientas (tools).
    """
    lineas: list[str] = [
        "⚠️ REGLA CRÍTICA: Este contexto solo describe la ESTRUCTURA de las tablas.",
        "Para mostrar datos reales (clientes, stock, ventas, etc.) DEBES llamar la herramienta correspondiente.",
        "NUNCA inventes nombres, cantidades, precios ni registros que no vengan de una herramienta.\n",
    ]

    try:
        # Detectar si el mensaje contiene datos estructurados (ej: "Nombre:", "Teléfono:")
        # Buscamos patrones más flexibles
        texto_lower = texto.lower()
        tiene_datos_estructurados = any(
            kw in texto_lower for kw in ["nombre", "telefono", "teléfono", "email", "correo", "direccion", "ruc", "cedula", "precio", "monto", "cantidad"]
        )

        # Revisar historial para detectar flujo de registro
        en_flujo_registro = False
        tabla_registro = None
        if session_id and session_id in _sessions:
            history = _sessions[session_id]
            for msg in reversed(history):
                if msg["role"] == "assistant":
                    if "ESQUEMA REAL — tabla" in msg["content"]:
                        # El mensaje anterior mostró un esquema, estamos en flujo de registro
                        en_flujo_registro = True
                        # Extraer nombre de la tabla del esquema
                        if "clientes" in msg["content"]:
                            tabla_registro = "clientes"
                        elif "ventas" in msg["content"]:
                            tabla_registro = "ventas"
                        elif "compras" in msg["content"]:
                            tabla_registro = "compras"
                        elif "gastos" in msg["content"]:
                            tabla_registro = "gastos"
                        break

        if es_intencion_registro(texto) or (en_flujo_registro and tiene_datos_estructurados):
            tabla = tabla_registro or INTENCION_TABLA.get(intencion.value)
            if tabla:
                # Si el mensaje contiene datos estructurados o estamos en flujo de registro
                if tiene_datos_estructurados or en_flujo_registro:
                    lineas.append(
                        f"📝 El usuario está enviando DATOS para registrar en tabla '{tabla}'. "
                        "EXTRAE los datos del mensaje y llama a la herramienta de registro correspondiente "
                        "con esos datos. Si faltan datos obligatorios, pídelos. Si están completos, "
                        "pide confirmación antes de llamar la herramienta con confirmar=True."
                    )
                else:
                    lineas.append(formatear_esquema_tabla(tabla))
                    lineas.append(
                        "\n📝 El usuario quiere REGISTRAR. Pide los campos obligatorios listados arriba. "
                        "No llames herramientas de escritura hasta que tengas los datos y el usuario confirme."
                    )
            else:
                lineas.append(
                    "📝 El usuario quiere registrar algo. Usa `consultar_esquema_tabla` "
                    "para ver la estructura real de la tabla antes de pedir datos."
                )

        elif intencion == Intencion.CLIENTE:
            lineas.append(formatear_esquema_tabla("clientes"))
            lineas.append("\n👥 Para listar o buscar clientes usa `listar_clientes` o `buscar_cliente`.")

        elif intencion == Intencion.INVENTARIO:
            lineas.append(formatear_esquema_tabla("cafe_tostado"))
            lineas.append("")
            lineas.append(formatear_esquema_tabla("cafe_verde"))
            lineas.append("\n📦 Para ver stock real usa `consultar_inventario`.")

        elif intencion == Intencion.VENTA:
            lineas.append(formatear_esquema_tabla("ventas"))
            lineas.append("\n💰 Para listar ventas usa `listar_ventas`. Para registrar, pide datos y confirma.")

        elif intencion == Intencion.COMPRA:
            lineas.append(formatear_esquema_tabla("compras"))
            lineas.append("\n📥 Para ver proveedores usa `listar_proveedores`.")

        elif intencion == Intencion.GASTO:
            lineas.append(formatear_esquema_tabla("gastos"))
            lineas.append("\n💸 Las categorías de gasto se muestran en el esquema (valores reales de la BD).")

        elif intencion == Intencion.REPORTE:
            lineas.append("📊 Para reportes contables usa `consultar_reporte(mes, anio)` con datos reales de la BD.")

        elif intencion == Intencion.CIERRE:
            now = datetime.now()
            lineas.append(
                f"🔒 Cierre contable de {nombre_mes(now.month)} {now.year}. "
                "Usa `consultar_reporte` para mostrar cifras reales antes de `cerrar_mes`."
            )

        elif intencion in (Intencion.DESCONOCIDO, Intencion.SALUDO):
            lineas.append(
                "Puedo ayudarte con clientes, inventario, ventas, compras, gastos y reportes. "
                "Toda la información viene de la base de datos — no invento datos."
            )

    except Exception as exc:
        logger.error("Error construyendo contexto de esquema: %s", exc, exc_info=True)
        lineas.append(f"[Error consultando esquema: {exc}]")

    return "\n".join(lineas)


async def _build_context(intencion: Intencion, texto: str, session_id: str = "") -> str:
    """
    Versión async: ejecuta _build_context_sync en el threadpool
    para no bloquear el event loop de FastAPI.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        partial(_build_context_sync, intencion, texto, session_id)
    )


# ===========================================================================
# Endpoint principal: POST /api/chat
# ===========================================================================

@router.post("/chat", response_model=ChatResponse, summary="Enviar mensaje al agente")
async def chat_endpoint(body: ChatRequest):
    """
    Endpoint principal del chat web.
    Recibe mensaje del usuario → clasifica intención → consulta BD
    → genera respuesta con Groq → devuelve JSON al frontend.
    """
    if not body.mensaje.strip():
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")

    session_id = _get_or_create_session(body)
    texto = body.mensaje.strip()

    # Guardar mensaje del usuario en historial de sesión
    _save_message(session_id, "user", texto)

    # ── 1. Clasificar intención ──────────────────────────────────────────
    intencion = clasificar_intencion(texto)
    logger.info(
        "[Chat %s] Intención: %s | Mensaje: %.100s",
        session_id[:8], intencion.value, texto,
    )

    try:
        # ── 2. Construir contexto desde BD (no bloquea el event loop) ────
        contexto_bd = await _build_context(intencion, texto, session_id)

        # ── 3. Generar respuesta con Groq (ejecutar en threadpool) ──────
        loop = asyncio.get_event_loop()
        respuesta = await loop.run_in_executor(
            None,
            partial(generate_text, texto, contexto_bd, _get_history(session_id), intencion)
        )
    except Exception as exc:
        logger.error("Error generando respuesta: %s", exc, exc_info=True)
        respuesta = (
            "❌ Hubo un error interno al procesar tu mensaje. "
            "Intenta de nuevo en unos segundos. Si persiste, contacta al administrador."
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
    history = _get_history(session_id)
    return {
        "session_id": session_id,
        "messages": history,
        "count": len(history),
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
