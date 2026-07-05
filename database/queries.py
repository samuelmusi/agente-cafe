"""
database/queries.py
Funciones CRUD adaptadas a la base de datos de café en Supabase.
Todas las operaciones son síncronas.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from typing import Any, Optional

from database.supabase_client import get_client
from database.models import (
    ClienteCreate, CompraCreate, DetalleCompra, DetalleVenta,
    GastoCreate, VentaCreate, CierreMesCreate,
)

logger = logging.getLogger(__name__)


# ===========================================================================
# CLIENTES
# ===========================================================================

def crear_cliente(datos: ClienteCreate) -> dict:
    """Inserta un nuevo cliente y devuelve el registro creado."""
    db = get_client()
    payload = {
        "id": str(uuid.uuid4()),
        **datos.model_dump(),
    }
    resp = db.table("clientes").insert(payload).execute()
    return resp.data[0]


def buscar_clientes(nombre: str) -> list[dict]:
    """Busca clientes cuyo nombre contenga el texto (case-insensitive)."""
    db = get_client()
    resp = (
        db.table("clientes")
        .select("*")
        .ilike("nombre", f"%{nombre}%")
        .execute()
    )
    return resp.data


def obtener_cliente_por_id(cliente_id: str) -> Optional[dict]:
    """Devuelve un cliente por su UUID o None si no existe."""
    db = get_client()
    resp = db.table("clientes").select("*").eq("id", cliente_id).execute()
    return resp.data[0] if resp.data else None


def listar_clientes() -> list[dict]:
    """Devuelve todos los clientes ordenados por nombre."""
    db = get_client()
    resp = db.table("clientes").select("*").order("nombre").execute()
    return resp.data


# ===========================================================================
# PRODUCTOS / INVENTARIO (Mapeado a cafe_tostado)
# ===========================================================================

def map_cafe_tostado_to_producto(ct: dict) -> dict:
    """Transforma un registro de cafe_tostado en la estructura compatible de Producto."""
    tipo = ct.get("tipos_tostado", {}).get("nombre", "Medio") if ct.get("tipos_tostado") else "Medio"
    tamano = ct.get("tamanos_grano", {}).get("nombre", "Mediano") if ct.get("tamanos_grano") else "Mediano"
    lote_cod = ct.get("lotes_tostado", {}).get("codigo_lote", "S/L") if ct.get("lotes_tostado") else "S/L"
    
    costo = float(ct.get("costo_kg") or 0.0)
    # Si hay un precio habitual en la descripción o costo, lo estimamos. Margen 30%.
    precio_venta = round(costo * 1.3, 2) if costo > 0 else 15.00
    
    return {
        "id": ct["id"],
        "nombre": f"Café Tostado {tipo} {tamano} (Lote: {lote_cod})",
        "descripcion": f"Lote: {lote_cod} | Tipo: {tipo} | Grano: {tamano}",
        "precio_venta": precio_venta,
        "precio_costo": costo,
        "stock": float(ct["cantidad_disponible_kg"] or 0.0),
        "unidad": "kg",
        "tipo_tostado": tipo,
        "tamano_grano": tamano,
        "codigo_lote": lote_cod,
    }


def listar_productos() -> list[dict]:
    """Lista todos los registros de café tostado mapeados como productos."""
    db = get_client()
    resp = (
        db.table("cafe_tostado")
        .select("*, tipos_tostado(nombre), tamanos_grano(nombre), lotes_tostado(codigo_lote)")
        .execute()
    )
    return [map_cafe_tostado_to_producto(ct) for ct in resp.data]


def obtener_producto_por_id(producto_id: str) -> Optional[dict]:
    """Devuelve un café tostado mapeado como producto por su UUID."""
    db = get_client()
    resp = (
        db.table("cafe_tostado")
        .select("*, tipos_tostado(nombre), tamanos_grano(nombre), lotes_tostado(codigo_lote)")
        .eq("id", producto_id)
        .execute()
    )
    return map_cafe_tostado_to_producto(resp.data[0]) if resp.data else None


def buscar_productos(nombre: str) -> list[dict]:
    """Busca productos (café tostado) que coincidan con el nombre/lote/tipo."""
    todos = listar_productos()
    nombre_lower = nombre.lower()
    return [
        p for p in todos 
        if nombre_lower in p["nombre"].lower() or nombre_lower in p["descripcion"].lower()
    ]


def actualizar_stock(producto_id: str, delta: float) -> dict:
    """
    Incrementa o decrementa la cantidad disponible de un café tostado.
    Lanza ValueError si el stock resultante sería negativo.
    """
    db = get_client()
    resp = db.table("cafe_tostado").select("cantidad_disponible_kg").eq("id", producto_id).execute()
    if not resp.data:
        raise ValueError(f"Café tostado con ID {producto_id} no encontrado.")
    
    stock_actual = float(resp.data[0]["cantidad_disponible_kg"] or 0.0)
    nuevo_stock = round(stock_actual + delta, 4)
    if nuevo_stock < 0:
        raise ValueError(
            f"Stock insuficiente. Disponible: {stock_actual} kg, solicitado: {abs(delta)} kg."
        )
        
    db_resp = (
        db.table("cafe_tostado")
        .update({"cantidad_disponible_kg": nuevo_stock})
        .eq("id", producto_id)
        .execute()
    )
    return db_resp.data[0]


# ===========================================================================
# STOCK MATERIA PRIMA (CAFÉ VERDE)
# ===========================================================================

def listar_cafe_verde() -> list[dict]:
    """Lista el stock de café verde disponible."""
    db = get_client()
    resp = db.table("cafe_verde").select("*, proveedores(nombre)").execute()
    return resp.data


def actualizar_stock_verde(cafe_verde_id: str, delta: float) -> dict:
    """Incrementa o decrementa la cantidad disponible de café verde."""
    db = get_client()
    resp = db.table("cafe_verde").select("cantidad_disponible_kg").eq("id", cafe_verde_id).execute()
    if not resp.data:
        raise ValueError(f"Café verde con ID {cafe_verde_id} no encontrado.")
        
    stock_actual = float(resp.data[0]["cantidad_disponible_kg"] or 0.0)
    nuevo_stock = round(stock_actual + delta, 4)
    if nuevo_stock < 0:
        raise ValueError(
            f"Stock de café verde insuficiente. Disponible: {stock_actual} kg, solicitado: {abs(delta)} kg."
        )
        
    db_resp = (
        db.table("cafe_verde")
        .update({"cantidad_disponible_kg": nuevo_stock})
        .eq("id", cafe_verde_id)
        .execute()
    )
    return db_resp.data[0]


# ===========================================================================
# VENTAS
# ===========================================================================

def crear_venta(datos: VentaCreate) -> dict:
    """
    Registra una venta en las tablas ventas y ventas_detalle:
    1. Verifica stock disponible en cafe_tostado.
    2. Calcula subtotal, impuestos y totales.
    3. Genera un código de venta correlativo.
    4. Inserta registros y descuenta stock.
    """
    db = get_client()
    fecha_venta = datos.fecha_venta or date.today()
    subtotal = 0.0
    detalles_payload = []
    
    # 1. Validar y preparar detalles
    for detalle in datos.detalles:
        ct = db.table("cafe_tostado").select("*, tipos_tostado(id), tamanos_grano(id)").eq("id", detalle.cafe_tostado_id).execute()
        if not ct.data:
            raise ValueError(f"Café tostado con ID {detalle.cafe_tostado_id} no encontrado.")
        row = ct.data[0]
        
        stock_disp = float(row["cantidad_disponible_kg"] or 0.0)
        if stock_disp < detalle.cantidad_kg:
            raise ValueError(
                f"Stock insuficiente para el café tostado ID {detalle.cafe_tostado_id}. "
                f"Disponible: {stock_disp} kg, solicitado: {detalle.cantidad_kg} kg."
            )
            
        subtotal_linea = round(detalle.cantidad_kg * detalle.precio_kg, 2)
        subtotal += subtotal_linea
        
        detalles_payload.append({
            "id": str(uuid.uuid4()),
            "cafe_tostado_id": detalle.cafe_tostado_id,
            "cantidad_kg": detalle.cantidad_kg,
            "precio_kg": detalle.precio_kg,
            "subtotal_linea": subtotal_linea,
            "tipo_tostado_id": row.get("tipo_tostado_id"),
            "tamano_grano_id": row.get("tamano_grano_id"),
            "presentacion_id": detalle.presentacion_id,
            "notas": detalle.notes if hasattr(detalle, "notes") else detalle.notas
        })
        
    subtotal = round(subtotal, 2)
    descuento = round(datos.descuento, 2)
    
    # Supuesto impuesto del 0% por defecto a menos que se configure
    impuesto = 0.0
    total = round(subtotal - descuento + impuesto, 2)
    monto_pagado = round(datos.monto_pagado, 2)
    monto_pendiente = round(total - monto_pagado, 2)
    
    estado = "pagada"
    if monto_pagado == 0:
        estado = "pendiente"
    elif monto_pendiente > 0:
        estado = "parcial"
        
    # Generar código correlativo de venta
    codigo_venta = f"VEN-{fecha_venta.strftime('%Y%m')}-{str(uuid.uuid4())[:6].upper()}"
    
    # 2. Insertar cabecera de venta
    venta_id = str(uuid.uuid4())
    venta_data = {
        "id": venta_id,
        "codigo_venta": codigo_venta,
        "cliente_id": datos.cliente_id,
        "fecha_venta": str(fecha_venta),
        "subtotal": subtotal,
        "descuento": descuento,
        "impuesto": impuesto,
        "total": total,
        "estado": estado,
        "monto_pagado": monto_pagado,
        "monto_pendiente": monto_pendiente,
        "metodo_pago": datos.metodo_pago,
        "notas": datos.notas,
    }
    
    db.table("ventas").insert(venta_data).execute()
    
    # 3. Insertar detalles y actualizar stock
    for det in detalles_payload:
        det["venta_id"] = venta_id
        db.table("ventas_detalle").insert(det).execute()
        actualizar_stock(det["cafe_tostado_id"], -det["cantidad_kg"])
        
    logger.info("Venta creada exitosamente: %s | total: $%.2f", codigo_venta, total)
    return {**venta_data, "detalles": detalles_payload}


def listar_ventas(mes: Optional[int] = None, anio: Optional[int] = None) -> list[dict]:
    """Lista ventas registradas, con filtro opcional por período."""
    db = get_client()
    query = db.table("ventas").select("*, clientes(nombre)").order("fecha_venta", desc=True)
    
    if mes and anio:
        inicio = f"{anio}-{mes:02d}-01"
        fin = f"{anio}-{mes + 1:02d}-01" if mes < 12 else f"{anio + 1}-01-01"
        query = query.gte("fecha_venta", inicio).lt("fecha_venta", fin)
        
    return query.execute().data


# ===========================================================================
# COMPRAS (COMPRA DE MATERIA PRIMA / CAFÉ VERDE)
# ===========================================================================

def crear_compra(datos: CompraCreate) -> dict:
    """
    Registra una compra en compras y compras_detalle, e incrementa stock de café verde.
    """
    db = get_client()
    fecha_compra = datos.fecha_compra or date.today()
    total = 0.0
    detalles_payload = []
    
    # 1. Preparar detalles
    for detalle in datos.detalles:
        subtotal_linea = round(detalle.cantidad_kg * detalle.precio_kg, 2)
        total += subtotal_linea
        detalles_payload.append({
            "id": str(uuid.uuid4()),
            "cafe_verde_id": detalle.cafe_verde_id,
            "cantidad_kg": detalle.cantidad_kg,
            "precio_kg": detalle.precio_kg,
            "subtotal_linea": subtotal_linea,
            "notas": detalle.notas
        })
        
    total = round(total, 2)
    monto_pagado = round(datos.monto_pagado, 2)
    monto_pendiente = round(total - monto_pagado, 2)
    
    estado = "pagada"
    if monto_pagado == 0:
        estado = "pendiente"
    elif monto_pendiente > 0:
        estado = "parcial"
        
    codigo_compra = f"COM-{fecha_compra.strftime('%Y%m')}-{str(uuid.uuid4())[:6].upper()}"
    
    # 2. Registrar cabecera
    compra_id = str(uuid.uuid4())
    compra_data = {
        "id": compra_id,
        "codigo_compra": codigo_compra,
        "proveedor_id": datos.proveedor_id,
        "fecha_compra": str(fecha_compra),
        "total": total,
        "estado": estado,
        "monto_pagado": monto_pagado,
        "monto_pendiente": monto_pendiente,
        "metodo_pago": datos.metodo_pago,
        "notas": datos.notas,
    }
    
    db.table("compras").insert(compra_data).execute()
    
    # 3. Registrar detalles y sumar stock de café verde
    for det in detalles_payload:
        det["compra_id"] = compra_id
        db.table("compras_detalle").insert(det).execute()
        actualizar_stock_verde(det["cafe_verde_id"], det["cantidad_kg"])
        
    logger.info("Compra creada exitosamente: %s | total: $%.2f", codigo_compra, total)
    return {**compra_data, "detalles": detalles_payload}


def listar_compras(mes: Optional[int] = None, anio: Optional[int] = None) -> list[dict]:
    """Lista compras registradas con filtro opcional por período."""
    db = get_client()
    query = db.table("compras").select("*, proveedores(nombre)").order("fecha_compra", desc=True)
    
    if mes and anio:
        inicio = f"{anio}-{mes:02d}-01"
        fin = f"{anio}-{mes + 1:02d}-01" if mes < 12 else f"{anio + 1}-01-01"
        query = query.gte("fecha_compra", inicio).lt("fecha_compra", fin)
        
    return query.execute().data


# ===========================================================================
# GASTOS
# ===========================================================================

def crear_gasto(datos: GastoCreate) -> dict:
    """Registra un gasto en la base de datos."""
    db = get_client()
    payload = {
        "id": str(uuid.uuid4()),
        "categoria_id": datos.categoria_id,
        "descripcion": datos.descripcion,
        "monto": round(datos.monto, 2),
        "fecha_gasto": str(datos.fecha_gasto or date.today()),
        "es_recurrente": datos.es_recurrente,
        "frecuencia": datos.frecuencia,
        "comprobante": datos.comprobante,
        "notas": datos.notas,
    }
    resp = db.table("gastos").insert(payload).execute()
    return resp.data[0]


def listar_gastos(mes: Optional[int] = None, anio: Optional[int] = None) -> list[dict]:
    """Lista gastos registrados con join a categorias_gasto."""
    db = get_client()
    query = db.table("gastos").select("*, categorias_gasto(nombre)").order("fecha_gasto", desc=True)
    
    if mes and anio:
        inicio = f"{anio}-{mes:02d}-01"
        fin = f"{anio}-{mes + 1:02d}-01" if mes < 12 else f"{anio + 1}-01-01"
        query = query.gte("fecha_gasto", inicio).lt("fecha_gasto", fin)
        
    return query.execute().data


# ===========================================================================
# PERIODOS CONTABLES (CIERRE DE MES)
# ===========================================================================

def existe_cierre(mes: int, anio: int) -> bool:
    """Verifica si el mes ya fue cerrado en periodos_contables."""
    db = get_client()
    resp = (
        db.table("periodos_contables")
        .select("id")
        .eq("mes", mes)
        .eq("anio", anio)
        .eq("estado", "cerrado")
        .execute()
    )
    return len(resp.data) > 0


def crear_cierre_mes(datos: CierreMesCreate) -> dict:
    """Calcula las sumatorias del mes y las registra como cierre contable."""
    if existe_cierre(datos.mes, datos.anio):
        raise ValueError(f"El período contable {datos.mes:02d}/{datos.anio} ya está cerrado.")
        
    ventas = listar_ventas(datos.mes, datos.anio)
    compras = listar_compras(datos.mes, datos.anio)
    gastos = listar_gastos(datos.mes, datos.anio)
    
    total_ventas = round(sum(float(v["total"] or 0.0) for v in ventas), 2)
    total_compras = round(sum(float(c["total"] or 0.0) for c in compras), 2)
    total_gastos = round(sum(float(g["monto"] or 0.0) for g in gastos), 2)
    ganancia_neta = round(total_ventas - (total_compras + total_gastos), 2)
    
    db = get_client()
    
    # Revisamos si existe el periodo contable para actualizarlo, sino insertamos
    exist_period = (
        db.table("periodos_contables")
        .select("id")
        .eq("mes", datos.mes)
        .eq("anio", datos.anio)
        .execute()
    )
    
    payload = {
        "mes": datos.mes,
        "anio": datos.anio,
        "estado": "cerrado",
        "total_ventas": total_ventas,
        "total_compras": total_compras,
        "total_gastos": total_gastos,
        "ganancia_neta": ganancia_neta,
        "fecha_cierre": datetime.utcnow().isoformat(),
    }
    
    if exist_period.data:
        period_id = exist_period.data[0]["id"]
        resp = db.table("periodos_contables").update(payload).eq("id", period_id).execute()
    else:
        payload["id"] = str(uuid.uuid4())
        resp = db.table("periodos_contables").insert(payload).execute()
        
    logger.info("Período %02d/%d cerrado exitosamente.", datos.mes, datos.anio)
    return resp.data[0]


def obtener_reporte(mes: int, anio: int) -> dict:
    """Devuelve un reporte consolidado de ingresos, egresos y utilidad del mes."""
    ventas = listar_ventas(mes, anio)
    compras = listar_compras(mes, anio)
    gastos = listar_gastos(mes, anio)
    
    ingresos = round(sum(float(v["total"] or 0.0) for v in ventas), 2)
    total_compras = round(sum(float(c["total"] or 0.0) for c in compras), 2)
    total_gastos = round(sum(float(g["monto"] or 0.0) for g in gastos), 2)
    egresos = round(total_compras + total_gastos, 2)
    utilidad = round(ingresos - egresos, 2)
    
    return {
        "mes": mes,
        "anio": anio,
        "ingresos": ingresos,
        "total_compras": total_compras,
        "total_gastos": total_gastos,
        "egresos": egresos,
        "utilidad": utilidad,
        "num_ventas": len(ventas),
        "num_compras": len(compras),
        "num_gastos": len(gastos),
    }
