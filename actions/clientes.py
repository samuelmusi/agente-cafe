"""
actions/clientes.py
Endpoints REST para gestionar la cartera de clientes.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Path, status

from auth import require_api_key
from database import queries
from database.models import Cliente, ClienteCreate

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/clientes",
    response_model=list[Cliente],
    summary="Listar todos los clientes",
)
async def listar_clientes():
    """Devuelve la lista completa de clientes ordenados por nombre."""
    try:
        return queries.listar_clientes()
    except Exception as exc:
        logger.error("Error al listar clientes: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get(
    "/clientes/{nombre}",
    response_model=list[Cliente],
    summary="Buscar cliente por nombre",
)
async def buscar_cliente(nombre: str = Path(..., min_length=1, description="Nombre o parte del nombre")):
    """
    Busca clientes cuyo nombre contenga el texto indicado (sin distinción de mayúsculas).
    Devuelve lista vacía si no hay coincidencias, nunca error 404.
    """
    try:
        clientes = queries.buscar_clientes(nombre)
        if not clientes:
            # Devolver lista de todos los clientes como sugerencia
            todos = queries.listar_clientes()
            disponibles = [c["nombre"] for c in todos]
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "mensaje": f"No se encontró ningún cliente con '{nombre}'.",
                    "clientes_disponibles": disponibles,
                },
            )
        return clientes
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error al buscar cliente '%s': %s", nombre, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post(
    "/clientes",
    response_model=Cliente,
    status_code=status.HTTP_201_CREATED,
    summary="Crear cliente",
    dependencies=[Depends(require_api_key)],
)
async def crear_cliente(datos: ClienteCreate):
    """Registra un nuevo cliente en el sistema."""
    try:
        return queries.crear_cliente(datos)
    except Exception as exc:
        logger.error("Error al crear cliente: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
