"""
actions/ventas.py
Endpoints REST para registrar y consultar ventas.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import require_api_key
from database import queries
from database.models import Venta, VentaCreate, MensajeRespuesta

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/ventas",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar venta",
    dependencies=[Depends(require_api_key)],
)
async def registrar_venta(datos: VentaCreate):
    """
    Registra una nueva venta con sus detalles.
    Valida stock disponible y descuenta automáticamente del inventario.
    """
    try:
        # Verificar que el cliente existe
        cliente = queries.obtener_cliente_por_id(datos.cliente_id)
        if not cliente:
            clientes = queries.listar_clientes()
            nombres = [c["nombre"] for c in clientes]
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Cliente no encontrado. Clientes disponibles: {', '.join(nombres)}"
                    if nombres
                    else "Cliente no encontrado y no hay clientes registrados."
                ),
            )

        venta = queries.crear_venta(datos)
        return venta

    except HTTPException:
        raise
    except ValueError as exc:
        # Errores de negocio (stock insuficiente, producto no existe)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        logger.error("Error al registrar venta: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/ventas", response_model=list[dict], summary="Listar ventas")
async def listar_ventas(
    mes: Optional[int] = Query(None, ge=1, le=12),
    anio: Optional[int] = Query(None, ge=2020),
):
    """Lista ventas con filtro opcional por mes y año."""
    try:
        return queries.listar_ventas(mes, anio)
    except Exception as exc:
        logger.error("Error al listar ventas: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
