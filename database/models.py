"""
database/models.py v4.0
Modelos Pydantic para el esquema event-sourcing de AgenteCafe.

Tablas reales en Supabase:
  - eventos_negocio    (eventos crudos con payload_json)
  - entidades          (clientes y proveedores unificados)
  - inventario_snapshot (stock actual de café verde y tostado)
  - lotes_tostado      (registro de cada tueste)
  - finanzas_snapshot  (resumen financiero por período)
  - log_agente         (auditoría de interacciones)
  - config_agente      (configuración del sistema)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def nueva_id() -> str:
    """Genera un UUID4 como string."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Eventos de Negocio (eventos_negocio)
# ---------------------------------------------------------------------------

class EventoNegocioCreate(BaseModel):
    """Payload para crear un evento en eventos_negocio."""
    tipo_evento: str = Field(
        ...,
        max_length=50,
        description="cliente_nuevo, proveedor_nuevo, venta, compra, gasto, tostado, pago, merma, ajuste_inventario, consulta"
    )
    payload_json: dict = Field(default_factory=dict, description="Datos estructurados del evento")
    mensaje_original_usuario: Optional[str] = Field(None, max_length=5000)
    session_id: Optional[str] = Field(None, max_length=100)

    @field_validator("tipo_evento")
    @classmethod
    def tipo_valido(cls, v: str) -> str:
        tipos_validos = {
            "cliente_nuevo", "proveedor_nuevo", "venta", "compra",
            "gasto", "tostado", "pago", "merma", "ajuste_inventario", "consulta"
        }
        if v not in tipos_validos:
            raise ValueError(f"tipo_evento debe ser uno de: {', '.join(tipos_validos)}")
        return v


class EventoNegocio(BaseModel):
    """Modelo completo de evento de negocio."""
    id: str
    tipo_evento: str
    payload_json: dict
    mensaje_original_usuario: Optional[str] = None
    session_id: Optional[str] = None
    estado_procesamiento: str = Field(default="pendiente")
    error_procesamiento: Optional[str] = None
    created_at: Optional[datetime] = None
    procesado_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Entidades (clientes y proveedores unificados)
# ---------------------------------------------------------------------------

class EntidadBase(BaseModel):
    """Base para clientes y proveedores."""
    tipo: str = Field(..., description="cliente o proveedor")
    nombre: str = Field(..., min_length=2, max_length=150)
    telefono: Optional[str] = Field(None, max_length=30)
    direccion: Optional[str] = None
    activo: bool = True

    @field_validator("tipo")
    @classmethod
    def tipo_valido(cls, v: str) -> str:
        if v not in ("cliente", "proveedor"):
            raise ValueError("tipo debe ser 'cliente' o 'proveedor'")
        return v


class EntidadCreate(EntidadBase):
    """Payload para crear entidad."""
    # Campos específicos de clientes
    tipo_tostado_preferido: Optional[str] = Field(None, max_length=30)
    acidez_preferida: Optional[str] = Field(None, max_length=30)
    notas_sabor: Optional[str] = None
    precio_habitual_kg: Optional[float] = Field(None, ge=0)


class Entidad(EntidadBase):
    """Modelo completo de entidad."""
    id: str
    tipo_tostado_preferido: Optional[str] = None
    acidez_preferida: Optional[str] = None
    notas_sabor: Optional[str] = None
    precio_habitual_kg: Optional[float] = None
    total_vendido_kg: float = 0
    total_comprado_kg: float = 0
    saldo_pendiente: float = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Inventario Snapshot
# ---------------------------------------------------------------------------

class InventarioSnapshotBase(BaseModel):
    """Base para inventario."""
    tipo_producto: str = Field(..., description="verde o tostado")
    nombre_producto: str = Field(..., max_length=200)
    cantidad_kg: float = Field(default=0, ge=0)
    cantidad_disponible_kg: float = Field(default=0, ge=0)
    costo_kg: float = Field(default=0, ge=0)
    costo_promedio_ponderado: float = Field(default=0, ge=0)

    @field_validator("tipo_producto")
    @classmethod
    def tipo_valido(cls, v: str) -> str:
        if v not in ("verde", "tostado"):
            raise ValueError("tipo_producto debe ser 'verde' o 'tostado'")
        return v


class InventarioSnapshotCreate(InventarioSnapshotBase):
    """Payload para crear registro de inventario."""
    # Atributos del café
    tipo_tostado: Optional[str] = Field(None, max_length=30)  # Solo para tostado
    tamano_grano: Optional[str] = Field(None, max_length=30)
    origen: Optional[str] = Field(None, max_length=100)
    variedad: Optional[str] = Field(None, max_length=100)
    calidad: Optional[str] = Field(None, max_length=50)
    etapa: Optional[str] = Field(None, max_length=30)  # Solo para verde: pergamino, verde
    lote_id: Optional[str] = None


class InventarioSnapshot(InventarioSnapshotBase):
    """Modelo completo de inventario."""
    id: str
    tipo_tostado: Optional[str] = None
    tamano_grano: Optional[str] = None
    origen: Optional[str] = None
    variedad: Optional[str] = None
    calidad: Optional[str] = None
    etapa: Optional[str] = None
    lote_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Lotes de Tostado
# ---------------------------------------------------------------------------

class LoteTostadoCreate(BaseModel):
    """Payload para crear lote de tostado."""
    tipo_tostado: str = Field(..., max_length=30, description="claro, medio, oscuro")
    cantidad_usada_kg: float = Field(..., gt=0)
    cantidad_resultante_kg: float = Field(..., gt=0)
    tiempo_minutos: Optional[int] = Field(None, ge=0)
    temperatura_celsius: Optional[int] = Field(None, ge=0)
    origen_cafe_verde: Optional[str] = Field(None, max_length=100)
    variedad_cafe_verde: Optional[str] = Field(None, max_length=100)


class LoteTostado(LoteTostadoCreate):
    """Modelo completo de lote de tostado."""
    id: str
    rendimiento_porcentaje: Optional[float] = None
    fecha_tueste: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Finanzas Snapshot
# ---------------------------------------------------------------------------

class FinanzasSnapshotBase(BaseModel):
    """Base para finanzas por período."""
    mes: int = Field(..., ge=1, le=12)
    anio: int = Field(..., ge=2020)
    total_ventas: float = Field(default=0, ge=0)
    total_compras: float = Field(default=0, ge=0)
    total_gastos: float = Field(default=0, ge=0)
    ganancia_neta: float = Field(default=0)
    gastos_por_categoria: dict = Field(default_factory=dict)


class FinanzasSnapshot(FinanzasSnapshotBase):
    """Modelo completo de finanzas."""
    id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Log de Agente (auditoría)
# ---------------------------------------------------------------------------

class LogAgenteCreate(BaseModel):
    """Payload para crear log de interacción."""
    session_id: Optional[str] = Field(None, max_length=100)
    mensaje_usuario: Optional[str] = None
    respuesta_agente: Optional[str] = None
    intencion_detectada: Optional[str] = Field(None, max_length=50)
    herramientas_invocadas: list = Field(default_factory=list)
    duracion_ms: Optional[int] = Field(None, ge=0)


class LogAgente(LogAgenteCreate):
    """Modelo completo de log."""
    id: str
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Config Agente
# ---------------------------------------------------------------------------

class ConfigAgente(BaseModel):
    """Modelo de configuración del sistema."""
    key: str = Field(..., max_length=100)
    value: dict
    descripcion: Optional[str] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Respuestas genéricas de la API
# ---------------------------------------------------------------------------

class MensajeRespuesta(BaseModel):
    """Respuesta simple de texto para confirmaciones."""
    mensaje: str
    exito: bool = True


class ErrorRespuesta(BaseModel):
    """Respuesta estandarizada de error."""
    error: str
    detalle: Optional[str] = None
