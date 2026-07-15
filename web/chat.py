"""
web/chat.py
Endpoint principal del chat web. Orquesta el agente IA completo.
REUTILIZA todo el código existente del agente (classifier, parser, llm, queries).

Mejoras aplicadas:
  - Queries síncronas ejecutadas con run_in_executor para no bloquear el event loop
  - Contexto de ESQUEMA (no datos de negocio) para evitar alucinaciones del LLM
  - Las consultas de datos reales se fuerzan vía herramientas en agent/llm.py
  - Estado de registro por sesión (no se detecta por string-matching frágil)
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from functools import partial
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field

from agent.classifier import Intencion, clasificar_intencion
from agent.intent_helpers import es_intencion_registro
from agent.llm import generate_text, transcribe_audio
from database.schema_info import INTENCION_TABLA, formatear_esquema_tabla
from utils.helpers import nombre_mes

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat"])

_DATO_KEYWORDS = [
    "nombre", "telefono", "teléfono", "email", "correo", "direccion", "dirección",
    "ruc", "cedula", "cédula", "precio", "monto", "cantidad", "kg", "vars",
]

_sessions: dict[str, dict] = {}


class ChatRequest(BaseModel):
    mensaje: str = Field(..., min_length=1, max_length=4000, description="Texto del usuario")
    session_id: Optional[str] = Field(None, description="ID de sesión para mantener historial")


class ChatResponse(BaseModel):
    respuesta: str = Field(..., description="Texto de respuesta del agente")
    session_id: str = Field(..., description="ID de sesión")
    intencion: str = Field(..., description="Intención detectada")
    timestamp: str = Field(..., description="ISO timestamp")


def _get_or_create_session(body: ChatRequest) -> str:
    return body.session_id or str(uuid.uuid4())


def _get_state(session_id: str) -> dict:
    if session_id not in _sessions:
        _sessions[session_id] = {
            "messages": [],
            "pending_registration": None,
        }
    return _sessions[session_id]


def _append_message(session_id: str, role: str, content: str) -> None:
    state = _get_state(session_id)
    state["messages"].append({
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    })
    if len(state["messages"]) > 20:
        state["messages"] = state["messages"][-20:]


def _mark_registration_start(session_id: str, tabla: str) -> None:
    state = _get_state(session_id)
    state["pending_registration"] = {
        "tabla": tabla,
        "intencion": INTENCION_TABLA,
    }


def _clear_registration(session_id: str) -> None:
    state = _get_state(session_id)
    state["pending_registration"] = None


def _build_context_sync(intencion: Intencion, texto: str, session_id: str = "") -> str:
    lineas: list[str] = [
        "⚠️ REGLA CRÍTICA: Este contexto solo describe la ESTRUCTURA de las tablas.",
        "Para mostrar datos reales (clientes, stock, ventas, etc.) DEBES llamar la herramienta correspondiente.",
        "NUNCA inventes nombres, cantidades, precios ni registros que no vengan de una herramienta.\n",
    ]

    try:
        texto_lower = texto.lower()
        tiene_datos = any(kw in texto_lower for kw in _DATO_KEYWORDS)
        state = _get_state(session_id) if session_id else {"pending_registration": None}
        pending = state.get("pending_registration")

        # Detectar confirmación de registro pendiente
        confirmando_registro = pending is not None and _detect_confirmation(texto, state.get("messages", []))
        
        quiere_registrar = es_intencion_registro(texto) or (pending is not None and tiene_datos) or confirmando_registro

        if quiere_registrar:
            tabla = None
            if pending:
                tabla = pending["tabla"]
            elif not confirmando_registro:
                tabla = INTENCION_TABLA.get(intencion.value)
                if tabla and es_intencion_registro(texto):
                    _mark_registration_start(session_id, tabla)

            if tabla:
                if tiene_datos or confirmando_registro:
                    # Si está confirmando un registro pendiente, incluir los datos extraídos del historial
                    if confirmando_registro and pending:
                        # Buscar la respuesta previa del asistente que pidió confirmación
                        historial = state.get("messages", [])
                        datos_extraidos = {}
                        for msg in reversed(historial):
                            content = msg.get("content", "")
                            if "Confirmación requerida" in content:
                                # Extraer datos de la respuesta del asistente
                                import re
                                for line in content.split('\n'):
                                    if ':' in line and not line.strip().startswith('#'):
                                        key, val = line.split(':', 1)
                                        key = key.strip().lstrip('-•* ').strip()
                                        val = val.strip()
                                        if val and val != 'No proporcionado' and val != 'No proporcionada':
                                            datos_extraidos[key.lower().replace(' ', '_').replace('á', 'a').replace('é', 'e').replace('í', 'i').replace('ó', 'o').replace('ú', 'u')] = val
                                break
                        
                        # Construir instrucción con los datos extraídos
                        if datos_extraidos:
                            lineas.append(
                                f"📝 El usuario CONFIRMÓ el registro en tabla '{tabla}'. "
                                f"Llama a la herramienta de registro correspondiente con estos datos EXTRAÍDOS DEL MENSAJE ANTERIOR: {datos_extraidos} "
                                f"y confirmar=True. No pidas más confirmaciones, ejecuta la herramienta directamente."
                            )
                        else:
                            lineas.append(
                                f"📝 El usuario CONFIRMÓ el registro en tabla '{tabla}'. "
                                "Llama a la herramienta de registro correspondiente con confirmar=True y los datos que extrajiste del mensaje anterior. "
                                "No pidas más confirmaciones, ejecuta la herramienta directamente."
                            )
                    else:
                        lineas.append(
                            f"📝 El usuario está enviando DATOS para registrar en tabla '{tabla}'. "
                            "EXTRAE los valores explícitos del mensaje (no inventes) y llama a la herramienta "
                            "de registro correspondiente. Si faltan campos obligatorios, pídelos sin inventar valores. "
                            "Si están completos, pide confirmación ANTES de llamar la herramienta con confirmar=True."
                        )
                else:
                    if not pending:
                        _mark_registration_start(session_id, tabla)
                    lineas.append(formatear_esquema_tabla(tabla))
                    lineas.append(
                        "\n📝 El usuario quiere REGISTRAR. Pide SOLO los campos obligatorios listados arriba. "
                        "No llames herramientas de escritura hasta que el usuario envíe datos reales y confirme."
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

        elif intencion == Intencion.PROVEEDOR:
            lineas.append(formatear_esquema_tabla("proveedores"))
            lineas.append("\n🏭 Para listar proveedores usa `listar_proveedores`.")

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
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        partial(_build_context_sync, intencion, texto, session_id),
    )


def _detect_confirmation(texto: str, history: list[dict]) -> bool:
    texto_norm = texto.strip().lower()
    if texto_norm in {"sí, registrar", "si, registrar", "sí registrar", "si registrar",
                       "confirmo", "confirmar", "acepto", "ok", "ok registrar", "dale",
                       "perfecto", "de acuerdo"}:
        return True
    for msg in reversed(history[-6:]):
        content = msg.get("content", "")
        if isinstance(content, str) and "confirmación requerida" in content.lower():
            return False
    return False


@router.post("/chat", response_model=ChatResponse, summary="Enviar mensaje al agente")
async def chat_endpoint(body: ChatRequest):
    if not body.mensaje.strip():
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")

    session_id = _get_or_create_session(body)
    texto = body.mensaje.strip()

    _append_message(session_id, "user", texto)

    intencion = clasificar_intencion(texto)
    logger.info("[Chat %s] Intención: %s | Mensaje: %.100s", session_id[:8], intencion.value, texto)

    state = _get_state(session_id)
    history = state["messages"]

    if state.get("pending_registration") and _detect_confirmation(texto, history):
        _clear_registration(session_id)

    try:
        contexto_bd = await _build_context(intencion, texto, session_id)
        loop = asyncio.get_event_loop()
        respuesta = await loop.run_in_executor(
            None,
            partial(generate_text, texto, contexto_bd, history, intencion),
        )
    except Exception as exc:
        logger.error("Error generando respuesta: %s", exc, exc_info=True)
        respuesta = (
            "❌ Hubo un error interno al procesar tu mensaje. "
            "Intenta de nuevo en unos segundos. Si persiste, contacta al administrador."
        )

    _append_message(session_id, "assistant", respuesta)

    return ChatResponse(
        respuesta=respuesta,
        session_id=session_id,
        intencion=intencion.value,
        timestamp=datetime.utcnow().isoformat(),
    )


@router.get("/history/{session_id}", summary="Historial de conversación")
async def get_history(session_id: str):
    state = _get_state(session_id)
    return {
        "session_id": session_id,
        "messages": state["messages"],
        "count": len(state["messages"]),
    }


@router.delete("/history/{session_id}", summary="Limpiar historial de sesión")
async def clear_history(session_id: str):
    if session_id in _sessions:
        del _sessions[session_id]
    return {"status": "cleared", "session_id": session_id}


@router.post("/transcribe", summary="Transcribir audio a texto")
async def transcribe_endpoint(
    audio: UploadFile = File(..., description="Archivo de audio (webm, mp3, wav, etc.)"),
    session_id: str = Form(None, description="ID de sesión opcional"),
):
    """
    Transcribe un archivo de audio usando Groq Whisper.
    Devuelve el texto transcrito y el session_id.
    """
    if not audio.content_type or not audio.content_type.startswith('audio/'):
        raise HTTPException(status_code=400, detail="El archivo debe ser de tipo audio")
    
    # Guardar session_id si no se proporcionó
    if not session_id:
        session_id = str(uuid.uuid4())
    
    try:
        # Leer archivo de audio
        audio_bytes = await audio.read()
        
        # Transcribir usando la función del agente (ejecutar en executor para no bloquear)
        loop = asyncio.get_event_loop()
        import tempfile
        from pathlib import Path
        
        # Crear archivo temporal
        suffix = Path(audio.filename or 'audio.webm').suffix
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = Path(tmp.name)
        
        try:
            transcript = await loop.run_in_executor(
                None,
                partial(transcribe_audio, tmp_path)
            )
        finally:
            # Limpiar archivo temporal
            try:
                tmp_path.unlink()
            except:
                pass
        
        return {
            "text": transcript,
            "session_id": session_id,
        }
        
    except Exception as exc:
        logger.error("Error transcribiendo audio: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error al transcribir el audio")
