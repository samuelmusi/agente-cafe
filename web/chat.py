"""
web/chat.py
Endpoint principal del chat web.

Orquesta el agente IA con arquitectura event-sourcing:
1. Clasifica la intención del mensaje
2. Para CONSULTAS: ejecuta herramienta directamente (anti-alucinación)
3. Para REGISTROS: el LLM extrae datos y llama registrar_evento()
4. El evento queda en eventos_negocio; triggers de PostgreSQL procesan en background

BUG 6 FIX: Endpoints de eventos usan los campos reales de eventos_negocio.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from functools import partial
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agent.classifier import Intencion, clasificar_intencion
from agent.intent_helpers import es_intencion_registro, herramienta_forzada, extraer_nombre_propio, extraer_nombre_nuevo, extraer_nombre_edicion, extraer_nombre_proveedor_compra
from agent.parser import parsear_mensaje, es_nombre_plausible
from agent.tools import (
    registrar_evento,
    consultar_inventario,
    consultar_entidades,
    consultar_resumen_hoy,
    eliminar_entidad,
    editar_entidad,
    datos_entidad_faltantes,
    mensaje_datos_entidad_requeridos,
    mensaje_registro_entidad_completo,
)
from agent.llm import generate_text
from auth import require_api_key
from database import queries
from database.models import EventoNegocioCreate
from utils.helpers import asegurar_uuid

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat"])


def _menciona_proveedor(t: str) -> bool:
    """Detecta la palabra proveedor (incluye typos comunes)."""
    return any(
        w in t for w in ("proveedor", "proveedores", "provedor", "provedores", "povedor", "povedores")
    )


def _menciona_campo(texto: str, campo: str) -> bool:
    """True si el usuario menciona explícitamente el campo a editar."""
    t = texto.lower()
    if campo == "telefono":
        return any(
            w in t
            for w in ("teléfono", "telefono", "celular", "número", "numero", "num", "números")
        )
    return any(
        w in t
        for w in ("dirección", "direccion", "direcion", "ubicación", "ubicacion", "domicilio", "lugar")
    )


def _resumen_tostado_disponible() -> str:
    """Resumen de café tostado disponible por tipo (para preguntar en ventas)."""
    try:
        inventario = queries.obtener_inventario()
        tostado = [p for p in inventario if p.get("tipo_producto") == "tostado"]
        if not tostado:
            return ""
        partes = []
        for p in tostado:
            tipo = p.get("tipo_tostado") or ""
            kg = p.get("cantidad_disponible_kg", 0) or 0
            partes.append(f"{tipo} ({kg}kg)")
        return ", ".join(partes)
    except Exception:
        return ""


# Guías para cuando el usuario quiere registrar algo pero le faltan datos o
# escribió un mensaje vago. Confirma la intención, lista qué necesita y da
# un ejemplo completo para que sepa cómo redactarlo.
_GUIAS = {
    "compra": (
        "📥 ¿Quieres registrar una **compra de café verde**?\n\n"
        "Necesito:\n"
        "- 🏭 **Proveedor** (ya registrado, obligatorio)\n"
        "- 🌱 **Lote** (obligatorio, ej: 'lote 1')\n"
        "- ⚖️ **Kilos** (ej: 100kg)\n"
        "- 💵 **Precio por kilo** (ej: $9)\n"
        "Opcional: nombre del café (ej: 'lote 2 amanecer').\n\n"
        "Ejemplo: 'Compré 100kg de café verde al proveedor lucas lote 1 a $9 el kilo'."
    ),
    "venta": (
        "💰 ¿Quieres registrar una **venta de café tostado**?\n\n"
        "Necesito:\n"
        "- 👥 **Cliente** (ya registrado, obligatorio)\n"
        "- ☕ **Tipo de tostado** (claro/medio/oscuro/intenso — obligatorio)\n"
        "- ⚖️ **Kilos** (ej: 50kg)\n"
        "- 💵 **Precio por kilo** (ej: $18)\n\n"
        "Ejemplo: 'Vendí 50kg de café tostado oscuro a Jesús a $18 el kilo'."
    ),
    "tostado": (
        "☕ ¿Quieres hacer un **tostado**?\n\n"
        "Necesito:\n"
        "- 🌱 **Lote de café verde** del que se tuesta (obligatorio, ej: 'lote 1')\n"
        "- ☕ **Tipo de tostado** (claro/medio/oscuro/intenso — obligatorio)\n"
        "- ⚖️ **Kilos de verde** a tostar\n\n"
        "El sistema descuenta del verde y agrega café tostado de ese lote.\n\n"
        "Ejemplo: 'Tosté 50kg del lote 1 de café verde medio'."
    ),
    "cliente": (
        "👥 ¿Quieres registrar un **cliente**?\n\n"
        "Necesito:\n"
        "- 🧑 **Nombre** (obligatorio)\n"
        "- 📞 **Teléfono** (obligatorio, ej: 04127197123)\n"
        "- 📍 **Dirección** (obligatoria, ej: Maracay)\n"
        "Opcional: ☕ tipo de tostado preferido (claro/medio/intenso), "
        "🌱 acidez, ✍️ nota de sabor.\n\n"
        "Ejemplo: 'Registra como cliente a Carlos, su teléfono es 04127197123, "
        "su dirección es Maracay y prefiere tostado medio'."
    ),
    "proveedor": (
        "🏭 ¿Quieres registrar un **proveedor**?\n\n"
        "Necesito:\n"
        "- 🧑 **Nombre** (obligatorio)\n"
        "- 📞 **Teléfono** (obligatorio, ej: 04127197123)\n"
        "- 📍 **Dirección** (obligatoria, ej: Maracay)\n\n"
        "Ejemplo: 'Registra como proveedor a lucas, su teléfono es 02438870, "
        "su dirección es barina'."
    ),
}


def _guia_registro(tipo: str, extras: list[str] | None = None) -> str:
    """Devuelve la guía para registrar `tipo` (compra/venta/tostado).
    Si `extras` se pasa, se añaden al final como preguntas concretas."""
    base = _GUIAS.get(tipo, "")
    if extras:
        base += "\n\n" + "\n".join(extras)
    return base

# Estado de sesiones en memoria (simple, sin Redis por ahora)
_sessions: dict[str, dict] = {}
_sessions_ultima_actividad: dict[str, float] = {}
_MAX_SESIONES = 200
# Sesiones inactivas por más de 24h se descartan.
_TIMEOUT_SESION = 24 * 60 * 60.0


class ChatRequest(BaseModel):
    mensaje: str = Field(..., min_length=1, max_length=4000, description="Texto del usuario")
    session_id: Optional[str] = Field(None, description="ID de sesión para mantener historial")


class ChatResponse(BaseModel):
    respuesta: str = Field(..., description="Texto de respuesta del agente")
    session_id: str = Field(..., description="ID de sesión")
    intencion: str = Field(..., description="Intención detectada")
    timestamp: str = Field(..., description="ISO timestamp")


def _get_or_create_session(body: ChatRequest) -> str:
    return asegurar_uuid(body.session_id)


def _get_state(session_id: str) -> dict:
    import time
    ahora = time.time()
    # Limpiar sesiones viejas o cuando se supera el máximo (evita memory leak).
    if len(_sessions) >= _MAX_SESIONES:
        viejas = [
            sid for sid, t in _sessions_ultima_actividad.items()
            if ahora - t > _TIMEOUT_SESION
        ]
        for sid in viejas:
            _sessions.pop(sid, None)
            _sessions_ultima_actividad.pop(sid, None)
        if len(_sessions) >= _MAX_SESIONES and _sessions_ultima_actividad:
            sid_vieja = min(_sessions_ultima_actividad, key=_sessions_ultima_actividad.get)
            _sessions.pop(sid_vieja, None)
            _sessions_ultima_actividad.pop(sid_vieja, None)
    if session_id not in _sessions:
        _sessions[session_id] = {"messages": []}
    _sessions_ultima_actividad[session_id] = ahora
    return _sessions[session_id]


def _append_message(session_id: str, role: str, content: str) -> None:
    state = _get_state(session_id)
    state["messages"].append({
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    })
    # Mantener solo los últimos 30 mensajes (en memoria)
    if len(state["messages"]) > 30:
        state["messages"] = state["messages"][-30:]


def _build_context_sync(intencion: Intencion, texto: str, session_id: str = "") -> str:
    """
    Genera contexto compacto para el LLM.
    Para registros: indica qué tipo de evento debe crear.
    Para consultas: indica qué herramienta usar.
    """
    lineas: list[str] = []

    try:
        t = texto.lower()
        quiere_registrar = es_intencion_registro(texto)

        if quiere_registrar:
            # Indicar al LLM qué tipo_evento usar según la intención
            tipo_map = {
                Intencion.VENTA:            ("venta", "extrae: cliente, producto (Café Tostado), tipo_tostado (OBLIGATORIO: claro/medio/oscuro/intenso), cantidad_kg, precio_kg, metodo_pago. Si el usuario NO dice el tipo de tostado, PÍDELO (hay distintos tipos en inventario): no pongas 'medio' por defecto."),
                Intencion.COMPRA:           ("compra", "OBLIGATORIO: lote (ej 'lote 2'), proveedor, cantidad_kg, precio_kg. OPCIONAL: nombre del café, etapa pergamino/verde, calidad, variedad, origen. Si no hay lote, PÍDELO: no inventes uno."),
                Intencion.GASTO:            ("gasto", "extrae: descripcion, monto, categoria (Empaque/Servicios/Transporte/etc.)"),
                Intencion.CLIENTE:          ("cliente_nuevo", "extrae: nombre (la persona REAL, NUNCA el verbo 'registra' ni relleno), telefono, direccion. OPCIONAL: tipo_tostado (claro/medio/intenso), acidez, notas_sabor. NUNCA inventes datos."),
                Intencion.CLIENTE_NUEVO:    ("cliente_nuevo", "extrae: nombre (la persona REAL, NUNCA el verbo 'registra' ni relleno), telefono, direccion. OPCIONAL: tipo_tostado (claro/medio/intenso), acidez, notas_sabor. NUNCA inventes datos."),
                Intencion.PROVEEDOR:        ("proveedor_nuevo", "extrae: nombre (la persona/empresa REAL, NUNCA el verbo 'registra'), telefono, direccion"),
                Intencion.PROVEEDOR_NUEVO:  ("proveedor_nuevo", "extrae: nombre (la persona/empresa REAL, NUNCA el verbo 'registra'), telefono, direccion"),
                Intencion.TOSTADO:          ("tostado", "extrae: tipo_tostado (medio/oscuro/claro; 'intenso' es igual a 'oscuro'), cantidad_usada_kg, cantidad_resultante_kg, lote (qué lote de verde se usa y queda como lote de origen del tostado), tiempo_minutos (opcional)"),
                Intencion.PAGO:             ("pago", "extrae: tipo (entrada=cobro al cliente / salida=pago al proveedor), nombre, monto, metodo_pago"),
                Intencion.MERMA:            ("merma", "extrae: producto, cantidad_kg, motivo"),
                Intencion.AJUSTE_INVENTARIO: ("ajuste_inventario", "extrae: producto, cantidad_kg, motivo"),
            }

            info = tipo_map.get(intencion)
            if info:
                tipo_evento, instruccion = info
                lineas.append(
                    f"📝 El usuario quiere REGISTRAR. Usa la herramienta `registrar_evento` con:\n"
                    f"  - tipo_evento: \"{tipo_evento}\"\n"
                    f"  - payload_json: {{{instruccion}}}\n"
                    f"  - mensaje_usuario: el mensaje original del usuario\n\n"
                    f"Para CLIENTES/PROVEEDORES: nombre + teléfono + dirección son OBLIGATORIOS. "
                    f"Si falta alguno, PIDE exactamente cuál falta y NO registres incompleto.\n"
                    f"Si el mensaje ya tiene todos los datos, REGÍSTRALO DIRECTAMENTE sin pedir confirmación.\n"
                    f"Si faltan datos importantes (como nombre o cantidad), pídelos brevemente."
                )
            else:
                lineas.append(
                    "📝 El usuario quiere registrar algo. Usa `registrar_evento` con el tipo_evento adecuado. "
                    "Extrae todos los datos que puedas del mensaje. Si falta información crítica, pídela."
                )

        elif intencion == Intencion.HISTORIAL:
            lineas.append("📜 Usa `consultar_resumen_hoy` para ver el resumen de eventos de hoy.")

        elif intencion == Intencion.INVENTARIO:
            lineas.append("📦 Usa `consultar_inventario` para ver el stock real.")

        elif intencion in (Intencion.CLIENTE, Intencion.CLIENTE_NUEVO):
            lineas.append("👥 Usa `consultar_entidades` con tipo='cliente' para listar o buscar clientes.")

        elif intencion in (Intencion.PROVEEDOR, Intencion.PROVEEDOR_NUEVO):
            lineas.append("🏭 Usa `consultar_entidades` con tipo='proveedor' para listar o buscar proveedores.")

        elif intencion in (Intencion.SALUDO, Intencion.DESCONOCIDO):
            lineas.append(
                "Puedo ayudarte con: registrar clientes, proveedores, ventas, compras, gastos, "
                "tostados, pagos. También puedo consultar tu inventario y listar clientes/proveedores. "
                "¡Dime qué necesitas en lenguaje normal!"
            )

    except Exception as exc:
        logger.error("Error construyendo contexto: %s", exc, exc_info=True)

    return "\n".join(lineas)


async def _build_context(intencion: Intencion, texto: str, session_id: str = "") -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        partial(_build_context_sync, intencion, texto, session_id),
    )


def _respuesta_por_defecto(intencion: Intencion, texto: str) -> str:
    """Respuesta fallback cuando el LLM no devuelve respuesta útil."""
    respuestas = {
        Intencion.VENTA: _guia_registro(
            "venta",
            extras=["👉 ¿Cuántos kilos y a qué precio el kilo?"],
        ),
        Intencion.COMPRA: _guia_registro(
            "compra",
            extras=["👉 ¿Cuántos kilos y a qué precio el kilo?"],
        ),
        Intencion.TOSTADO: _guia_registro(
            "tostado",
            extras=["👉 ¿Cuántos kilos quieres tostar?"],
        ),
        Intencion.GASTO: (
            "💸 Voy a registrar el gasto.\n"
            "Dame el monto, descripción y categoría."
        ),
        Intencion.CLIENTE: "👥 ¿Quieres ver tus clientes o registrar uno nuevo?",
        Intencion.CLIENTE_NUEVO: _guia_registro(
            "cliente",
            extras=["👉 ¿Cuál es el nombre, teléfono y dirección?"],
        ),
        Intencion.PROVEEDOR: "🏭 ¿Quieres ver tus proveedores o registrar uno nuevo?",
        Intencion.PROVEEDOR_NUEVO: _guia_registro(
            "proveedor",
            extras=["👉 ¿Cuál es el nombre, teléfono y dirección?"],
        ),
        Intencion.PAGO: "💳 Para registrar un pago dime: quién pagó (o a quién pagaste) y cuánto.",
        Intencion.INVENTARIO: "📦 Consultando inventario...",
        Intencion.REPORTE: "📊 Generando reporte contable...",
        Intencion.CIERRE: "🔒 Iniciando cierre del mes...",
        Intencion.SALUDO: "¡Hola! ☕ Soy tu asistente de tostadora. ¿En qué te ayudo hoy?",
    }
    return respuestas.get(intencion, "¿En qué te puedo ayudar? Cuéntame lo que pasó en tu negocio.")


def _crear_evento_sync(texto: str, tipo_evento: str, session_id: str):
    """Guarda el mensaje como evento de auditoría (no bloquea)."""
    try:
        queries.insertar_evento(EventoNegocioCreate(
            tipo_evento=tipo_evento,
            payload_json={},
            mensaje_original_usuario=texto,
            session_id=session_id,
        ))
    except Exception as e:
        logger.warning("No se pudo guardar evento de auditoría: %s", e)


def _ejecutar_via_rapida(intencion: Intencion, texto: str, session_id: str) -> str | None:
    """
    Motor de Vía Rápida (Fast-Path Engine):
    Ejecuta la intención de forma determinista en <100ms si el mensaje tiene datos completos.
    Retorna None si se requiere procesamiento por LLM.
    """
    try:
        t = texto.lower().strip()

        # 0. Saludos y bienvenida instantáneos (< 0.001s)
        if intencion == Intencion.SALUDO:
            return "¡Hola! ☕ Soy tu asistente de tostadora. ¿En qué te puedo ayudar hoy? Puedo registrar ventas, compras, gastos, tostados y consultar tu inventario."

        # 1. Consultas, ediciones y eliminaciones
        forced_tool = herramienta_forzada(intencion, texto)
        if forced_tool:
            if forced_tool == "consultar_inventario":
                return consultar_inventario()
            if forced_tool == "consultar_resumen_hoy":
                return consultar_resumen_hoy()
            if forced_tool == "consultar_entidades":
                tipo = "proveedor" if _menciona_proveedor(t) else "cliente"
                nombre = extraer_nombre_propio(texto)
                if nombre and nombre.lower() in ("cliente", "clientes", "proveedor", "proveedores", "provedor", "provedores", "povedor", "povedores", "proveedore", "todos", "todas", "lista", "muestra", "ver", "tengo", "hay", "registrados", "registrado", "registradas", "muéstrame", "muestrame", "tengos", "losproveedores", "losclientes", "elproveedor", "elcliente"):
                    nombre = None
                return consultar_entidades(tipo=tipo, nombre=nombre)
            if forced_tool == "eliminar_entidad":
                tipo = "proveedor" if _menciona_proveedor(t) else "cliente"
                nombre = extraer_nombre_propio(texto)
                if nombre:
                    return eliminar_entidad(tipo=tipo, nombre=nombre)
            if forced_tool == "editar_entidad":
                tipo = "proveedor" if _menciona_proveedor(t) else "cliente"
                nombre = extraer_nombre_edicion(texto)
                if nombre:
                    entidades = parsear_mensaje(texto)
                    return editar_entidad(
                        tipo=tipo,
                        nombre=nombre,
                        # Solo se edita un campo si el usuario lo menciona explícitamente,
                        # así "edita al proveedor X y coloca como nombre luis" no toca
                        # teléfono/dirección.
                        telefono=entidades.telefono if _menciona_campo(texto, "telefono") else None,
                        direccion=entidades.direccion if _menciona_campo(texto, "direccion") else None,
                        nombre_nuevo=extraer_nombre_nuevo(texto),
                    )

        # 2. Eventos estructurados con parser
        entidades = parsear_mensaje(texto)

        if intencion == Intencion.VENTA:
            if not entidades.cantidad or not entidades.precio:
                return _guia_registro(
                    "venta",
                    extras=["👉 ¿Cuántos kilos y a qué precio el kilo?"],
                )
            cliente = entidades.nombre_cliente or extraer_nombre_propio(texto)
            if not cliente or cliente.lower() in ("cliente", "clientes", "cafe", "café", "tostado", "tostados"):
                return _guia_registro(
                    "venta",
                    extras=["👥 **¿A quién le vendiste?** El cliente debe estar registrado."],
                )
            # El café tostado se identifica por TIPO (claro/medio/oscuro/intenso):
            # hay distintos tostados en inventario y se descuenta el del tipo vendido.
            tipo_tostado = entidades.tipo_tostado
            if not tipo_tostado:
                disponibles = _resumen_tostado_disponible()
                extras = ["☕ **¿Qué tipo de tostado le vendiste?**"]
                if disponibles:
                    extras.append(f"📦 Disponible ahora: **{disponibles}**")
                else:
                    extras.append(
                        "⚠️ No hay café tostado disponible todavía. "
                        "Primero registra un tostado (ej: 'Tosté 50kg del lote 1 medio')."
                    )
                return _guia_registro("venta", extras=extras)
            payload = {
                "cliente": cliente,
                "producto": "Café Tostado",
                "tipo_tostado": tipo_tostado,
                "cantidad_kg": entidades.cantidad,
                "precio_kg": entidades.precio,
                "metodo_pago": "efectivo",
            }
            return registrar_evento("venta", payload, mensaje_usuario=texto, session_id=session_id)

        if intencion == Intencion.COMPRA:
            if not entidades.cantidad or not entidades.precio:
                return _guia_registro(
                    "compra",
                    extras=["👉 ¿Cuántos kilos y a qué precio el kilo?"],
                )
            proveedor = entidades.nombre_proveedor or extraer_nombre_proveedor_compra(texto)
            # CRÍTICO (lotes): el café verde se identifica por lote. Si no lo dijo, se pregunta.
            extras = []
            if not entidades.lote:
                extras.append("🌱 **¿En qué lote lo registro?**")
            if not proveedor:
                extras.append("🏭 **¿De qué proveedor es la compra?** (debe estar registrado)")
            if extras:
                return _guia_registro("compra", extras=extras)
            payload = {
                "proveedor": proveedor,
                "producto": "Café Verde",
                "lote": entidades.lote,
                "etapa": "verde",
                "calidad": "AA",
                "cantidad_kg": entidades.cantidad,
                "precio_kg": entidades.precio,
            }
            if entidades.nombre_cafe:
                payload["nombre"] = entidades.nombre_cafe
            # Anti-alucinación: variedad/origen solo si el usuario los mencionó.
            if entidades.variedad:
                payload["variedad"] = entidades.variedad
            if entidades.origen:
                payload["origen"] = entidades.origen
            return registrar_evento("compra", payload, mensaje_usuario=texto, session_id=session_id)

        if intencion in (Intencion.CLIENTE_NUEVO, Intencion.CLIENTE):
            nombre = entidades.nombre_cliente or extraer_nombre_propio(texto)
            if es_intencion_registro(texto):
                # Anti-alucinación: nunca registrar nombres falsos/relleno.
                if not es_nombre_plausible(nombre):
                    return _guia_registro("cliente")
                payload = {
                    "nombre": nombre,
                    "telefono": entidades.telefono or "",
                    "direccion": entidades.direccion or "",
                }
                # Preferencias opcionales del cliente.
                if entidades.tipo_tostado:
                    payload["tipo_tostado"] = entidades.tipo_tostado
                if entidades.acidez:
                    payload["acidez"] = entidades.acidez
                if entidades.notas_sabor:
                    payload["notas_sabor"] = entidades.notas_sabor
                # Nombre + teléfono + dirección son OBLIGATORIOS:
                # registrar completo solo si están todos; si no, mostrar cuáles faltan.
                faltan = datos_entidad_faltantes(payload)
                if faltan:
                    return mensaje_datos_entidad_requeridos("cliente", nombre, faltan)
                return registrar_evento("cliente_nuevo", payload, mensaje_usuario=texto, session_id=session_id)

        if intencion in (Intencion.PROVEEDOR_NUEVO, Intencion.PROVEEDOR):
            nombre = entidades.nombre_proveedor or extraer_nombre_propio(texto)
            if es_intencion_registro(texto):
                if not es_nombre_plausible(nombre):
                    return _guia_registro("proveedor")
                payload = {
                    "nombre": nombre,
                    "telefono": entidades.telefono or "",
                    "direccion": entidades.direccion or "",
                }
                faltan = datos_entidad_faltantes(payload)
                if faltan:
                    return mensaje_datos_entidad_requeridos("proveedor", nombre, faltan)
                return registrar_evento("proveedor_nuevo", payload, mensaje_usuario=texto, session_id=session_id)

        if intencion == Intencion.TOSTADO:
            if not entidades.cantidad:
                return _guia_registro(
                    "tostado",
                    extras=["👉 ¿Cuántos kilos quieres tostar?"],
                )
            # El tostado descuenta del lote de café verde: hay que saber de cuál.
            extras = []
            if not entidades.tipo_tostado:
                extras.append("☕ **¿Qué tipo de tostado?** (claro/medio/oscuro/intenso)")
            if not entidades.lote:
                extras.append("🌱 **¿De qué lote de café verde lo tostaste?**")
            if extras:
                return _guia_registro("tostado", extras=extras)
            payload = {
                "tipo_tostado": entidades.tipo_tostado,
                "cantidad_usada_kg": entidades.cantidad,
                "cantidad_resultante_kg": entidades.cantidad,
                "tiempo_minutos": 15,
                "lote": entidades.lote,
            }
            if entidades.origen:
                payload["origen"] = entidades.origen
            if entidades.variedad:
                payload["variedad"] = entidades.variedad
            return registrar_evento("tostado", payload, mensaje_usuario=texto, session_id=session_id)

        if intencion == Intencion.GASTO and entidades.precio:
            payload = {
                "monto": entidades.precio,
                "categoria": "General",
                "descripcion": texto,
            }
            return registrar_evento("gasto", payload, mensaje_usuario=texto, session_id=session_id)

    except Exception as exc:
        logger.warning("Vía rápida falló, continuando con LLM: %s", exc)

    return None


@router.post("/chat", response_model=ChatResponse, summary="Enviar mensaje al agente")
async def chat_endpoint(body: ChatRequest):
    """
    Endpoint principal del chat.

    Flujo:
    1. Clasifica intención.
    2. VÍA RÁPIDA (Fast-Path): Si el mensaje es claro y estructurado, ejecuta herramienta en <100ms en executor.
    3. Si la orden es compleja/ambigua, invoca el LLM de baja latencia (Groq).
    4. Respuesta inmediata al usuario.
    """
    if not body.mensaje.strip():
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")

    session_id = _get_or_create_session(body)
    texto = body.mensaje.strip()

    _append_message(session_id, "user", texto)

    intencion = clasificar_intencion(texto)
    logger.info(
        "[Chat %s] Intención: %s | Mensaje: %.100s",
        session_id[:8], intencion.value, texto
    )

    state = _get_state(session_id)
    # Enviar solo los últimos 5 mensajes al LLM para reducir tokens y latencia.
    # Para operaciones deterministas la vía rápida ya maneja sin historial.
    history = state["messages"][-5:]

    # Guardar evento de auditoría en background (no bloquea la respuesta)
    tipos_validos = ["venta", "merma", "tostado", "cliente_nuevo", "compra", "consulta", "proveedor_nuevo", "pago", "ajuste_inventario", "gasto"]
    tipo_evento_audit = intencion.value.lower() if intencion.value.lower() in tipos_validos else "consulta"

    async def _guardar_evento_audit():
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                partial(_crear_evento_sync, texto, tipo_evento_audit, session_id)
            )
        except Exception as e:
            logger.warning("Error guardando auditoría: %s", e)

    asyncio.create_task(_guardar_evento_audit())

    # INTENTO 1: VÍA RÁPIDA (< 100ms) ejecutado en executor asíncrono
    loop = asyncio.get_event_loop()
    respuesta_rapida = await loop.run_in_executor(
        None,
        partial(_ejecutar_via_rapida, intencion, texto, session_id)
    )

    if respuesta_rapida:
        logger.info("⚡ Respuesta generada por Vía Rápida (<100ms) para intención %s", intencion.value)
        _append_message(session_id, "assistant", respuesta_rapida)
        return ChatResponse(
            respuesta=respuesta_rapida,
            session_id=session_id,
            intencion=intencion.value,
            timestamp=datetime.utcnow().isoformat(),
        )

    # INTENTO 2: GENERACIÓN LLM DE BAJA LATENCIA
    try:
        contexto_bd = await _build_context(intencion, texto, session_id)
        loop = asyncio.get_event_loop()
        respuesta_agente = await loop.run_in_executor(
            None,
            partial(generate_text, texto, contexto_bd, history, intencion),
        )

        if not respuesta_agente or len(respuesta_agente.strip()) < 5:
            respuesta_agente = _respuesta_por_defecto(intencion, texto)

        respuesta_final = respuesta_agente

    except Exception as exc:
        logger.error("Error generando respuesta: %s", exc, exc_info=True)
        respuesta_final = _respuesta_por_defecto(intencion, texto)

    _append_message(session_id, "assistant", respuesta_final)

    return ChatResponse(
        respuesta=respuesta_final,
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


@router.get("/events/{session_id}/status", summary="Estado de eventos de una sesión")
async def event_status(session_id: str):
    """Polling endpoint para frontend."""
    try:
        logger.debug("Consultando eventos para session_id: %s", session_id)
        eventos = queries.listar_eventos_por_session(session_id)
        logger.debug("Eventos encontrados: %d", len(eventos))
        return {
            "session_id": session_id,
            "eventos": eventos,
        }
    except Exception as exc:
        logger.error("Error obteniendo estado eventos: session_id=%s, error=%s", session_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error consultando eventos")


@router.get("/debug/eventos-recientes", summary="Diagnóstico: eventos recientes y su estado")
async def debug_eventos_recientes(api_key: str = Depends(require_api_key)):
    """Endpoint de diagnóstico protegido. Requiere X-API-Key header."""
    try:
        eventos = queries.listar_eventos_recientes(limit=10)
        inventario = queries.obtener_inventario()
        clientes = queries.listar_entidades(tipo="cliente")
        proveedores = queries.listar_entidades(tipo="proveedor")

        # Contar eventos por estado
        estados = {}
        for e in eventos:
            estado = e.get("estado_procesamiento", "desconocido")
            estados[estado] = estados.get(estado, 0) + 1

        return {
            "eventos_recientes": eventos,
            "estados_procesamiento": estados,
            "inventario_count": len(inventario),
            "clientes_count": len(clientes),
            "proveedores_count": len(proveedores),
        }
    except Exception as exc:
        logger.error("Error en diagnóstico: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error consultando diagnóstico")


@router.post("/debug/reprocesar-pendientes", summary="Reprocesar eventos pendientes")
async def reprocesar_pendientes(api_key: str = Depends(require_api_key)):
    """Reprocesa eventos con estado 'pendiente' manualmente. Requiere X-API-Key header."""
    try:
        # Obtener eventos pendientes
        db = queries.get_client()
        resp = (
            db.table("eventos_negocio")
            .select("*")
            .eq("estado_procesamiento", "pendiente")
            .limit(50)
            .execute()
        )

        eventos_pendientes = resp.data or []
        reprocesados = 0

        for evento in eventos_pendientes:
            evento_id = evento.get("id")
            # Intentar actualizar estado a 'completo' para forzar reprocesamiento
            try:
                db.table("eventos_negocio").update({
                    "estado_procesamiento": "completo"
                }).eq("id", evento_id).execute()
                reprocesados += 1
                logger.info("Reprocesando evento: %s", evento_id)
            except Exception as e:
                logger.error("Error reprocesando evento %s: %s", evento_id, e)

        return {
            "reprocesados": reprocesados,
            "total_pendientes": len(eventos_pendientes)
        }
    except Exception as exc:
        logger.error("Error reprocesando pendientes: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error al reprocesar eventos pendientes")


@router.get("/events/history", summary="Historial completo de eventos (auditoría)")
async def events_history(
    limit: int = 100,
    offset: int = 0,
    estado: Optional[str] = None,
    tipo_evento: Optional[str] = None,
):
    """
    Devuelve historial completo de eventos con filtros opcionales.
    BUG 6 FIX: Usa tabla y campos reales de eventos_negocio.
    """
    try:
        from database.supabase_client import get_client
        db = get_client()

        query = db.table("eventos_negocio").select("*").order("created_at", desc=True)

        if estado:
            query = query.eq("estado_procesamiento", estado)
        if tipo_evento:
            query = query.eq("tipo_evento", tipo_evento)

        query = query.range(offset, offset + limit - 1)
        resp = query.execute()

        eventos = []
        for e in (resp.data or []):
            eventos.append({
                "id": e.get("id"),
                "session_id": e.get("session_id"),
                "tipo_evento": e.get("tipo_evento"),
                "estado": e.get("estado_procesamiento", "pendiente"),
                "mensaje_original": e.get("mensaje_original_usuario", ""),
                "datos_json": e.get("payload_json", {}),
                "fecha_evento": e.get("created_at"),
                "fecha_procesado": e.get("procesado_at"),
            })

        return {
            "eventos": eventos,
            "limit": limit,
            "offset": offset,
            "total": len(eventos),
        }
    except Exception as exc:
        logger.error("Error obteniendo historial eventos: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error consultando historial eventos")


@router.post("/events/{evento_id}/retry", summary="Reintentar procesamiento de un evento fallido")
async def retry_event(evento_id: str):
    """Fuerza el reprocesamiento de un evento en estado 'error'."""
    try:
        evento = queries.obtener_evento(evento_id)
        if not evento:
            raise HTTPException(status_code=404, detail="Evento no encontrado")

        queries.actualizar_evento(evento_id, estado_procesamiento="pendiente")

        return {
            "status": "retry_queued",
            "evento_id": evento_id,
            "message": "Evento marcado para reprocesamiento"
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error reintentando evento: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error reintentando evento")


class EventoCorreccionRequest(BaseModel):
    """Request para corregir/actualizar datos de un evento."""
    datos_json: dict = Field(..., description="Nuevos datos (merge con existentes)")
    campos_faltantes: Optional[list[str]] = Field(None, description="Campos que siguen faltando")


@router.patch("/events/{evento_id}/data", summary="Corregir datos de un evento")
async def corregir_evento(evento_id: str, body: EventoCorreccionRequest):
    """Permite al usuario corregir datos extraídos incorrectamente."""
    try:
        evento = queries.obtener_evento(evento_id)
        if not evento:
            raise HTTPException(status_code=404, detail="Evento no encontrado")

        if evento.get("estado_procesamiento") == "completo":
            raise HTTPException(status_code=400, detail="No se puede modificar evento ya completado")

        # Merge con datos existentes
        datos_actuales = evento.get("payload_json", {}) or {}
        datos_nuevos = {**datos_actuales, **body.datos_json}

        queries.actualizar_evento(
            evento_id,
            payload_json=datos_nuevos,
            estado_procesamiento="pendiente",
        )

        return {
            "status": "updated",
            "evento_id": evento_id,
            "message": "Datos actualizados. Se reintentará en el próximo ciclo.",
            "datos_actualizados": datos_nuevos,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error corrigiendo evento: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error actualizando evento")