"""
agent/llm.py
Capa de abstracción sobre Google Gemini 2.5 Flash.
Migrado al nuevo SDK google-genai (google-generativeai fue deprecado Nov 2025).

Proporciona:
  - generate_text: genera una respuesta de texto dado un mensaje, contexto e historial.
  - transcribe_audio: transcribe un archivo de audio usando Gemini.
El cliente se inicializa de forma lazy en el primer uso.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types

from config.settings import settings
from config.system_prompt import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# Modelo a usar
GEMINI_MODEL = "gemini-2.5-flash"

_client: Optional[genai.Client] = None


def _get_client() -> genai.Client:
    """Inicializa y devuelve el cliente Gemini (lazy singleton)."""
    global _client
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
        logger.info("Cliente Gemini inicializado con modelo: %s", GEMINI_MODEL)
    return _client


def generate_text(
    user_message: str,
    context: str = "",
    history: Optional[list[dict]] = None,
) -> str:
    """
    Genera una respuesta de texto con Gemini y ejecuta automáticamente
    las herramientas de base de datos cuando sea necesario.

    Args:
        user_message: El mensaje del usuario.
        context: Información adicional de la base de datos para enriquecer
                 la respuesta (ej. stock actual, lista de clientes).
        history: Lista de mensajes previos en formato [{"role": ..., "content": ...}]
                 para mantener el contexto de la conversación.

    Returns:
        Respuesta en texto plano generada por Gemini después de ejecutar las herramientas.
    """
    from agent.tools import (
        registrar_venta,
        registrar_compra,
        registrar_gasto,
        consultar_inventario,
        consultar_reporte,
        cerrar_mes
    )
    
    client = _get_client()

    # Construir historial de conversación en formato del nuevo SDK google-genai
    contents: list[types.Content] = []
    if history:
        for msg in history[:-1]:  # Excluir el último (es el mensaje actual)
            role = "user" if msg["role"] == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg["content"])],
                )
            )

    # Si hay contexto de BD, lo incluimos en el prompt del usuario
    prompt = user_message
    if context:
        prompt = (
            f"[CONTEXTO DEL SISTEMA - Datos reales de la base de datos]\n"
            f"{context}\n\n"
            f"[MENSAJE DEL USUARIO]\n{user_message}"
        )

    try:
        # Crear la sesión de chat con herramientas automáticas
        chat = client.chats.create(
            model=GEMINI_MODEL,
            history=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[
                    registrar_venta,
                    registrar_compra,
                    registrar_gasto,
                    consultar_inventario,
                    consultar_reporte,
                    cerrar_mes
                ],
                temperature=0.2,  # Temperatura baja para precisión en llamadas a funciones
            )
        )
        
        # Enviar mensaje. El SDK ejecutará las herramientas automáticamente si Gemini lo pide.
        response = chat.send_message(prompt)
        return response.text.strip()
        
    except Exception as exc:
        logger.error("Error al generar respuesta o ejecutar herramientas con Gemini: %s", exc, exc_info=True)
        return "Lo siento, tuve un problema al procesar tu mensaje en la base de datos. Por favor intenta de nuevo."


def transcribe_audio(audio_path: Path) -> str:
    """
    Transcribe un archivo de audio usando la API de Gemini.

    Args:
        audio_path: Ruta al archivo de audio descargado localmente.

    Returns:
        Texto transcrito del audio.
    """
    client = _get_client()

    try:
        # Subir el archivo usando el nuevo SDK
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Content(
                    parts=[
                        types.Part(
                            inline_data=types.Blob(
                                mime_type="audio/ogg",
                                data=audio_bytes,
                            )
                        ),
                        types.Part(
                            text="Transcribe este mensaje de audio de forma literal y precisa en español."
                        ),
                    ]
                )
            ],
        )
        return response.text.strip()

    except Exception as exc:
        logger.error("Error al transcribir audio con Gemini: %s", exc, exc_info=True)
        return ""
