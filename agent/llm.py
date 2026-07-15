"""
agent/llm.py
Capa de abstracción sobre Groq Llama 3.1 / 70B.

Proporciona:
  - generate_text: genera una respuesta de texto dado un mensaje, contexto e historial.
  - transcribe_audio: transcribe un archivo de audio usando la API de Groq.

El cliente se inicializa de forma lazy en el primer uso.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from groq import Client
from groq.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from config.settings import settings
from config.system_prompt import SYSTEM_PROMPT
from agent.classifier import Intencion
from agent.intent_helpers import (
    es_intencion_registro,
    es_consulta_datos,
    extraer_nombre_propio,
    herramienta_lectura_forzada,
)
from agent.parser import parsear_mensaje

logger = logging.getLogger(__name__)

_client: Optional[Client] = None

_WRITE_TOOLS = {
    "registrar_venta",
    "registrar_compra",
    "registrar_gasto",
    "editar_cliente",
    "eliminar_cliente",
    "registrar_pago",
    "registrar_cliente",
    "registrar_proveedor",
    "cerrar_mes",
}


def _get_client() -> Client:
    """Inicializa y devuelve el cliente Groq (lazy singleton)."""
    global _client
    if _client is None:
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY no está definido en .env")
        _client = Client(api_key=settings.groq_api_key)
        logger.info("Cliente Groq inicializado con modelo: %s", settings.groq_model)
    return _client


def _build_messages(user_message: str, context: str = "", history: Optional[list[dict]] = None) -> list[ChatCompletionMessageParam]:
    """Construye el arreglo de mensajes para la API de chat de Groq."""
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        }
    ]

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
        registrar_venta,
        registrar_compra,
        registrar_gasto,
        consultar_inventario,
        consultar_reporte,
        cerrar_mes,
        buscar_cliente,
        listar_clientes,
        editar_cliente,
        eliminar_cliente,
        consultar_deuda_cliente,
        registrar_pago,
        listar_ventas,
        listar_proveedores,
        registrar_cliente,
        registrar_proveedor,
        consultar_esquema_tabla,
    )

    return {
        "registrar_venta": registrar_venta,
        "registrar_compra": registrar_compra,
        "registrar_gasto": registrar_gasto,
        "consultar_inventario": consultar_inventario,
        "consultar_reporte": consultar_reporte,
        "cerrar_mes": cerrar_mes,
        "buscar_cliente": buscar_cliente,
        "listar_clientes": listar_clientes,
        "editar_cliente": editar_cliente,
        "eliminar_cliente": eliminar_cliente,
        "consultar_deuda_cliente": consultar_deuda_cliente,
        "registrar_pago": registrar_pago,
        "listar_ventas": listar_ventas,
        "listar_proveedores": listar_proveedores,
        "registrar_cliente": registrar_cliente,
        "registrar_proveedor": registrar_proveedor,
        "consultar_esquema_tabla": consultar_esquema_tabla,
    }


def _get_tool_definitions() -> list[ChatCompletionToolParam]:
    """Crea la definición de herramientas compatibles con Groq a partir de los metadatos de funciones."""
    return [
        {
            "type": "function",
            "function": {
                "name": "registrar_venta",
                "description": "Registra una venta de café tostado y descuenta stock automáticamente.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cliente_nombre": {"type": "string"},
                        "descripcion_cafe": {"type": "string"},
                        "cantidad_kg": {"type": "number"},
                        "precio_kg": {"type": "number"},
                        "metodo_pago": {"type": "string"},
                        "notas": {"type": "string"},
                        "confirmar": {"type": "boolean"},
                    },
                    "required": ["cliente_nombre", "descripcion_cafe", "cantidad_kg", "precio_kg"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "registrar_compra",
                "description": "Registra una compra de café verde e incrementa el inventario de materia prima.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "proveedor_nombre": {"type": "string"},
                        "etapa": {"type": "string"},
                        "calidad": {"type": "string"},
                        "variedad": {"type": "string"},
                        "origen": {"type": "string"},
                        "cantidad_kg": {"type": "number"},
                        "precio_kg": {"type": "number"},
                        "metodo_pago": {"type": "string"},
                        "notas": {"type": "string"},
                        "confirmar": {"type": "boolean"},
                    },
                    "required": ["proveedor_nombre", "etapa", "calidad", "variedad", "origen", "cantidad_kg", "precio_kg"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "registrar_gasto",
                "description": "Registra un gasto operativo con categoría, monto y notas.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "monto": {"type": "number"},
                        "descripcion": {"type": "string"},
                        "categoria_nombre": {"type": "string"},
                        "es_recurrente": {"type": "boolean"},
                        "frecuencia": {"type": "string"},
                        "notas": {"type": "string"},
                        "confirmar": {"type": "boolean"},
                    },
                    "required": ["monto", "descripcion", "categoria_nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_inventario",
                "description": "Consulta el inventario actual de café tostado y café verde.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_reporte",
                "description": "Genera un reporte contable mensual según mes y año.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mes": {"type": "integer"},
                        "anio": {"type": "integer"},
                    },
                    "required": ["mes", "anio"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "cerrar_mes",
                "description": "Cierra el período contable de un mes y año determinados.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mes": {"type": "integer"},
                        "anio": {"type": "integer"},
                    },
                    "required": ["mes", "anio"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "buscar_cliente",
                "description": "Busca un cliente activo por nombre o fragmento de nombre.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre": {"type": "string"},
                    },
                    "required": ["nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "listar_clientes",
                "description": "Lista todos los clientes activos.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "editar_cliente",
                "description": "Actualiza los datos de un cliente existente.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre_busqueda": {"type": "string"},
                        "telefono": {"type": "string"},
                        "precio_habitual_kg": {"type": "number"},
                        "tipo_tostado_preferido": {"type": "string"},
                        "tamano_grano_preferido": {"type": "string"},
                        "presentacion_preferida": {"type": "string"},
                    },
                    "required": ["nombre_busqueda"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "eliminar_cliente",
                "description": "Desactiva un cliente existente sin borrar sus datos.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre_busqueda": {"type": "string"},
                    },
                    "required": ["nombre_busqueda"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_deuda_cliente",
                "description": "Consulta la deuda actual de un cliente por nombre.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre": {"type": "string"},
                    },
                    "required": ["nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "registrar_pago",
                "description": "Registra un pago de cliente o proveedor.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tipo": {"type": "string"},
                        "monto": {"type": "number"},
                        "nombre_cliente_o_proveedor": {"type": "string"},
                        "codigo_venta": {"type": "string"},
                        "metodo_pago": {"type": "string"},
                        "notas": {"type": "string"},
                    },
                    "required": ["tipo", "monto", "nombre_cliente_o_proveedor"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "listar_ventas",
                "description": "Lista ventas registradas, opcionalmente por mes y año.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "mes": {"type": "integer"},
                        "anio": {"type": "integer"},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "listar_proveedores",
                "description": "Lista proveedores activos.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "registrar_cliente",
                "description": "Registra un nuevo cliente básico en la base de datos.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre": {"type": "string"},
                        "telefono": {"type": "string"},
                        "email": {"type": "string"},
                        "direccion": {"type": "string"},
                        "ruc_cedula": {"type": "string"},
                        "tipo_tostado_preferido": {"type": "string"},
                        "tamano_grano_preferido": {"type": "string"},
                        "presentacion_preferida": {"type": "string"},
                        "acidez_preferida": {"type": "string"},
                        "cuerpo_preferido": {"type": "string"},
                        "notas_sabor": {"type": "string"},
                        "precio_habitual_kg": {"type": "number"},
                        "credito_autorizado": {"type": "boolean"},
                        "limite_credito": {"type": "number"},
                        "notas": {"type": "string"},
                        "confirmar": {"type": "boolean"},
                    },
                    "required": ["nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "registrar_proveedor",
                "description": "Registra un nuevo proveedor de café verde (finca, exportador, cooperativa).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nombre": {"type": "string"},
                        "contacto": {"type": "string"},
                        "telefono": {"type": "string"},
                        "email": {"type": "string"},
                        "pais_origen": {"type": "string"},
                        "region": {"type": "string"},
                        "certificaciones": {"type": "string"},
                        "notas": {"type": "string"},
                        "confirmar": {"type": "boolean"},
                    },
                    "required": ["nombre"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "consultar_esquema_tabla",
                "description": "Consulta la estructura REAL de una tabla de la base de datos (campos, tipos, obligatoriedad y catálogos). Úsala ANTES de pedir datos al usuario para un registro.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tabla": {"type": "string", "description": "Nombre de la tabla (clientes, ventas, compras, gastos, cafe_tostado, cafe_verde)"},
                    },
                    "required": ["tabla"],
                },
            },
        },
    ]


def _has_explicit_confirmation(user_message: str = "", history: Optional[list[dict]] = None) -> bool:
    """Comprueba si el usuario confirmó explícitamente la acción."""
    texts = [user_message]
    if history:
        for msg in history[-6:]:
            content = msg.get("content", "")
            if isinstance(content, str):
                texts.append(content)

    combined = " ".join(texts).lower()
    positive_patterns = [
        "sí, registrar",
        "si, registrar",
        "confirmo",
        "confirmo registrar",
        "acepto",
        "sí confirmar",
        "si confirmar",
        "sí, confirmar",
        "si, confirmar",
    ]
    return any(pattern in combined for pattern in positive_patterns)


def _build_forced_tool_args(tool_name: str, user_message: str, intencion: Intencion) -> dict:
    """Construye argumentos para herramientas de lectura forzadas."""
    if tool_name == "consultar_inventario":
        return {}
    if tool_name == "listar_clientes":
        return {}
    if tool_name == "listar_proveedores":
        return {}
    if tool_name in ("buscar_cliente", "consultar_deuda_cliente"):
        nombre = extraer_nombre_propio(user_message) or user_message.strip()
        return {"nombre": nombre}
    if tool_name == "consultar_reporte":
        entidades = parsear_mensaje(user_message)
        from datetime import datetime
        now = datetime.now()
        return {
            "mes": entidades.mes or now.month,
            "anio": entidades.anio or now.year,
        }
    if tool_name == "listar_ventas":
        entidades = parsear_mensaje(user_message)
        args: dict = {}
        if entidades.mes:
            args["mes"] = entidades.mes
        if entidades.anio:
            args["anio"] = entidades.anio
        return args
    if tool_name == "consultar_esquema_tabla":
        from database.schema_info import INTENCION_TABLA
        tabla = INTENCION_TABLA.get(intencion.value, "gastos")
        return {"tabla": tabla}
    return {}


def _run_tool(name: str, arguments: dict | None, user_message: str = "", history: Optional[list[dict]] = None) -> str:
    """Ejecuta la herramienta Python local con los argumentos seleccionados."""
    tools = _get_tool_mapping()
    function = tools.get(name)
    if function is None:
        return f"❌ No hay herramienta definida con el nombre '{name}'."

    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}

    if name in _WRITE_TOOLS and not arguments.get("confirmar", False) and not _has_explicit_confirmation(user_message, history):
        return (
            "📝 No voy a escribir en la base de datos sin tu confirmación explícita. "
            "Envía un mensaje como 'sí, registrar' o 'confirmo' para ejecutar esta acción."
        )

    try:
        return function(**arguments)
    except Exception as exc:
        logger.error("Error al ejecutar la herramienta %s: %s", name, exc, exc_info=True)
        return f"❌ Error ejecutando '{name}': {exc}"


def _parse_function_call(message: object) -> tuple[str, dict] | None:
    """Extrae el nombre y parámetros del function call devuelto por Groq."""
    func_call = getattr(message, "function_call", None)
    if func_call is not None:
        name = getattr(func_call, "name", "")
        args_text = getattr(func_call, "arguments", "")
    else:
        tool_calls = getattr(message, "tool_calls", None)
        if tool_calls:
            tool = tool_calls[0]
            name = getattr(tool.function, "name", "")
            args_text = getattr(tool.function, "arguments", "")
        else:
            return None

    try:
        parsed = json.loads(args_text) if args_text else {}
    except json.JSONDecodeError:
        parsed = {"raw_arguments": args_text}

    return name, parsed


def generate_text(
    user_message: str,
    context: str = "",
    history: Optional[list[dict]] = None,
    intencion: Intencion | None = None,
) -> str:
    """Genera una respuesta de texto con Groq usando contexto y definición de herramientas."""
    # ── Consultas de datos: ejecutar herramienta directamente (anti-alucinación) ──
    if intencion is not None:
        forced_tool = herramienta_lectura_forzada(intencion, user_message)
        if forced_tool:
            args = _build_forced_tool_args(forced_tool, user_message, intencion)
            logger.info("Consulta forzada → herramienta: %s args=%s", forced_tool, args)
            return _run_tool(forced_tool, args, user_message, history)

    client = _get_client()
    messages = _build_messages(user_message, context, history)
    tools = _get_tool_definitions()

    # Para registros sin datos: sugerir al modelo que use consultar_esquema_tabla
    tool_choice: str | dict = "auto"
    if intencion is not None and es_intencion_registro(user_message):
        tool_choice = "auto"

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
            return "Lo siento, no recibí respuesta del modelo."

        parsed_call = _parse_function_call(message)
        if parsed_call is not None:
            name, arguments = parsed_call
            return _run_tool(name, arguments, user_message, history)

        content = getattr(message, "content", "") or ""

        # Fallback MEJORADO: si el modelo respondió texto en una consulta, forzar herramienta
        # Esto es CRÍTICO para evitar alucinaciones
        if intencion is not None and content:
            forced_tool = herramienta_lectura_forzada(intencion, user_message)
            if forced_tool:
                args = _build_forced_tool_args(forced_tool, user_message, intencion)
                logger.info("Fallback consulta → herramienta: %s (modelo no llamó herramienta)", forced_tool)
                return _run_tool(forced_tool, args, user_message, history)
            
            # Fallback adicional para intenciones desconocidas que parecen consultas
            if intencion == Intencion.DESCONOCIDO and es_consulta_datos(user_message):
                forced_tool = herramienta_lectura_forzada(intencion, user_message)
                if forced_tool:
                    args = _build_forced_tool_args(forced_tool, user_message, intencion)
                    logger.info("Fallback desconocido → herramienta: %s", forced_tool)
                    return _run_tool(forced_tool, args, user_message, history)

        return content

    except Exception as exc:
        logger.error("Error al generar respuesta con Groq: %s", exc, exc_info=True)
        return (
            "Lo siento, tuve un problema al procesar tu mensaje. "
            "Por favor intenta de nuevo o verifica la conexión con el servidor."
        )


def transcribe_audio(audio_path: Path) -> str:
    """Transcribe un archivo de audio usando la API de Groq (Whisper)."""
    client = _get_client()

    try:
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()

        suffix = audio_path.suffix.lower()
        mime_map = {
            ".ogg": "audio/ogg",
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".m4a": "audio/mp4",
            ".aac": "audio/aac",
            ".webm": "audio/webm",
        }
        mime_type = mime_map.get(suffix, "audio/webm")

        # IMPORTANTE: Usar modelo Whisper, NO el modelo LLM
        response = client.audio.transcriptions.create(
            model="whisper-large-v3-turbo",
            file=audio_bytes,
            file_content_type=mime_type,
        )

        return getattr(response, "text", "").strip()

    except Exception as exc:
        logger.error("Error al transcribir audio con Groq: %s", exc, exc_info=True)
        return ""
