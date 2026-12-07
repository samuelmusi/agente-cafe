"""
agent/llm.py
Capa de abstracción dual: NVIDIA Nemotron 3 Ultra (principal) + Groq Llama 3.3 70B (fallback).

Proporciona:
  - generate_text: genera respuesta con NVIDIA Nemotron, fallback a Groq
  - transcribe_audio: usa Groq Whisper (NVIDIA no tiene STT gratis)

El cliente se inicializa de forma lazy en el primer uso.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from groq import Client as GroqClient
from groq.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from openai import OpenAI

from config.settings import settings
from config.system_prompt import SYSTEM_PROMPT
from agent.classifier import Intencion
from agent.intent_helpers import (
    es_intencion_registro,
    es_consulta_datos,
    es_intencion_eliminacion,
    extraer_nombre_propio,
    herramienta_forzada,
)
from agent.parser import parsear_mensaje

logger = logging.getLogger(__name__)

_nvidia_client: Optional[OpenAI] = None
_groq_client: Optional[GroqClient] = None


# Mapa intención → tipo_evento esperado.
# Permite corregir el tipo_evento que devuelve el LLM y evitar alucinaciones
# del tipo "registrar un proveedor como cliente".
_TIPO_POR_INTENCION = {
    Intencion.VENTA: "venta",
    Intencion.COMPRA: "compra",
    Intencion.TOSTADO: "tostado",
    Intencion.GASTO: "gasto",
    Intencion.PAGO: "pago",
    Intencion.CLIENTE_NUEVO: "cliente_nuevo",
    Intencion.PROVEEDOR_NUEVO: "proveedor_nuevo",
    Intencion.MERMA: "merma",
    Intencion.AJUSTE_INVENTARIO: "ajuste_inventario",
}


def _corregir_tipo_evento(intencion: Intencion | None, arguments: dict) -> dict:
    """Fuerza el tipo_evento correcto según la intención detectada por el clasificador."""
    if intencion in _TIPO_POR_INTENCION and isinstance(arguments, dict):
        esperado = _TIPO_POR_INTENCION[intencion]
        actual = arguments.get("tipo_evento")
        if actual != esperado:
            logger.warning("Corrigiendo tipo_evento '%s' → '%s' (anti-alucinación)", actual, esperado)
            arguments["tipo_evento"] = esperado
    return arguments


def _get_nvidia_client() -> OpenAI:
    """Inicializa y devuelve el cliente NVIDIA Nemotron (OpenAI-compatible)."""
    global _nvidia_client
    if _nvidia_client is None:
        if not settings.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY no está definido en .env")
        _nvidia_client = OpenAI(
            api_key=settings.nvidia_api_key,
            base_url=settings.nvidia_base_url,
        )
        logger.info("Cliente NVIDIA Nemotron inicializado: %s", settings.nvidia_model)
    return _nvidia_client


def _get_groq_client() -> GroqClient:
    """Inicializa y devuelve el cliente Groq (fallback + Whisper)."""
    global _groq_client
    if _groq_client is None:
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY no está definido en .env")
        _groq_client = GroqClient(api_key=settings.groq_api_key)
        logger.info("Cliente Groq inicializado: %s", settings.groq_model)
    return _groq_client


def _build_messages(user_message: str, context: str = "", history: Optional[list[dict]] = None, intencion: Intencion | None = None) -> list[ChatCompletionMessageParam]:
    """Construye el arreglo de mensajes compatible con OpenAI/NVIDIA/Groq."""
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        }
    ]

    if intencion is not None and es_intencion_registro(user_message):
        messages.append({
            "role": "system",
            "content": (
                "IMPORTANTE: el usuario está solicitando registrar datos en la base de datos. "
                "Debes responder con una llamada a la herramienta `registrar_evento` y no con texto libre. "
                "Responde únicamente como function_call y usa el schema de la herramienta."
            ),
        })

    if history:
        for msg in history:
            role = msg.get("role", "user")
            if role not in ("user", "assistant"):
                role = "user"
            messages.append({
                "role": role,
                "content": msg.get("content", ""),
            })

    if context:
        messages.append({
            "role": "user",
            "content": (
                "[CONTEXTO DEL SISTEMA — Datos reales de la base de datos]\n"
                f"{context}\n\n"
                "[MENSAJE DEL USUARIO]\n"
                f"{user_message}"
            ),
        })
    else:
        messages.append({
            "role": "user",
            "content": user_message,
        })

    return messages


def _get_tool_mapping() -> dict[str, object]:
    """Mapea nombres de herramientas a las funciones reales de agent.tools."""
    from agent.tools import (
        registrar_evento,
        consultar_inventario,
        consultar_historial,
        consultar_entidades,
        consultar_resumen_hoy,
        eliminar_entidad,
        editar_entidad,
    )

    return {
        "registrar_evento": registrar_evento,
        "consultar_inventario": consultar_inventario,
        "consultar_historial": consultar_historial,
        "consultar_entidades": consultar_entidades,
        "consultar_resumen_hoy": consultar_resumen_hoy,
        "eliminar_entidad": eliminar_entidad,
        "editar_entidad": editar_entidad,
    }


def _get_tool_definitions() -> list[ChatCompletionToolParam]:
    """Crea la definición de herramientas compatible con OpenAI/NVIDIA/Groq.
    5 herramientas para el agente event-sourcing."""
    return [
        {
            "type": "function",
            "function": {
                "name": "registrar_evento",
                "description": (
                    "Registra un evento en eventos_negocio. "
                    "Úsala para: ventas, compras, gastos, clientes, proveedores, tostados, pagos, mermas, ajustes. "
                    "Los triggers de PostgreSQL procesan el evento automáticamente."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tipo_evento": {
                            "type": "string",
                            "enum": ["venta", "compra", "tostado", "gasto", "pago", "cliente_nuevo", "proveedor_nuevo", "merma", "ajuste_inventario", "consulta"],
                            "description": "Tipo de evento a registrar"
                        },
                        "payload_json": {
                            "type": "object",
                            "description": (
                                "Datos estructurados del evento (JSON simple, sin anidaciones). Ejemplos:\n"
                                "- cliente_nuevo: {\"nombre\": \"Juan Pérez\", \"telefono\": \"0224388008\", \"direccion\": \"La Pica\"}\n"
                                "- proveedor_nuevo: {\"nombre\": \"Finca El Paraíso\", \"telefono\": \"...\", \"direccion\": \"...\"}\n"
                                "- venta: {\"cliente\": \"Juan\", \"producto\": \"Café Tostado\", \"tipo_tostado\": \"oscuro\", \"cantidad_kg\": 50, \"precio_kg\": 18, \"metodo_pago\": \"efectivo\"}\n"
                                "- compra: {\"proveedor\": \"Finca\", \"lote\": \"2\", \"nombre\": \"amanecer\", \"producto\": \"Café Verde\", \"etapa\": \"verde\", \"calidad\": \"AA\", \"cantidad_kg\": 100, \"precio_kg\": 4.5}\n"
                                "- gasto: {\"monto\": 150, \"categoria\": \"Empaque\", \"descripcion\": \"Bolsas trilaminadas\"}\n"
                                "- pago: {\"tipo\": \"entrada\", \"nombre\": \"Juan Pérez\", \"monto\": 300, \"metodo_pago\": \"efectivo\"}\n"
                                "FLUJO DE INVENTARIO (obligatorio respetar): el café verde se identifica SIEMPRE por 'lote'. "
                                "La compra requiere 'proveedor' ya registrado + 'lote'. El tostado requiere 'lote' (descuenta del verde y queda como lote de ORIGEN del tostado) y 'tipo_tostado' ('intenso' es lo mismo que 'oscuro', normalízalo a 'oscuro'). "
                                "La venta requiere 'cliente' ya registrado, el 'tipo_tostado' que se vende (claro/medio/oscuro/intenso, NUNCA pongas 'medio' por defecto) y stock de ESE tipo. "
                                "Si falta el proveedor, el lote, el cliente, el tipo de tostado o hay stock insuficiente, NO llames esta herramienta: pregunta al usuario. "
                                "IMPORTANTE para cliente_nuevo/proveedor_nuevo: el campo 'nombre' es la persona real "
                                "(NUNCA pongas el verbo 'registra' ni relleno como 'que necesitas'). "
                                "Si el mensaje no trae un nombre real, NO llames esta herramienta: pide el nombre al usuario."
                            )
                        },
                        "mensaje_usuario": {
                            "type": "string",
                            "description": "Mensaje original del usuario para auditoría"
                        },
                        "session_id": {
                            "type": "string",
                            "description": "ID de sesión opcional para agrupar eventos"
                        },
                    },
                    "required": ["tipo_evento", "payload_json", "mensaje_usuario"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_inventario",
                "description": "Consulta el inventario actual de café tostado y café verde. Usa esta herramienta cuando el usuario pregunte por stock, inventario, cuánto café hay, existencias disponibles.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_entidades",
                "description": "Lista clientes o proveedores registrados. Usa esta herramienta cuando el usuario pida ver clientes, proveedores, o pregunte por una persona específica.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tipo": {
                            "type": "string",
                            "enum": ["cliente", "proveedor"],
                            "description": "Tipo de entidad a listar (cliente o proveedor)"
                        },
                        "nombre": {
                            "type": "string",
                            "description": "Nombre opcional para buscar coincidencia parcial"
                        },
                    },
                    "required": ["tipo"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "eliminar_entidad",
                "description": "Elimina (marca como inactivo) un cliente o proveedor. Usa esta herramienta cuando el usuario pida eliminar, borrar o quitar un cliente o proveedor.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tipo": {
                            "type": "string",
                            "enum": ["cliente", "proveedor"],
                            "description": "Tipo de entidad a eliminar (cliente o proveedor)"
                        },
                        "nombre": {
                            "type": "string",
                            "description": "Nombre del cliente o proveedor a eliminar"
                        },
                    },
                    "required": ["tipo", "nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "editar_entidad",
                "description": "Edita datos de un cliente o proveedor (nombre, teléfono, dirección). Usa esta herramienta cuando el usuario pida editar, actualizar, modificar o cambiar datos de un cliente o proveedor. IMPORTANTE: solo envía telefono/direccion/nombre_nuevo si el usuario los menciona EXPLÍCITAMENTE ('cambia su teléfono a 0412', 'coloca en su dirección maracay'). Si el usuario solo dice 'edita al proveedor X' sin decir qué cambiar, NO envíes ningún campo y pregunta qué desea editar.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tipo": {
                            "type": "string",
                            "enum": ["cliente", "proveedor"],
                            "description": "Tipo de entidad a editar (cliente o proveedor)"
                        },
                        "nombre": {
                            "type": "string",
                            "description": "Nombre actual del cliente o proveedor a editar"
                        },
                        "nombre_nuevo": {
                            "type": "string",
                            "description": "Nuevo nombre SOLO si el usuario pide cambiarlo (ej: 'coloca como nombre luis', 'cambia el nombre a carlos'). NO es el nombre de la entidad a editar."
                        },
                        "telefono": {
                            "type": "string",
                            "description": "Nuevo teléfono, SOLO si el usuario menciona teléfono/número explícitamente (ej: 'cambia su teléfono a 0412')."
                        },
                        "direccion": {
                            "type": "string",
                            "description": "Nueva dirección, SOLO si el usuario menciona dirección/ubicación explícitamente (ej: 'coloca en su dirección maracay')."
                        },
                    },
                    "required": ["tipo", "nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_historial",
                "description": "Lista eventos de la sesión actual. Útil para responder 'qué hice hoy' o ver el historial de operaciones.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "ID de sesión (opcional, usa la actual si no se proporciona)"},
                        "limite": {"type": "integer", "description": "Número máximo de eventos a mostrar (default: 20)"},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_resumen_hoy",
                "description": "Resumen de eventos de hoy (ventas, compras, gastos, totales). Usa esta herramienta cuando el usuario pregunte 'qué vendí hoy', 'qué compré hoy', 'qué hice hoy'.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ]


def _run_tool(
    name: str,
    arguments: dict | None,
    user_message: str = "",
    history: Optional[list[dict]] = None,
) -> str:
    """Ejecuta la herramienta Python local con los argumentos seleccionados."""
    tools = _get_tool_mapping()
    function = tools.get(name)
    if function is None:
        return f"❌ No hay herramienta definida con el nombre '{name}'."

    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}

    # BUG 3 FIX: Ahora _run_tool recibe user_message e history para verificar confirmación correctamente
    # Para registrar_evento siempre proceder (el LLM ya decidió llamar la tool)
    # No bloquear con confirmación extra — el system prompt ya pide confirmación al usuario
    try:
        logger.debug("Ejecutando herramienta: %s con argumentos: %s", name, arguments)
        return function(**arguments)
    except Exception as exc:
        logger.error("Error al ejecutar la herramienta %s: %s | arguments=%s", name, exc, arguments, exc_info=True)
        return f"❌ Error ejecutando '{name}': {exc}"


def _parse_function_call(message: object) -> tuple[str, dict] | None:
    """Extrae el nombre y parámetros del function call (compatible OpenAI/Groq)."""
    # OpenAI/NVIDIA format
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        tool = tool_calls[0]
        func = getattr(tool, "function", None)
        if func:
            name = getattr(func, "name", "")
            args_text = getattr(func, "arguments", "")
            logger.debug("Parse function call (OpenAI format): name=%s, args_text=%s", name, args_text)
            try:
                parsed = json.loads(args_text) if args_text else {}
            except json.JSONDecodeError:
                parsed = {"raw_arguments": args_text}
            return name, parsed

    # Groq legacy format
    func_call = getattr(message, "function_call", None)
    if func_call is not None:
        name = getattr(func_call, "name", "")
        args_text = getattr(func_call, "arguments", "")
        logger.debug("Parse function call (Groq format): name=%s, args_text=%s", name, args_text)
        try:
            parsed = json.loads(args_text) if args_text else {}
        except json.JSONDecodeError:
            parsed = {"raw_arguments": args_text}
        return name, parsed

    return None


def _call_nvidia(
    messages: list,
    tools: list,
    tool_choice: str | dict,
    user_message: str = "",
    history: Optional[list[dict]] = None,
    intencion: Intencion | None = None,
) -> tuple[str, str]:
    """Llama a NVIDIA Nemotron y retorna tipo de respuesta y contenido."""
    client = _get_nvidia_client()
    try:
        response = client.chat.completions.create(
            model=settings.nvidia_model,
            messages=messages,
            temperature=0.2,
            max_completion_tokens=1024,
            tools=tools,
            tool_choice=tool_choice,
        )
        choice = response.choices[0]
        message = getattr(choice, "message", None)
        if not message:
            return "text", "Lo siento, no recibí respuesta del modelo."

        parsed_call = _parse_function_call(message)
        if parsed_call is not None:
            name, arguments = parsed_call
            if name == "registrar_evento":
                arguments = _corregir_tipo_evento(intencion, arguments)
            return "tool", _run_tool(name, arguments, user_message, history)

        content = getattr(message, "content", "") or ""
        return "text", content

    except Exception as exc:
        logger.error("Error NVIDIA Nemotron: %s", exc, exc_info=True)
        raise


def _call_groq(
    messages: list,
    tools: list,
    tool_choice: str | dict,
    user_message: str = "",
    history: Optional[list[dict]] = None,
    intencion: Intencion | None = None,
) -> tuple[str, str]:
    """Llama a Groq Llama como fallback."""
    client = _get_groq_client()
    try:
        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            temperature=0.2,
            max_completion_tokens=1024,
            tools=tools,
            tool_choice=tool_choice,
        )
        choice = response.choices[0]
        message = getattr(choice, "message", None)
        if not message:
            return "text", "Lo siento, no recibí respuesta del modelo."

        parsed_call = _parse_function_call(message)
        if parsed_call is not None:
            name, arguments = parsed_call
            if name == "registrar_evento":
                arguments = _corregir_tipo_evento(intencion, arguments)
            return "tool", _run_tool(name, arguments, user_message, history)

        content = getattr(message, "content", "") or ""
        return "text", content

    except Exception as exc:
        logger.error("Error Groq fallback: %s", exc, exc_info=True)
        raise


def _build_forced_tool_args(tool_name: str, user_message: str, intencion: Intencion) -> dict:
    """Construye argumentos para herramientas forzadas."""
    if tool_name == "consultar_inventario":
        return {}
    if tool_name == "consultar_resumen_hoy":
        return {}
    if tool_name == "consultar_entidades":
        t = user_message.lower()
        if "proveedor" in t:
            tipo = "proveedor"
        else:
            tipo = "cliente"
        nombre = extraer_nombre_propio(user_message)
        args: dict = {"tipo": tipo}
        if nombre:
            args["nombre"] = nombre
        return args
    if tool_name == "eliminar_entidad":
        t = user_message.lower()
        if "proveedor" in t:
            tipo = "proveedor"
        else:
            tipo = "cliente"
        nombre = extraer_nombre_propio(user_message)
        return {"tipo": tipo, "nombre": nombre or ""}
    if tool_name == "editar_entidad":
        t = user_message.lower()
        if "proveedor" in t:
            tipo = "proveedor"
        else:
            tipo = "cliente"
        nombre = extraer_nombre_propio(user_message)
        # Para edición, no extraemos teléfono/dirección/nombre nuevo automáticamente.
        # El LLM debe pedir estos datos al usuario (o usar la vía rápida del parser).
        return {"tipo": tipo, "nombre": nombre or ""}
    if tool_name == "consultar_historial":
        # session_id se pasa desde el caller
        return {}
    return {}


def generate_text(
    user_message: str,
    context: str = "",
    history: Optional[list[dict]] = None,
    intencion: Intencion | None = None,
) -> str:
    """
    Genera respuesta de texto con NVIDIA Nemotron (principal) + Groq (fallback).
    Mantiene lógica anti-alucinación: herramientas forzadas para consultas.
    """
    # ── Consultas de datos: ejecutar herramienta directamente (anti-alucinación) ──
    if intencion is not None:
        forced_tool = herramienta_forzada(intencion, user_message)
        if forced_tool:
            args = _build_forced_tool_args(forced_tool, user_message, intencion)
            logger.info("Consulta forzada → herramienta: %s args=%s", forced_tool, args)
            return _run_tool(forced_tool, args, user_message, history)

    messages = _build_messages(user_message, context, history, intencion)
    tools = _get_tool_definitions()
    tool_choice: str | dict = "auto"

    # BUG 9 FIX: Forzar tool_choice a registrar_evento cuando sea intención de registro
    if intencion is not None and es_intencion_registro(user_message):
        tool_choice = {"type": "function", "function": {"name": "registrar_evento"}}
        logger.info("Forzando tool_choice a registrar_evento para intención de registro")

    # Intentar Groq primero si está configurado para respuestas de ultra-baja latencia (<0.5s)
    primary_call = _call_groq if settings.groq_api_key else _call_nvidia
    secondary_call = _call_nvidia if settings.groq_api_key else _call_groq

    primary_name = "Groq" if settings.groq_api_key else "NVIDIA"
    secondary_name = "NVIDIA" if settings.groq_api_key else "Groq"

    first_exc = None

    # Intentar modelo principal (Groq)
    try:
        res_type, res_text = primary_call(messages, tools, tool_choice, user_message, history, intencion)
        if res_type == "tool" or not (intencion is not None and es_intencion_registro(user_message)):
            return res_text

        # Si era intención de registro pero devolvió texto, reintentar con instrucción estricta
        logger.warning(
            "Registro detectado, pero %s devolvió texto en lugar de tool call. Reintentando con instrucción estricta.",
            primary_name
        )
        messages.append({
            "role": "system",
            "content": (
                "RESPONDE SÓLO con la llamada a la herramienta registrar_evento. "
                "No devuelvas texto libre."
            ),
        })
        res_type_re, res_text_re = primary_call(messages, tools, tool_choice, user_message, history, intencion)
        return res_text_re

    except Exception as exc:
        first_exc = exc
        logger.warning("%s falló, intentando %s fallback: %s", primary_name, secondary_name, exc)

    # Fallback a modelo secundario
    try:
        res_type, res_text = secondary_call(messages, tools, tool_choice, user_message, history, intencion)
        if res_type == "tool" or not (intencion is not None and es_intencion_registro(user_message)):
            return res_text

        logger.warning(
            "Registro detectado, pero %s devolvió texto en lugar de tool call. Reintentando con instrucción estricta.",
            secondary_name
        )
        messages.append({
            "role": "system",
            "content": (
                "RESPONDE SÓLO con la llamada a la herramienta registrar_evento. "
                "No devuelvas texto libre."
            ),
        })
        res_type_re, res_text_re = secondary_call(messages, tools, tool_choice, user_message, history, intencion)
        return res_text_re

    except Exception as second_exc:
        logger.error("Ambos modelos fallaron: Primary(%s)=%s, Secondary(%s)=%s", primary_name, first_exc, secondary_name, second_exc)
        return (
            "Lo siento, tuve un problema al procesar tu mensaje. "
            "Por favor intenta de nuevo o verifica la conexión con el servidor."
        )


# transcribe_audio eliminado — el frontend usa Web Speech API nativo (sin coste, sin latencia de red).