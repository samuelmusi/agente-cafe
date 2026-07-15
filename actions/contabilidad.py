"""
actions/contabilidad.py
Endpoints REST para gastos y reportes contables mensuales.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from auth import require_api_key
from database import queries
from database.models import GastoCreate, Gasto
from utils.helpers import formato_usd, nombre_mes

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Gastos ──────────────────────────────────────────────────────────────────

@router.post(
    "/gastos",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar gasto",
    dependencies=[Depends(require_api_key)],
)
async def registrar_gasto(datos: GastoCreate):
    """Registra un gasto operativo (servicios, alquiler, etc.)."""
    try:
        gasto = queries.crear_gasto(datos)
        return gasto
    except Exception as exc:
        logger.error("Error al registrar gasto: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/gastos", response_model=list[dict], summary="Listar gastos")
async def listar_gastos(
    mes: Optional[int] = Query(None, ge=1, le=12),
    anio: Optional[int] = Query(None, ge=2020),
):
    """Lista gastos con filtro opcional por mes y año."""
    try:
        return queries.listar_gastos(mes, anio)
    except Exception as exc:
        logger.error("Error al listar gastos: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


# ── Reporte contable ─────────────────────────────────────────────────────────

@router.get(
    "/reporte/{mes}/{anio}",
    response_model=dict,
    summary="Reporte contable mensual",
)
async def reporte_mensual(
    mes: int = Path(..., ge=1, le=12, description="Mes (1-12)"),
    anio: int = Path(..., ge=2020, description="Año (ej. 2024)"),
):
    """
    Genera un reporte contable completo para el mes y año indicados.
    No cierra el período, solo muestra los datos.
    """
    try:
        reporte = queries.obtener_reporte(mes, anio)

        # Enriquecer con formato legible
        reporte["periodo"] = f"{nombre_mes(mes)} {anio}"
        reporte["ingresos_fmt"] = formato_usd(reporte["ingresos"])
        reporte["egresos_fmt"] = formato_usd(reporte["egresos"])
        reporte["utilidad_fmt"] = formato_usd(reporte["utilidad"])

        return reporte
    except Exception as exc:
        logger.error("Error al generar reporte: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
