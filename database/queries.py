"""
database/queries.py
Funciones CRUD adaptadas a la base de datos de café en Supabase.
Todas las operaciones son síncronas (supabase-py usa httpx síncrono).

Correcciones aplicadas:
  - Imports corregidos (DetalleCompraCreate / DetalleVentaCreate)
  - buscar_clientes / listar_clientes filtran activo=true
  - crear_venta registra en salidas_cafe_tostado (trazabilidad)
  - crear_compra registra en entradas_cafe_verde (trazabilidad)
  - Campo "notas" unificado (eliminado "notes" inglés)
  - Nuevas funciones: actualizar_cliente, listar_proveedores,
    registrar_pago, listar_deudas_cliente, listar_ventas_cliente
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from typing import Any, Optional

from database.supabase_client import get_client
from database.models import (
    ClienteCreate,
    ClienteUpdate,
    CompraCreate,
    DetalleCompraCreate,
    DetalleVentaCreate,
    GastoCreate,
    PagoCreate,
    ProveedorCreate,
    VentaCreate,
    CierreMesCreate,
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
        **datos.model_dump(exclude_none=True),
    }
    resp = db.table("clientes").insert(payload).execute()
    return resp.data[0]


def buscar_clientes(nombre: str) -> list[dict]:
    """Busca clientes ACTIVOS cuyo nombre contenga el texto (case-insensitive)."""
    db = get_client()
    resp = (
        db.table("clientes")
        .select("*")
        .ilike("nombre", f"%{nombre}%")
        .eq("activo", True)
        .execute()
    )
    return resp.data


def obtener_cliente_por_id(cliente_id: str) -> Optional[dict]:
    """Devuelve un cliente por su UUID o None si no existe."""
    db = get_client()
    resp = db.table("clientes").select("*").eq("id", cliente_id).execute()
    return resp.data[0] if resp.data else None


def listar_clientes() -> list[dict]:
    """Devuelve todos los clientes ACTIVOS ordenados por nombre."""
    db = get_client()
    resp = (
        db.table("clientes")
        .select("*")
        .eq("activo", True)
        .order("nombre")
        .execute()
    )
    return resp.data


def actualizar_cliente(cliente_id: str, datos: ClienteUpdate) -> dict:
    """Actualiza los campos provistos de un cliente. Devuelve el registro actualizado."""
    db = get_client()
    payload = datos.model_dump(exclude_none=True)
    if not payload:
        raise ValueError("No se proporcionaron campos para actualizar.")
    resp = (
        db.table("clientes")
        .update(payload)
        .eq("id", cliente_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Cliente con ID {cliente_id} no encontrado.")
    return resp.data[0]


def eliminar_cliente(cliente_id: str) -> dict:
    """Soft-delete: marca al cliente como activo=false en lugar de borrarlo."""
    db = get_client()
    resp = (
        db.table("clientes")
        .update({"activo": False})
        .eq("id", cliente_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Cliente con ID {cliente_id} no encontrado.")
    return resp.data[0]


# ===========================================================================
# PROVEEDORES
# ===========================================================================

def listar_proveedores() -> list[dict]:
    """Devuelve todos los proveedores activos ordenados por nombre."""
    db = get_client()
    resp = (
        db.table("proveedores")
        .select("*")
        .eq("activo", True)
        .order("nombre")
        .execute()
    )
    return resp.data


def buscar_proveedor(nombre: str) -> list[dict]:
    """Busca proveedores activos por nombre parcial."""
    db = get_client()
    resp = (
        db.table("proveedores")
        .select("*")
        .ilike("nombre", f"%{nombre}%")
        .eq("activo", True)
        .execute()
    )
    return resp.data


def crear_proveedor(datos: ProveedorCreate) -> dict:
    """Inserta un nuevo proveedor y devuelve el registro creado."""
    db = get_client()
    payload = {
        "id": str(uuid.uuid4()),
        **datos.model_dump(exclude_none=True),
    }
    resp = db.table("proveedores").insert(payload).execute()
    return resp.data[0]


# ===========================================================================
# PRODUCTOS / INVENTARIO (Mapeado a cafe_tostado)
# ===========================================================================

def map_cafe_tostado_to_producto(ct: dict) -> dict:
    """Transforma un registro de cafe_tostado en la estructura compatible de Producto."""
    tipo = ct.get("tipos_tostado", {}).get("nombre", "Medio") if ct.get("tipos_tostado") else "Medio"
    tamano = ct.get("tamanos_grano", {}).get("nombre", "Mediano") if ct.get("tamanos_grano") else "Mediano"
    lote_cod = ct.get("lotes_tostado", {}).get("codigo_lote", "S/L") if ct.get("lotes_tostado") else "S/L"
    categoria = ct.get("categorias_tostado", {}).get("nombre", "") if ct.get("categorias_tostado") else ""

    costo = float(ct.get("costo_kg") or 0.0)
    # Margen estimado del 30% si no hay precio de venta definido
    precio_venta = round(costo * 1.3, 2) if costo > 0 else 15.00

    nombre_display = f"Café Tostado {tipo} {tamano}"
    if categoria:
        nombre_display += f" [{categoria}]"
    nombre_display += f" (Lote: {lote_cod})"

    return {
        "id": ct["id"],
        "nombre": nombre_display,
        "descripcion": f"Lote: {lote_cod} | Tipo: {tipo} | Grano: {tamano} | Categoría: {categoria}",
        "precio_venta": precio_venta,
        "precio_costo": costo,
        "stock": float(ct["cantidad_disponible_kg"] or 0.0),
        "unidad": "kg",
        "tipo_tostado": tipo,
        "tamano_grano": tamano,
        "codigo_lote": lote_cod,
        "categoria": categoria,
    }


def listar_productos() -> list[dict]:
    """Lista todos los registros de café tostado mapeados como productos."""
    db = get_client()
    resp = (
        db.table("cafe_tostado")
        .select(
            "*, tipos_tostado(nombre), tamanos_grano(nombre), "
            "lotes_tostado(codigo_lote), categorias_tostado(nombre)"
        )
        .execute()
    )
    return [map_cafe_tostado_to_producto(ct) for ct in resp.data]


def obtener_producto_por_id(producto_id: str) -> Optional[dict]:
    """Devuelve un café tostado mapeado como producto por su UUID."""
    db = get_client()
    resp = (
        db.table("cafe_tostado")
        .select(
            "*, tipos_tostado(nombre), tamanos_grano(nombre), "
            "lotes_tostado(codigo_lote), categorias_tostado(nombre)"
        )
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
    resp = db.table("cafe_verde").select("cantidad_disponible_kg, cantidad_kg").eq("id", cafe_verde_id).execute()
    if not resp.data:
        raise ValueError(f"Café verde con ID {cafe_verde_id} no encontrado.")

    stock_actual = float(resp.data[0]["cantidad_disponible_kg"] or 0.0)
    nuevo_stock = round(stock_actual + delta, 4)
    if nuevo_stock < 0:
        raise ValueError(
            f"Stock de café verde insuficiente. Disponible: {stock_actual} kg, solicitado: {abs(delta)} kg."
        )

    # También actualizar cantidad_kg total si es entrada
    update_payload: dict = {"cantidad_disponible_kg": nuevo_stock}
    if delta > 0:
        cantidad_total = float(resp.data[0]["cantidad_kg"] or 0.0)
        update_payload["cantidad_kg"] = round(cantidad_total + delta, 4)

    db_resp = (
        db.table("cafe_verde")
        .update(update_payload)
        .eq("id", cafe_verde_id)
        .execute()
    )
    return db_resp.data[0]


# ===========================================================================
# VENTAS
# ===========================================================================

def crear_venta(datos: VentaCreate) -> dict:
    """
    Registra una venta en ventas + ventas_detalle + salidas_cafe_tostado:
    1. Verifica stock disponible.
    2. Calcula subtotal, descuento, totales.
    3. Genera código de venta correlativo.
    4. Inserta registros, descuenta stock y registra salida para trazabilidad.
    """
    db = get_client()
    fecha_venta = datos.fecha_venta or date.today()
    subtotal = 0.0
    detalles_payload = []

    # 1. Validar y preparar detalles
    for detalle in datos.detalles:
        ct = (
            db.table("cafe_tostado")
            .select("*, tipo_tostado_id, tamano_grano_id")
            .eq("id", detalle.cafe_tostado_id)
            .execute()
        )
        if not ct.data:
            raise ValueError(f"Café tostado con ID {detalle.cafe_tostado_id} no encontrado.")
        row = ct.data[0]

        stock_disp = float(row["cantidad_disponible_kg"] or 0.0)
        if stock_disp < detalle.cantidad_kg:
            raise ValueError(
                f"Stock insuficiente para café tostado ID {detalle.cafe_tostado_id}. "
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
            "tipo_tostado_id": detalle.tipo_tostado_id or row.get("tipo_tostado_id"),
            "tamano_grano_id": detalle.tamano_grano_id or row.get("tamano_grano_id"),
            "presentacion_id": detalle.presentacion_id,
            "notas": detalle.notas,
        })

    subtotal = round(subtotal, 2)
    descuento = round(datos.descuento, 2)
    impuesto = 0.0  # Configurar desde config_empresa si se requiere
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

    # 3. Insertar detalles, actualizar stock y registrar salida (trazabilidad)
    for det in detalles_payload:
        det["venta_id"] = venta_id
        db.table("ventas_detalle").insert(det).execute()

        # Descontar stock de cafe_tostado
        actualizar_stock(det["cafe_tostado_id"], -det["cantidad_kg"])

        # Registrar en salidas_cafe_tostado para trazabilidad del inventario
        salida_payload = {
            "id": str(uuid.uuid4()),
            "cafe_tostado_id": det["cafe_tostado_id"],
            "cantidad_kg": det["cantidad_kg"],
            "motivo": "venta",
            "notas": f"Venta {codigo_venta}",
        }
        db.table("salidas_cafe_tostado").insert(salida_payload).execute()

    logger.info("Venta creada: %s | total: $%.2f | estado: %s", codigo_venta, total, estado)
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


def listar_ventas_cliente(cliente_id: str, solo_pendientes: bool = False) -> list[dict]:
    """Lista las ventas de un cliente específico, con opción de filtrar solo pendientes."""
    db = get_client()
    query = (
        db.table("ventas")
        .select("*")
        .eq("cliente_id", cliente_id)
        .order("fecha_venta", desc=True)
    )
    if solo_pendientes:
        query = query.in_("estado", ["pendiente", "parcial"])
    return query.execute().data


def actualizar_estado_venta(venta_id: str, nuevo_estado: str, monto_pagado: float) -> dict:
    """Actualiza el estado y monto pagado de una venta."""
    db = get_client()
    # Obtener total actual
    resp = db.table("ventas").select("total").eq("id", venta_id).execute()
    if not resp.data:
        raise ValueError(f"Venta con ID {venta_id} no encontrada.")
    total = float(resp.data[0]["total"])
    monto_pendiente = round(total - monto_pagado, 2)

    update_resp = (
        db.table("ventas")
        .update({
            "estado": nuevo_estado,
            "monto_pagado": monto_pagado,
            "monto_pendiente": monto_pendiente,
        })
        .eq("id", venta_id)
        .execute()
    )
    return update_resp.data[0]


# ===========================================================================
# COMPRAS (COMPRA DE MATERIA PRIMA / CAFÉ VERDE)
# ===========================================================================

def crear_compra(datos: CompraCreate) -> dict:
    """
    Registra una compra en compras + compras_detalle + entradas_cafe_verde
    e incrementa stock de café verde con trazabilidad completa.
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
            "notas": detalle.notas,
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

    # 3. Registrar detalles, sumar stock y registrar entrada (trazabilidad)
    for det in detalles_payload:
        det["compra_id"] = compra_id
        db.table("compras_detalle").insert(det).execute()

        # Actualizar stock disponible del café verde
        actualizar_stock_verde(det["cafe_verde_id"], det["cantidad_kg"])

        # Registrar en entradas_cafe_verde para trazabilidad
        entrada_payload = {
            "id": str(uuid.uuid4()),
            "cafe_verde_id": det["cafe_verde_id"],
            "cantidad_kg": det["cantidad_kg"],
            "precio_kg": det["precio_kg"],
            "costo_total": det["subtotal_linea"],
            "proveedor_id": datos.proveedor_id,
            "factura_compra": codigo_compra,
            "notas": f"Compra {codigo_compra}",
        }
        db.table("entradas_cafe_verde").insert(entrada_payload).execute()

    logger.info("Compra creada: %s | total: $%.2f", codigo_compra, total)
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
# PAGOS (cobros de clientes / pagos a proveedores)
# ===========================================================================

def registrar_pago(datos: PagoCreate) -> dict:
    """
    Registra un pago en la tabla `pagos`.
    Si es cobro de venta (tipo='entrada', venta_id provisto):
      - Actualiza monto_pagado y estado de la venta.
    Si es pago de compra (tipo='salida', compra_id provisto):
      - Actualiza monto_pagado y estado de la compra.
    """
    db = get_client()
    pago_id = str(uuid.uuid4())
    payload = {
        "id": pago_id,
        "tipo": datos.tipo,
        "venta_id": datos.venta_id,
        "compra_id": datos.compra_id,
        "gasto_id": datos.gasto_id,
        "monto": round(datos.monto, 2),
        "fecha_pago": datetime.utcnow().isoformat(),
        "metodo_pago": datos.metodo_pago,
        "notas": datos.notas,
    }
    db.table("pagos").insert(payload).execute()

    # Actualizar la venta si corresponde
    if datos.venta_id and datos.tipo == "entrada":
        venta_resp = db.table("ventas").select("total, monto_pagado").eq("id", datos.venta_id).execute()
        if venta_resp.data:
            venta = venta_resp.data[0]
            nuevo_pagado = round(float(venta["monto_pagado"] or 0) + datos.monto, 2)
            total_venta = float(venta["total"])
            nuevo_pendiente = round(total_venta - nuevo_pagado, 2)
            nuevo_estado = "pagada" if nuevo_pendiente <= 0 else "parcial"
            db.table("ventas").update({
                "monto_pagado": nuevo_pagado,
                "monto_pendiente": max(0.0, nuevo_pendiente),
                "estado": nuevo_estado,
            }).eq("id", datos.venta_id).execute()
            logger.info("Venta %s actualizada: pagado=$%.2f estado=%s", datos.venta_id[:8], nuevo_pagado, nuevo_estado)

    # Actualizar la compra si corresponde
    if datos.compra_id and datos.tipo == "salida":
        compra_resp = db.table("compras").select("total, monto_pagado").eq("id", datos.compra_id).execute()
        if compra_resp.data:
            compra = compra_resp.data[0]
            nuevo_pagado = round(float(compra["monto_pagado"] or 0) + datos.monto, 2)
            total_compra = float(compra["total"])
            nuevo_pendiente = round(total_compra - nuevo_pagado, 2)
            nuevo_estado = "pagada" if nuevo_pendiente <= 0 else "parcial"
            db.table("compras").update({
                "monto_pagado": nuevo_pagado,
                "monto_pendiente": max(0.0, nuevo_pendiente),
                "estado": nuevo_estado,
            }).eq("id", datos.compra_id).execute()

    return payload


def calcular_deuda_cliente(cliente_id: str) -> dict:
    """
    Calcula la deuda total de un cliente y el detalle de ventas pendientes.
    Retorna dict con total_deuda y lista de ventas pendientes.
    """
    ventas_pendientes = listar_ventas_cliente(cliente_id, solo_pendientes=True)
    total_deuda = round(sum(float(v["monto_pendiente"] or 0) for v in ventas_pendientes), 2)
    return {
        "total_deuda": total_deuda,
        "ventas_pendientes": ventas_pendientes,
        "num_ventas": len(ventas_pendientes),
    }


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

    logger.info("Período %02d/%d cerrado. Ganancia neta: $%.2f", datos.mes, datos.anio, ganancia_neta)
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
