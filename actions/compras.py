"""
actions/compras.py
Endpoints REST para registrar y consultar compras de materia prima.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import require_api_key
from database import queries
from database.models import CompraCreate

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/compras",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar compra",
    dependencies=[Depends(require_api_key)],
)
async def registrar_compra(datos: CompraCreate):
    """
    Registra una nueva compra de materia prima e incrementa el stock
    de los productos involucrados.
    """
    try:
        compra = queries.crear_compra(datos)
        return compra
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        logger.error("Error al registrar compra: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/compras", response_model=list[dict], summary="Listar compras")
async def listar_compras(
    mes: Optional[int] = Query(None, ge=1, le=12),
    anio: Optional[int] = Query(None, ge=2020),
):
    """Lista compras con filtro opcional por mes y año."""
    try:
        return queries.listar_compras(mes, anio)
    except Exception as exc:
        logger.error("Error al listar compras: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
