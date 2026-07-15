"""
actions/inventario.py
Endpoints REST para consultar y gestionar el inventario de productos.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import require_api_key
from database import queries
from database.models import Producto, ProductoCreate, ProductoUpdate, MensajeRespuesta
from utils.helpers import formato_usd

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/stock", response_model=list[Producto], summary="Listar stock actual")
async def get_stock(buscar: Optional[str] = Query(None, description="Filtrar por nombre")):
    """
    Devuelve el stock actual de todos los productos.
    Acepta un parámetro opcional `buscar` para filtrar por nombre.
    """
    try:
        if buscar:
            productos = queries.buscar_productos(buscar)
        else:
            productos = queries.listar_productos()

        if not productos:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No se encontraron productos en el inventario.",
            )
        return productos
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error al consultar stock: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post(
    "/productos",
    response_model=Producto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear producto",
    dependencies=[Depends(require_api_key)],
)
async def crear_producto(datos: ProductoCreate):
    """Registra un nuevo producto (café tostado) en el catálogo."""
    try:
        from database.supabase_client import get_client
        import uuid

        db = get_client()
        payload = {
            "id": str(uuid.uuid4()),
            "lote_id": datos.lote_id,
            "categoria_id": datos.categoria_id,
            "cantidad_kg": datos.stock,
            "cantidad_disponible_kg": datos.stock,
            "tipo_tostado_id": datos.tipo_tostado_id,
            "tamano_grano_id": datos.tamano_grano_id,
            "costo_kg": datos.precio_costo
        }
        resp = db.table("cafe_tostado").insert(payload).execute()
        mapped = queries.obtener_producto_por_id(resp.data[0]["id"])
        return mapped
    except Exception as exc:
        logger.error("Error al crear producto: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/stock/resumen", summary="Resumen de stock en texto")
async def resumen_stock():
    """
    Devuelve un resumen legible del stock para usar en respuestas del agente.
    """
    try:
        productos = queries.listar_productos()
        if not productos:
            return {"resumen": "No hay productos registrados en el inventario."}

        lineas = ["📦 *Stock actual:*"]
        for p in productos:
            lineas.append(
                f"  • {p['nombre']}: {p['stock']} {p.get('unidad', 'kg')} "
                f"| Precio venta: {formato_usd(p['precio_venta'])}"
            )
        return {"resumen": "\n".join(lineas)}
    except Exception as exc:
        logger.error("Error al generar resumen de stock: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
