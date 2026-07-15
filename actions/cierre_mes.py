"""
actions/cierre_mes.py
Endpoint para ejecutar el cierre contable de un período mensual.
Mapeado a la tabla periodos_contables en Supabase.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from auth import require_api_key
from database import queries
from database.models import CierreMesCreate
from utils.helpers import formato_usd, nombre_mes

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/cierre-mes",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Cerrar período contable",
    dependencies=[Depends(require_api_key)],
)
async def cerrar_mes(datos: CierreMesCreate):
    """
    Ejecuta el cierre contable del mes indicado.
    - Verifica que no exista un cierre previo para ese período.
    - Calcula ingresos, egresos y utilidad.
    - Guarda el resumen en la base de datos.

    **Atención:** Esta operación NO se puede deshacer.
    """
    try:
        cierre = queries.crear_cierre_mes(datos)
        
        # Mapear a claves compatibles con el frontend/agente
        ingresos = float(cierre.get("total_ventas") or 0.0)
        egresos = float(cierre.get("total_compras") or 0.0) + float(cierre.get("total_gastos") or 0.0)
        utilidad = float(cierre.get("ganancia_neta") or 0.0)

        # Formatear respuesta enriquecida para el agente
        return {
            **cierre,
            "periodo": f"{nombre_mes(datos.mes)} {datos.anio}",
            "ingresos": ingresos,
            "egresos": egresos,
            "utilidad": utilidad,
            "ingresos_fmt": formato_usd(ingresos),
            "egresos_fmt": formato_usd(egresos),
            "utilidad_fmt": formato_usd(utilidad),
            "mensaje": (
                f"✅ Cierre de {nombre_mes(datos.mes)} {datos.anio} completado.\n"
                f"💰 Ingresos:  {formato_usd(ingresos)}\n"
                f"📤 Egresos:   {formato_usd(egresos)}\n"
                f"📈 Utilidad:  {formato_usd(utilidad)}"
            ),
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except Exception as exc:
        logger.error("Error en cierre de mes %d/%d: %s", datos.mes, datos.anio, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get(
    "/cierres",
    response_model=list[dict],
    summary="Listar cierres registrados",
)
async def listar_cierres():
    """Devuelve todos los cierres de mes registrados históricamente."""
    try:
        from database.supabase_client import get_client
        db = get_client()
        resp = db.table("periodos_contables").select("*").eq("estado", "cerrado").order("anio", desc=True).order("mes", desc=True).execute()
        
        # Adaptar respuesta para que mantenga las claves de cierres_mes antiguas
        adaptados = []
        for p in resp.data:
            ingresos = float(p.get("total_ventas") or 0.0)
            egresos = float(p.get("total_compras") or 0.0) + float(p.get("total_gastos") or 0.0)
            utilidad = float(p.get("ganancia_neta") or 0.0)
            adaptados.append({
                "id": p["id"],
                "mes": p["mes"],
                "anio": p["anio"],
                "ingresos": ingresos,
                "egresos": egresos,
                "utilidad": utilidad,
                "cerrado_en": p.get("fecha_cierre") or p.get("created_at")
            })
        return adaptados
    except Exception as exc:
        logger.error("Error al listar cierres: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
