"""
database/models.py
Modelos Pydantic que representan las entidades del negocio de café.
Se usan tanto para validar entradas de la API como para tipar
las respuestas de Supabase.

Tablas reales en Supabase:
  - clientes           (id, nombre, telefono, email, direccion, ruc_cedula,
                        tipo_tostado_preferido_id, tamano_grano_preferido_id,
                        presentacion_preferida_id, acidez_preferida,
                        cuerpo_preferido, notas_sabor, precio_habitual_kg,
                        credito_autorizado, limite_credito, notas, activo)
  - cafe_tostado       (id, lote_id, categoria_id, cantidad_kg,
                        cantidad_disponible_kg, tipo_tostado_id,
                        tamano_grano_id, costo_kg)
  - ventas             (id, codigo_venta, cliente_id, subtotal, descuento,
                        impuesto, total, estado, monto_pagado, monto_pendiente,
                        metodo_pago, notas, fecha_venta)
  - ventas_detalle     (id, venta_id, cafe_tostado_id, cantidad_kg, precio_kg,
                        subtotal_linea, tipo_tostado_id, tamano_grano_id,
                        presentacion_id, notas)
  - compras            (id, codigo_compra, proveedor_id, total, estado,
                        monto_pagado, monto_pendiente, metodo_pago, notas,
                        fecha_compra)
  - compras_detalle    (id, compra_id, cafe_verde_id, cantidad_kg, precio_kg,
                        subtotal_linea, notas)
  - gastos             (id, categoria_id, descripcion, monto, fecha_gasto,
                        es_recurrente, frecuencia, comprobante, notas)
  - periodos_contables (id, mes, anio, estado, total_ventas, total_compras,
                        total_gastos, ganancia_neta)
  - pagos              (id, tipo, venta_id, compra_id, gasto_id, monto,
                        fecha_pago, metodo_pago, notas)
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def nueva_id() -> str:
    """Genera un UUID4 como string."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Proveedores
# ---------------------------------------------------------------------------

class ProveedorCreate(BaseModel):
    """Payload de creación de proveedor."""
    nombre: str = Field(..., min_length=2, max_length=120)
    contacto: Optional[str] = Field(None, max_length=120)
    telefono: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=120)
    pais_origen: Optional[str] = Field(None, max_length=100)
    notas: Optional[str] = None
    activo: bool = True


class Proveedor(ProveedorCreate):
    id: str
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Clientes — mapeado COMPLETO a la tabla `clientes` de Supabase
# ---------------------------------------------------------------------------

class ClienteBase(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=120)
    telefono: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=120)
    direccion: Optional[str] = Field(None, max_length=250)
    ruc_cedula: Optional[str] = Field(None, max_length=30)

    # Preferencias de café (Foreign Keys → UUIDs de las tablas catálogo)
    tipo_tostado_preferido_id: Optional[str] = None
    tamano_grano_preferido_id: Optional[str] = None
    presentacion_preferida_id: Optional[str] = None

    # Perfil sensorial
    acidez_preferida: Optional[str] = Field(None, max_length=50)   # Alta/Media/Baja
    cuerpo_preferido: Optional[str] = Field(None, max_length=50)   # Ligero/Medio/Intenso/Marcado
    notas_sabor: Optional[str] = None                              # Frutal, Chocolate, etc.

    # Condiciones comerciales
    precio_habitual_kg: Optional[float] = Field(None, ge=0)
    credito_autorizado: bool = False
    limite_credito: Optional[float] = Field(None, ge=0)

    # General
    notas: Optional[str] = None
    activo: bool = True


class ClienteCreate(ClienteBase):
    """Payload de creación de cliente (todos los campos opcionales salvo nombre)."""
    pass


class ClienteUpdate(BaseModel):
    """Payload de actualización parcial de cliente."""
    nombre: Optional[str] = Field(None, min_length=2, max_length=120)
    telefono: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=120)
    direccion: Optional[str] = Field(None, max_length=250)
    ruc_cedula: Optional[str] = Field(None, max_length=30)
    tipo_tostado_preferido_id: Optional[str] = None
    tamano_grano_preferido_id: Optional[str] = None
    presentacion_preferida_id: Optional[str] = None
    acidez_preferida: Optional[str] = None
    cuerpo_preferido: Optional[str] = None
    notas_sabor: Optional[str] = None
    precio_habitual_kg: Optional[float] = Field(None, ge=0)
    credito_autorizado: Optional[bool] = None
    limite_credito: Optional[float] = Field(None, ge=0)
    notas: Optional[str] = None
    activo: Optional[bool] = None


class Cliente(ClienteBase):
    id: str
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Productos / Inventario (Mapeado a cafe_tostado en la base de datos)
# ---------------------------------------------------------------------------

class ProductoBase(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=200)
    descripcion: Optional[str] = Field(None, max_length=500)
    precio_venta: float = Field(default=0.0, ge=0)
    precio_costo: float = Field(default=0.0, ge=0)
    stock: float = Field(default=0.0, ge=0)
    unidad: str = Field(default="kg", max_length=20)

    # Atributos de café específicos
    tipo_tostado: Optional[str] = None
    tamano_grano: Optional[str] = None
    codigo_lote: Optional[str] = None


class ProductoCreate(ProductoBase):
    # Campos requeridos para crear cafe_tostado indirectamente o directamente
    lote_id: Optional[str] = None
    categoria_id: Optional[str] = None
    tipo_tostado_id: Optional[str] = None
    tamano_grano_id: Optional[str] = None


class ProductoUpdate(BaseModel):
    precio_venta: Optional[float] = Field(None, ge=0)
    precio_costo: Optional[float] = Field(None, ge=0)
    stock: Optional[float] = Field(None, ge=0)
    descripcion: Optional[str] = None


class Producto(ProductoBase):
    id: str
    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Ventas
# ---------------------------------------------------------------------------

class DetalleVentaCreate(BaseModel):
    cafe_tostado_id: str
    cantidad_kg: float = Field(..., gt=0)
    precio_kg: float = Field(..., gt=0)
    tipo_tostado_id: Optional[str] = None
    tamano_grano_id: Optional[str] = None
    presentacion_id: Optional[str] = None
    notas: Optional[str] = None


class DetalleVenta(DetalleVentaCreate):
    id: str
    venta_id: str
    subtotal_linea: float
    model_config = {"from_attributes": True}


class VentaCreate(BaseModel):
    cliente_id: str
    detalles: list[DetalleVentaCreate] = Field(..., min_length=1)
    notas: Optional[str] = Field(None, max_length=500)
    fecha_venta: Optional[date] = None
    metodo_pago: Optional[str] = "efectivo"
    descuento: float = Field(default=0.0, ge=0)
    monto_pagado: float = Field(default=0.0, ge=0)


class Venta(BaseModel):
    id: str
    codigo_venta: str
    cliente_id: str
    subtotal: float
    descuento: float
    impuesto: float
    total: float
    estado: str
    monto_pagado: float
    monto_pendiente: float
    metodo_pago: Optional[str] = None
    fecha_venta: date
    notas: Optional[str] = None
    created_at: Optional[datetime] = None
    detalles: list[DetalleVenta] = []

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Compras
# ---------------------------------------------------------------------------

class DetalleCompraCreate(BaseModel):
    cafe_verde_id: str
    cantidad_kg: float = Field(..., gt=0)
    precio_kg: float = Field(..., gt=0)
    notas: Optional[str] = None


class DetalleCompra(DetalleCompraCreate):
    id: str
    compra_id: str
    subtotal_linea: float
    model_config = {"from_attributes": True}


class CompraCreate(BaseModel):
    proveedor_id: str
    detalles: list[DetalleCompraCreate] = Field(..., min_length=1)
    notas: Optional[str] = Field(None, max_length=500)
    fecha_compra: Optional[date] = None
    metodo_pago: Optional[str] = "efectivo"
    monto_pagado: float = Field(default=0.0, ge=0)


class Compra(BaseModel):
    id: str
    codigo_compra: str
    proveedor_id: str
    total: float
    estado: str
    monto_pagado: float
    monto_pendiente: float
    metodo_pago: Optional[str] = None
    fecha_compra: date
    notas: Optional[str] = None
    created_at: Optional[datetime] = None
    detalles: list[DetalleCompra] = []

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Gastos
# ---------------------------------------------------------------------------

class GastoCreate(BaseModel):
    categoria_id: str
    descripcion: str = Field(..., min_length=2, max_length=200)
    monto: float = Field(..., gt=0)
    fecha_gasto: Optional[date] = None
    es_recurrente: bool = False
    frecuencia: Optional[str] = None
    comprobante: Optional[str] = None
    notas: Optional[str] = Field(None, max_length=500)


class Gasto(GastoCreate):
    id: str
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Pagos (tabla `pagos` — cobros de clientes y pagos a proveedores/gastos)
# ---------------------------------------------------------------------------

class PagoCreate(BaseModel):
    tipo: str = Field(..., description="'entrada' (cobro) o 'salida' (pago)")
    venta_id: Optional[str] = None
    compra_id: Optional[str] = None
    gasto_id: Optional[str] = None
    monto: float = Field(..., gt=0)
    metodo_pago: Optional[str] = "efectivo"
    notas: Optional[str] = None

    @field_validator("tipo")
    @classmethod
    def tipo_valido(cls, v: str) -> str:
        if v not in ("entrada", "salida"):
            raise ValueError("tipo debe ser 'entrada' o 'salida'")
        return v


class Pago(PagoCreate):
    id: str
    fecha_pago: Optional[datetime] = None
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Cierre de Mes (Mapeado a periodos_contables)
# ---------------------------------------------------------------------------

class CierreMesCreate(BaseModel):
    mes: int = Field(..., ge=1, le=12)
    anio: int = Field(..., ge=2020)

    @field_validator("anio")
    @classmethod
    def anio_razonable(cls, v: int) -> int:
        if v > datetime.now().year + 1:
            raise ValueError("El año no puede ser tan futuro.")
        return v


class CierreMes(CierreMesCreate):
    id: str
    estado: str
    total_ventas: float
    total_compras: float
    total_gastos: float
    ganancia_neta: float
    fecha_cierre: Optional[datetime] = None
    created_at: Optional[datetime] = None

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
