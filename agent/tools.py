"""
agent/tools.py
Herramientas (tools/functions) que el agente puede invocar para interactuar
con la base de datos de Supabase de forma autónoma.

El agente puede ejecutar CRUD completo:
  - Registrar / consultar / editar / eliminar clientes
  - Registrar ventas, compras, gastos
  - Registrar pagos (cobros y pagos a proveedores)
  - Consultar deuda de clientes
  - Consultar inventario (café verde y tostado)
  - Generar reportes contables
  - Cerrar períodos contables

REGLAS APLICADAS:
  - Soft-delete únicamente (activo=false, nunca DELETE físico)
  - Validar stock antes de vender
  - Búsqueda parcial por nombre
  - Nunca inventar datos — si no está en BD, decirlo
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime

from database import queries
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
from utils.helpers import formato_usd, nombre_mes, formato_fecha

logger = logging.getLogger(__name__)


# ===========================================================================
# 0. CONSULTAR ESQUEMA DE TABLA (anti-alucinación)
# ===========================================================================

def consultar_esquema_tabla(tabla: str = "clientes") -> str:
    """
    Consulta la estructura REAL de una tabla de la base de datos en tiempo real.
    Devuelve campos, tipos, obligatoriedad y valores de catálogo existentes.
    Usar SIEMPRE antes de pedir datos al usuario para un registro.

    Args:
        tabla: Nombre de la tabla (clientes, ventas, compras, gastos, cafe_tostado, cafe_verde).

    Returns:
        Esquema formateado con campos reales y catálogos disponibles en la BD.
    """
    try:
        from database.schema_info import formatear_esquema_tabla
        return formatear_esquema_tabla(tabla.strip().lower())
    except Exception as e:
        logger.error("Error en consultar_esquema_tabla: %s", e, exc_info=True)
        return f"❌ Error al consultar esquema de '{tabla}': {str(e)}"


# ===========================================================================
# 1. REGISTRAR VENTA
# ===========================================================================

def registrar_venta(
    cliente_nombre: str,
    descripcion_cafe: str,
    cantidad_kg: float,
    precio_kg: float,
    metodo_pago: str = "efectivo",
    notas: str = "",
    confirmar: bool = False,
) -> str:
    """
    Registra una venta de café tostado a un cliente. Descuenta el stock automáticamente.

    Args:
        cliente_nombre: Nombre del cliente (ej: 'Carlos', 'Jesús Pérez'). Si no existe, se crea.
        descripcion_cafe: Término para localizar el café tostado (ej: 'Medio', 'LOT-2026-001', 'Grande').
        cantidad_kg: Kilogramos de café vendidos.
        precio_kg: Precio acordado por kilogramo en USD.
        metodo_pago: Método de pago ('efectivo', 'transferencia', 'tarjeta', 'crédito').
        notas: Observaciones adicionales.

    Returns:
        Mensaje de confirmación con el resumen de la venta, o error detallado.
    """
    try:
        # Validación anti-alucinación: verificar que los datos no estén vacíos
        if not cliente_nombre or not cliente_nombre.strip():
            return "❌ No puedo registrar una venta sin un nombre de cliente real. Dame el nombre del cliente."
        if not descripcion_cafe or not descripcion_cafe.strip():
            return "❌ No puedo registrar una venta sin una descripción del café. Dame el tipo de café."
        if cantidad_kg <= 0:
            return "❌ La cantidad debe ser mayor a 0. Dame una cantidad real en kg."
        if precio_kg <= 0:
            return "❌ El precio debe ser mayor a 0. Dame un precio real por kg."

        # A. Validar que el cliente exista en la base de datos real
        clientes = queries.buscar_clientes(cliente_nombre)
        if not clientes:
            return (
                f"⚠️ No encontré al cliente '{cliente_nombre}' en la base de datos. "
                "No voy a crear clientes automáticamente. Si deseas registrarlo, envía sus datos reales, "
                "regístralo primero y confirma con 'sí, registrar'."
            )

        cliente = clientes[0]
        msg_cliente = f"👤 Cliente: **{cliente['nombre']}**"
        cliente_id = cliente["id"]

        # B. Buscar café tostado disponible
        todos_productos = queries.listar_productos()
        if not todos_productos:
            return "❌ No hay café tostado registrado en el inventario. Primero registra café tostado antes de vender."

        criterio = descripcion_cafe.lower()
        coincidencias = [
            p for p in todos_productos
            if criterio in p["nombre"].lower() or criterio in p["descripcion"].lower()
        ]

        if not coincidencias:
            opciones = "\n".join([f"  • {p['nombre']}: {p['stock']} kg" for p in todos_productos])
            return (
                f"❌ No encontré café tostado que coincida con '{descripcion_cafe}'.\n"
                f"📦 Stock disponible:\n{opciones or '  Sin stock registrado.'}\n"
                f"⚠️ No voy a inventar un producto. Elige uno de la lista real."
            )

        # Tomar la coincidencia con mayor stock disponible
        coincidencia = max(coincidencias, key=lambda p: p["stock"])
        cafe_tostado_id = coincidencia["id"]
        cafe_nombre = coincidencia["nombre"]

        # C. Validar stock
        if coincidencia["stock"] < cantidad_kg:
            return (
                f"⚠️ Stock insuficiente de '{cafe_nombre}'.\n"
                f"  Disponible: **{coincidencia['stock']} kg**\n"
                f"  Solicitado: **{cantidad_kg} kg**\n"
                f"¿Deseas vender solo lo disponible ({coincidencia['stock']} kg)?"
            )

        if not confirmar:
            return (
                f"📝 **Confirmación requerida**\n"
                f"- Cliente: {cliente['nombre']}\n"
                f"- Café: {cafe_nombre}\n"
                f"- Cantidad: {cantidad_kg} kg\n"
                f"- Precio/kg: {formato_usd(precio_kg)}\n"
                f"- Método: {metodo_pago}\n"
                f"Responde 'sí, registrar' para ejecutar esta operación."
            )

        # D. Crear venta
        es_credito = metodo_pago.lower() in ("crédito", "credito", "fiado")
        monto_pagado = 0.0 if es_credito else round(cantidad_kg * precio_kg, 2)

        detalle = DetalleVentaCreate(
            cafe_tostado_id=cafe_tostado_id,
            cantidad_kg=cantidad_kg,
            precio_kg=precio_kg,
            notas=notas,
        )
        venta_payload = VentaCreate(
            cliente_id=cliente_id,
            detalles=[detalle],
            notas=notas,
            metodo_pago=metodo_pago,
            monto_pagado=monto_pagado,
        )
        resultado = queries.crear_venta(venta_payload)
        total = resultado["total"]

        return (
            f"✅ **Venta Registrada**\n"
            f"- **Código:** `{resultado['codigo_venta']}`\n"
            f"- {msg_cliente}\n"
            f"- **Café:** {cafe_nombre}\n"
            f"- **Cantidad:** {cantidad_kg} kg\n"
            f"- **Precio/kg:** {formato_usd(precio_kg)}\n"
            f"- **Total:** {formato_usd(total)}\n"
            f"- **Pagado:** {formato_usd(monto_pagado)}\n"
            f"- **Pendiente:** {formato_usd(total - monto_pagado)}\n"
            f"- **Estado:** {resultado['estado'].upper()}\n"
            f"- **Método pago:** {metodo_pago}"
        )

    except Exception as e:
        logger.error("Error en registrar_venta tool: %s", e, exc_info=True)
        return f"❌ Error al registrar la venta: {str(e)}"


# ===========================================================================
# 2. REGISTRAR COMPRA (CAFÉ VERDE)
# ===========================================================================

def registrar_compra(
    proveedor_nombre: str,
    etapa: str,
    calidad: str,
    variedad: str,
    origen: str,
    cantidad_kg: float,
    precio_kg: float,
    metodo_pago: str = "efectivo",
    notas: str = "",
    confirmar: bool = False,
) -> str:
    """
    Registra una compra de café verde a un proveedor e incrementa el stock de materia prima.

    Args:
        proveedor_nombre: Nombre del proveedor (ej: 'Finca Las Flores'). Se crea si no existe.
        etapa: Etapa del café verde: 'pergamino' o 'verde'.
        calidad: Calidad del café: 'Especialidad', 'Premium' o 'Comercial'.
        variedad: Variedad botánica (ej: 'Arábica', 'Robusta', 'Bourbon', 'Caturra').
        origen: Lugar de origen (ej: 'Loja', 'Pichincha', 'Colombia').
        cantidad_kg: Kilogramos comprados.
        precio_kg: Costo por kilogramo en USD.
        metodo_pago: Método de pago ('efectivo', 'transferencia', etc.).
        notas: Observaciones de la compra.

    Returns:
        Mensaje de confirmación o error detallado.
    """
    try:
        # Validación anti-alucinación: verificar que los datos no estén vacíos
        if not proveedor_nombre or not proveedor_nombre.strip():
            return "❌ No puedo registrar una compra sin un nombre de proveedor real. Dame el nombre del proveedor."
        if not etapa or not etapa.strip():
            return "❌ No puedo registrar una compra sin especificar la etapa (pergamino o verde)."
        if not calidad or not calidad.strip():
            return "❌ No puedo registrar una compra sin especificar la calidad. Dame la calidad del café."
        if not variedad or not variedad.strip():
            return "❌ No puedo registrar una compra sin especificar la variedad. Dame la variedad del café."
        if not origen or not origen.strip():
            return "❌ No puedo registrar una compra sin especificar el origen. Dame el origen del café."
        if cantidad_kg <= 0:
            return "❌ La cantidad debe ser mayor a 0. Dame una cantidad real en kg."
        if precio_kg <= 0:
            return "❌ El precio debe ser mayor a 0. Dame un precio real por kg."

        db = get_client()
        etapa_norm = etapa.lower().strip()
        if etapa_norm not in ("pergamino", "verde"):
            etapa_norm = "verde"

        # A. Validar proveedor existente en la base de datos real
        proveedores = queries.buscar_proveedor(proveedor_nombre)
        if not proveedores:
            return (
                f"⚠️ No encontré al proveedor '{proveedor_nombre}' en la base de datos.\n"
                f"¿Quieres que lo registre primero? Responde con:\n"
                f"  \"Registrar proveedor {proveedor_nombre}\" (y opcionalmente contacto, teléfono, email, país, región, certificaciones)\n"
                f"  y luego \"sí, registrar\" para crearlo.\n"
                f"Una vez creado, podrás registrar la compra normalmente."
            )

        proveedor_id = proveedores[0]["id"]
        msg_prov = f"🏭 Proveedor: **{proveedores[0]['nombre']}**"

        if not confirmar:
            return (
                f"📝 **Confirmación requerida**\n"
                f"- Proveedor: {proveedores[0]['nombre']}\n"
                f"- Etapa: {etapa_norm}\n"
                f"- Calidad: {calidad}\n"
                f"- Variedad: {variedad}\n"
                f"- Cantidad: {cantidad_kg} kg\n"
                f"Responde 'sí, registrar' para ejecutar esta operación."
            )

        # B. Buscar o crear café verde (materia prima)
        cv_resp = (
            db.table("cafe_verde")
            .select("*")
            .eq("proveedor_id", proveedor_id)
            .eq("etapa", etapa_norm)
            .eq("calidad", calidad)
            .ilike("variedad", variedad)
            .execute()
        )

        if not cv_resp.data:
            return (
                f"⚠️ No encontré un registro existente de café verde para '{variedad}' con calidad '{calidad}'. "
                "No voy a crear inventario automáticamente. Primero confirma el lote o regístralo manualmente."
            )

        cv_id = cv_resp.data[0]["id"]
        msg_cv = f"🌱 Café verde existente ({variedad} - {calidad}) actualizado."

        # C. Registrar compra
        detalle = DetalleCompraCreate(
            cafe_verde_id=cv_id,
            cantidad_kg=cantidad_kg,
            precio_kg=precio_kg,
            notas=notas,
        )
        compra_payload = CompraCreate(
            proveedor_id=proveedor_id,
            detalles=[detalle],
            notas=notas,
            metodo_pago=metodo_pago,
            monto_pagado=round(cantidad_kg * precio_kg, 2) if metodo_pago.lower() != "crédito" else 0.0,
        )
        resultado = queries.crear_compra(compra_payload)

        return (
            f"✅ **Compra de Café Verde Registrada**\n"
            f"- **Código:** `{resultado['codigo_compra']}`\n"
            f"- {msg_prov}\n"
            f"- {msg_cv}\n"
            f"- **Variedad:** {variedad} ({etapa_norm}) | **Origen:** {origen}\n"
            f"- **Calidad:** {calidad}\n"
            f"- **Cantidad:** {cantidad_kg} kg\n"
            f"- **Precio/kg:** {formato_usd(precio_kg)}\n"
            f"- **Total compra:** {formato_usd(resultado['total'])}\n"
            f"- **Estado:** {resultado['estado'].upper()}\n"
            f"- 📦 Stock de café verde incrementado en **+{cantidad_kg} kg**"
        )

    except Exception as e:
        logger.error("Error en registrar_compra tool: %s", e, exc_info=True)
        return f"❌ Error al registrar la compra: {str(e)}"


# ===========================================================================
# 3. REGISTRAR GASTO
# ===========================================================================

def registrar_gasto(
    monto: float,
    descripcion: str,
    categoria_nombre: str,
    es_recurrente: bool = False,
    frecuencia: str = "mensual",
    notas: str = "",
    confirmar: bool = False,
) -> str:
    """
    Registra un gasto operativo (luz, agua, empaque, alquiler, etc.).

    Args:
        monto: Importe monetario del gasto en USD.
        descripcion: Descripción del gasto (ej: 'Bolsas trilaminadas 250g').
        categoria_nombre: Categoría del gasto (ej: 'Empaque', 'Servicios', 'Alquiler').
        es_recurrente: True si es un gasto fijo recurrente.
        frecuencia: Periodicidad si es recurrente ('mensual', 'semanal', 'anual').
        notas: Comentarios adicionales.

    Returns:
        Mensaje de éxito o error.
    """
    try:
        # Validación anti-alucinación: verificar que los datos no estén vacíos
        if monto <= 0:
            return "❌ El monto debe ser mayor a 0. Dame un monto real en USD."
        if not descripcion or not descripcion.strip():
            return "❌ No puedo registrar un gasto sin una descripción. Dame la descripción del gasto."
        if not categoria_nombre or not categoria_nombre.strip():
            return "❌ No puedo registrar un gasto sin una categoría. Dame la categoría del gasto."

        db = get_client()

        # A. Validar categoría existente en la base de datos real
        cat_resp = db.table("categorias_gasto").select("*").ilike("nombre", f"%{categoria_nombre}%").execute()
        if not cat_resp.data:
            # Listar categorías disponibles para ayudar al usuario
            todas_categorias = db.table("categorias_gasto").select("nombre").order("nombre").execute()
            disponibles = ", ".join([c["nombre"] for c in todas_categorias.data]) if todas_categorias.data else "Ninguna"
            return (
                f"⚠️ No encontré la categoría '{categoria_nombre}' en la base de datos. "
                f"No voy a crear categorías automáticamente. Categorías disponibles: {disponibles}. "
                "Usa una categoría existente o regístrala manualmente."
            )

        categoria_id = cat_resp.data[0]["id"]
        msg_cat = f"📂 Categoría: **{cat_resp.data[0]['nombre']}**"

        if not confirmar:
            return (
                f"📝 **Confirmación requerida**\n"
                f"- Descripción: {descripcion}\n"
                f"- Monto: {formato_usd(monto)}\n"
                f"- Categoría: {cat_resp.data[0]['nombre']}\n"
                f"Responde 'sí, registrar' para ejecutar esta operación."
            )

        # B. Registrar gasto
        payload = GastoCreate(
            categoria_id=categoria_id,
            descripcion=descripcion,
            monto=monto,
            es_recurrente=es_recurrente,
            frecuencia=frecuencia if es_recurrente else None,
            notas=notas,
        )
        resultado = queries.crear_gasto(payload)

        return (
            f"✅ **Gasto Operativo Registrado**\n"
            f"- **Descripción:** {descripcion}\n"
            f"- **Importe:** {formato_usd(monto)}\n"
            f"- {msg_cat}\n"
            f"- **Recurrente:** {'Sí — ' + frecuencia if es_recurrente else 'No (puntual)'}\n"
            f"- **Fecha:** {formato_fecha(resultado.get('fecha_gasto', date.today()))}"
        )

    except Exception as e:
        logger.error("Error en registrar_gasto tool: %s", e, exc_info=True)
        return f"❌ Error al registrar el gasto: {str(e)}"


# ===========================================================================
# 4. CONSULTAR INVENTARIO
# ===========================================================================

def consultar_inventario() -> str:
    """
    Consulta y devuelve un reporte detallado del stock actual de café tostado y café verde.
    Incluye cantidades disponibles, costos y precios estimados de venta.
    """
    try:
        productos = queries.listar_productos()
        cafe_verde = queries.listar_cafe_verde()

        lineas = ["📦 **INVENTARIO ACTUAL**", ""]

        lineas.append("☕ **Café Tostado (listo para venta):**")
        if productos:
            for p in productos:
                lineas.append(
                    f"  • **{p['nombre']}**\n"
                    f"    Stock: {p['stock']} kg | "
                    f"Costo: {formato_usd(p['precio_costo'])}/kg | "
                    f"Precio venta est.: {formato_usd(p['precio_venta'])}/kg"
                )
        else:
            lineas.append("  *Sin stock de café tostado registrado.*")

        lineas.append("")
        lineas.append("🌱 **Café Verde (materia prima):**")
        if cafe_verde:
            for cv in cafe_verde:
                prov = cv.get("proveedores", {})
                prov_nombre = prov.get("nombre", "Desconocido") if prov else "Desconocido"
                disponible = float(cv.get("cantidad_disponible_kg") or 0)
                lineas.append(
                    f"  • **{cv.get('variedad', 'N/A')}** ({cv.get('calidad', '')} — {cv.get('etapa', '')})\n"
                    f"    Disponible: {disponible} kg | "
                    f"Proveedor: {prov_nombre} | "
                    f"Compra: {formato_usd(float(cv.get('precio_kg') or 0))}/kg"
                )
        else:
            lineas.append("  *Sin café verde registrado en inventario.*")

        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en consultar_inventario tool: %s", e, exc_info=True)
        return f"❌ Error al consultar el inventario: {str(e)}"


# ===========================================================================
# 5. CONSULTAR REPORTE CONTABLE
# ===========================================================================

def consultar_reporte(mes: int, anio: int) -> str:
    """
    Genera un reporte consolidado de ingresos, compras, gastos y utilidad del mes.

    Args:
        mes: Número del mes (1-12).
        anio: Año (ej: 2026).

    Returns:
        Reporte contable formateado del período solicitado.
    """
    try:
        rep = queries.obtener_reporte(mes, anio)
        emoji_utilidad = "📈" if rep["utilidad"] >= 0 else "📉"
        return (
            f"📊 **Reporte Contable — {nombre_mes(mes)} {anio}**\n\n"
            f"- 💰 **Ingresos por ventas:** {formato_usd(rep['ingresos'])} ({rep['num_ventas']} ventas)\n"
            f"- 📥 **Compras (café verde):** {formato_usd(rep['total_compras'])} ({rep['num_compras']} compras)\n"
            f"- 💸 **Gastos operativos:** {formato_usd(rep['total_gastos'])} ({rep['num_gastos']} gastos)\n"
            f"- 📤 **Egresos totales:** {formato_usd(rep['egresos'])}\n"
            f"- {emoji_utilidad} **Utilidad neta:** {formato_usd(rep['utilidad'])}"
        )
    except Exception as e:
        logger.error("Error en consultar_reporte tool: %s", e, exc_info=True)
        return f"❌ Error al generar el reporte: {str(e)}"


# ===========================================================================
# 6. CERRAR MES CONTABLE
# ===========================================================================

def cerrar_mes(mes: int, anio: int) -> str:
    """
    Realiza el cierre contable definitivo del mes y año indicados.
    Calcula totales de ventas, compras y gastos, y los archiva en periodos_contables.

    Args:
        mes: Número del mes a cerrar (1-12).
        anio: Año del período a cerrar.

    Returns:
        Resumen del cierre ejecutado o error si ya estaba cerrado.
    """
    try:
        payload = CierreMesCreate(mes=mes, anio=anio)
        cierre = queries.crear_cierre_mes(payload)
        emoji = "📈" if float(cierre.get("ganancia_neta", 0)) >= 0 else "📉"
        return (
            f"🔒 **Cierre de Período Ejecutado**\n\n"
            f"El mes de **{nombre_mes(mes)} {anio}** ha sido cerrado correctamente.\n"
            f"- 💰 **Ventas:** {formato_usd(float(cierre['total_ventas']))}\n"
            f"- 📥 **Compras:** {formato_usd(float(cierre['total_compras']))}\n"
            f"- 💸 **Gastos:** {formato_usd(float(cierre['total_gastos']))}\n"
            f"- {emoji} **Ganancia neta:** {formato_usd(float(cierre['ganancia_neta']))}"
        )
    except ValueError as val_err:
        return f"⚠️ {str(val_err)}"
    except Exception as e:
        logger.error("Error en cerrar_mes tool: %s", e, exc_info=True)
        return f"❌ Error al ejecutar el cierre contable: {str(e)}"


# ===========================================================================
# 7. BUSCAR / LISTAR CLIENTES
# ===========================================================================

def buscar_cliente(nombre: str) -> str:
    """
    Busca un cliente por nombre (búsqueda parcial) y muestra su ficha completa
    con datos de contacto, preferencias de café y estado de cuenta.

    Args:
        nombre: Nombre o parte del nombre del cliente (ej: 'Jesús', 'María').

    Returns:
        Ficha del cliente con sus datos o mensaje si no se encuentra.
    """
    try:
        clientes = queries.buscar_clientes(nombre)
        if not clientes:
            todos = queries.listar_clientes()
            disponibles = ", ".join([c["nombre"] for c in todos]) or "Ninguno registrado"
            return (
                f"❌ No tengo registros de '{nombre}'.\n"
                f"👥 Clientes disponibles: {disponibles}"
            )

        lineas = [f"👤 **Resultados para '{nombre}':** {len(clientes)} encontrados\n"]
        for c in clientes:
            deuda_info = queries.calcular_deuda_cliente(c["id"])
            deuda_total = deuda_info["total_deuda"]
            deuda_str = f"⚠️ {formato_usd(deuda_total)}" if deuda_total > 0 else "✅ Sin deuda"

            lineas.append(
                f"**{c['nombre']}**\n"
                f"  📞 Tel: {c.get('telefono') or 'N/A'}\n"
                f"  📧 Email: {c.get('email') or 'N/A'}\n"
                f"  📍 Dirección: {c.get('direccion') or 'N/A'}\n"
                f"  💰 Precio habitual: {formato_usd(float(c['precio_habitual_kg'])) + '/kg' if c.get('precio_habitual_kg') else 'Sin definir'}\n"
                f"  💳 Crédito: {'Autorizado — límite ' + formato_usd(float(c['limite_credito'])) if c.get('credito_autorizado') else 'No autorizado'}\n"
                f"  ☕ Preferencias: {c.get('acidez_preferida') or 'N/A'} | {c.get('cuerpo_preferido') or 'N/A'}\n"
                f"  📝 Notas sabor: {c.get('notas_sabor') or 'N/A'}\n"
                f"  💸 Deuda actual: {deuda_str}"
            )
        return "\n\n".join(lineas)

    except Exception as e:
        logger.error("Error en buscar_cliente tool: %s", e, exc_info=True)
        return f"❌ Error al buscar cliente: {str(e)}"


def listar_clientes() -> str:
    """
    Lista todos los clientes activos con su deuda actual calculada en tiempo real.

    Returns:
        Tabla con nombre, contacto y deuda de cada cliente activo.
    """
    try:
        clientes = queries.listar_clientes()
        if not clientes:
            return "👥 No hay clientes registrados aún."

        lineas = [f"👥 **CLIENTES ACTIVOS ({len(clientes)})**\n"]
        total_deuda_global = 0.0
        for c in clientes:
            try:
                deuda_info = queries.calcular_deuda_cliente(c["id"])
                deuda = float(deuda_info.get("total_deuda", 0) or 0)
            except Exception:
                deuda = 0.0
            total_deuda_global += deuda
            deuda_str = f"⚠️ {formato_usd(deuda)}" if deuda > 0 else "✅ Sin deuda"
            lineas.append(
                f"• **{c['nombre']}** | "
                f"Tel: {c.get('telefono') or 'N/A'} | "
                f"Deuda: {deuda_str}"
            )
        lineas.append(f"\n💰 **Total cuentas por cobrar: {formato_usd(total_deuda_global)}**")
        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en listar_clientes tool: %s", e, exc_info=True)
        return f"❌ Error al listar clientes: {str(e)}"


def editar_cliente(
    nombre_busqueda: str,
    nuevo_nombre: str = "",
    telefono: str = "",
    email: str = "",
    direccion: str = "",
    precio_habitual_kg: float = 0.0,
    credito_autorizado: bool = None,
    limite_credito: float = 0.0,
    notas: str = "",
    acidez_preferida: str = "",
    cuerpo_preferido: str = "",
    notas_sabor: str = ""
) -> str:
    """
    Edita los datos de un cliente existente buscándolo por nombre.
    Solo actualiza los campos que se pasen con valor (los vacíos se ignoran).

    Args:
        nombre_busqueda: Nombre del cliente a buscar (parcial).
        nuevo_nombre: Nuevo nombre si se quiere cambiar.
        telefono: Nuevo número de teléfono.
        email: Nuevo email.
        direccion: Nueva dirección.
        precio_habitual_kg: Precio por kg al que suele comprar.
        credito_autorizado: True/False si tiene crédito autorizado.
        limite_credito: Límite de crédito en USD.
        notas: Notas generales.
        acidez_preferida: Preferencia de acidez (Alta/Media/Baja).
        cuerpo_preferido: Cuerpo preferido del café.
        notas_sabor: Perfil de sabor (Frutal, Chocolate, etc.).

    Returns:
        Confirmación de la actualización o error.
    """
    try:
        clientes = queries.buscar_clientes(nombre_busqueda)
        if not clientes:
            return f"❌ No encontré ningún cliente con '{nombre_busqueda}'."
        if len(clientes) > 1:
            nombres = ", ".join([c["nombre"] for c in clientes])
            return f"⚠️ Encontré {len(clientes)} clientes con ese nombre: {nombres}. Por favor sé más específico."

        cliente = clientes[0]
        cliente_id = cliente["id"]

        # Construir payload solo con campos provistos
        update_data: dict = {}
        if nuevo_nombre:
            update_data["nombre"] = nuevo_nombre
        if telefono:
            update_data["telefono"] = telefono
        if email:
            update_data["email"] = email
        if direccion:
            update_data["direccion"] = direccion
        if precio_habitual_kg and precio_habitual_kg > 0:
            update_data["precio_habitual_kg"] = precio_habitual_kg
        if credito_autorizado is not None:
            update_data["credito_autorizado"] = credito_autorizado
        if limite_credito and limite_credito > 0:
            update_data["limite_credito"] = limite_credito
        if notas:
            update_data["notas"] = notas
        if acidez_preferida:
            update_data["acidez_preferida"] = acidez_preferida
        if cuerpo_preferido:
            update_data["cuerpo_preferido"] = cuerpo_preferido
        if notas_sabor:
            update_data["notas_sabor"] = notas_sabor

        if not update_data:
            return "⚠️ No indicaste qué campos actualizar."

        actualizado = queries.actualizar_cliente(cliente_id, ClienteUpdate(**update_data))
        campos_str = ", ".join(update_data.keys())
        return (
            f"✅ **Cliente '{cliente['nombre']}' actualizado**\n"
            f"Campos modificados: {campos_str}"
        )

    except Exception as e:
        logger.error("Error en editar_cliente tool: %s", e, exc_info=True)
        return f"❌ Error al editar el cliente: {str(e)}"


def eliminar_cliente(nombre_busqueda: str) -> str:
    """
    Desactiva un cliente (soft-delete: activo=false). No borra el registro de la base de datos.

    Args:
        nombre_busqueda: Nombre del cliente a desactivar.

    Returns:
        Confirmación de la desactivación.
    """
    try:
        clientes = queries.buscar_clientes(nombre_busqueda)
        if not clientes:
            return f"❌ No encontré ningún cliente con '{nombre_busqueda}'."
        if len(clientes) > 1:
            nombres = ", ".join([c["nombre"] for c in clientes])
            return f"⚠️ Encontré {len(clientes)} clientes: {nombres}. ¿Cuál deseas desactivar?"

        cliente = clientes[0]
        queries.eliminar_cliente(cliente["id"])
        return (
            f"✅ Cliente **'{cliente['nombre']}'** desactivado correctamente.\n"
            f"El registro se mantiene en la base de datos (soft-delete).\n"
            f"Puedes reactivarlo si es necesario."
        )
    except Exception as e:
        logger.error("Error en eliminar_cliente tool: %s", e, exc_info=True)
        return f"❌ Error al desactivar el cliente: {str(e)}"


# ===========================================================================
# 8. CONSULTAR DEUDA DE CLIENTE
# ===========================================================================

def consultar_deuda_cliente(nombre: str) -> str:
    """
    Muestra cuánto debe un cliente específico, con detalle de cada venta pendiente.

    Args:
        nombre: Nombre del cliente a consultar (búsqueda parcial).

    Returns:
        Detalle de deuda total y ventas pendientes.
    """
    try:
        clientes = queries.buscar_clientes(nombre)
        if not clientes:
            return f"❌ No encontré ningún cliente con '{nombre}'."

        cliente = clientes[0]
        deuda_info = queries.calcular_deuda_cliente(cliente["id"])
        total_deuda = deuda_info["total_deuda"]
        ventas_pend = deuda_info["ventas_pendientes"]

        if total_deuda == 0:
            return f"✅ **{cliente['nombre']}** no tiene deudas pendientes."

        lineas = [
            f"💰 **Cuenta de {cliente['nombre']}**",
            f"  Total adeudado: **{formato_usd(total_deuda)}**\n",
            "📋 **Detalle de ventas pendientes:**"
        ]
        for v in ventas_pend:
            lineas.append(
                f"  • `{v['codigo_venta']}` — "
                f"Total: {formato_usd(float(v['total']))} | "
                f"Pagado: {formato_usd(float(v['monto_pagado']))} | "
                f"Pendiente: {formato_usd(float(v['monto_pendiente']))} | "
                f"Estado: {v['estado'].upper()}"
            )
        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en consultar_deuda_cliente tool: %s", e, exc_info=True)
        return f"❌ Error al consultar deuda: {str(e)}"


# ===========================================================================
# 9. REGISTRAR PAGO (COBRO O PAGO)
# ===========================================================================

def registrar_pago(
    tipo: str,
    monto: float,
    nombre_cliente_o_proveedor: str = "",
    codigo_venta: str = "",
    metodo_pago: str = "efectivo",
    notas: str = ""
) -> str:
    """
    Registra un cobro de cliente (tipo='entrada') o un pago a proveedor/gasto (tipo='salida').
    Actualiza automáticamente el estado de la venta o compra correspondiente.

    Args:
        tipo: 'entrada' para cobro de cliente, 'salida' para pago a proveedor o gasto.
        monto: Monto del pago en USD.
        nombre_cliente_o_proveedor: Nombre del cliente (si es cobro) o proveedor (si es pago).
        codigo_venta: Código específico de la venta a abonar (ej: 'VEN-202607-ABCDEF'). Opcional.
        metodo_pago: Método de pago ('efectivo', 'transferencia', 'tarjeta').
        notas: Observaciones del pago.

    Returns:
        Confirmación del pago registrado.
    """
    try:
        db = get_client()
        venta_id = None
        compra_id = None

        if tipo == "entrada":
            # Cobro a cliente — buscar su venta pendiente más antigua
            if codigo_venta:
                venta_resp = db.table("ventas").select("id, cliente_id, total, monto_pendiente, codigo_venta").eq("codigo_venta", codigo_venta).execute()
                if venta_resp.data:
                    venta_id = venta_resp.data[0]["id"]
            elif nombre_cliente_o_proveedor:
                clientes = queries.buscar_clientes(nombre_cliente_o_proveedor)
                if clientes:
                    cliente_id = clientes[0]["id"]
                    ventas_pend = queries.listar_ventas_cliente(cliente_id, solo_pendientes=True)
                    if ventas_pend:
                        # Pagar la venta más antigua primero
                        venta_id = ventas_pend[-1]["id"]

        pago_payload = PagoCreate(
            tipo=tipo,
            venta_id=venta_id,
            compra_id=compra_id,
            monto=monto,
            metodo_pago=metodo_pago,
            notas=notas,
        )
        resultado = queries.registrar_pago(pago_payload)

        tipo_str = "Cobro registrado" if tipo == "entrada" else "Pago registrado"
        return (
            f"✅ **{tipo_str}**\n"
            f"- **Tipo:** {'Entrada (cobro)' if tipo == 'entrada' else 'Salida (pago)'}\n"
            f"- **Monto:** {formato_usd(monto)}\n"
            f"- **Método:** {metodo_pago}\n"
            f"{'- **Aplicado a venta:** ' + (codigo_venta or venta_id or 'N/A') if venta_id else ''}\n"
            f"- **Notas:** {notas or 'Ninguna'}"
        )

    except Exception as e:
        logger.error("Error en registrar_pago tool: %s", e, exc_info=True)
        return f"❌ Error al registrar el pago: {str(e)}"


# ===========================================================================
# 10. LISTAR VENTAS
# ===========================================================================

def listar_ventas(mes: int = 0, anio: int = 0) -> str:
    """
    Lista las ventas registradas. Puede filtrar por mes y año.

    Args:
        mes: Mes a filtrar (1-12). Si es 0, muestra todas.
        anio: Año a filtrar (ej: 2026). Si es 0, muestra todas.

    Returns:
        Lista de ventas con código, cliente, total y estado.
    """
    try:
        mes_f = mes if mes > 0 else None
        anio_f = anio if anio > 0 else None
        ventas = queries.listar_ventas(mes_f, anio_f)

        if not ventas:
            periodo = f" de {nombre_mes(mes)} {anio}" if mes_f and anio_f else ""
            return f"📋 No hay ventas registradas{periodo}."

        periodo_str = f" — {nombre_mes(mes)} {anio}" if mes_f and anio_f else " (todas)"
        lineas = [f"💰 **VENTAS{periodo_str}** ({len(ventas)} registros)\n"]
        total_general = 0.0
        for v in ventas:
            cliente_nombre = v.get("clientes", {}).get("nombre", "Sin cliente") if v.get("clientes") else "Sin cliente"
            total_v = float(v["total"])
            total_general += total_v
            estado_emoji = {"pagada": "✅", "pendiente": "⏳", "parcial": "🔸", "anulada": "❌"}.get(v.get("estado", ""), "")
            lineas.append(
                f"• `{v['codigo_venta']}` | {cliente_nombre} | "
                f"{formato_usd(total_v)} | "
                f"{estado_emoji} {v.get('estado', 'N/A').upper()}"
            )
        lineas.append(f"\n📊 **Total en el período: {formato_usd(total_general)}**")
        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en listar_ventas tool: %s", e, exc_info=True)
        return f"❌ Error al listar ventas: {str(e)}"


# ===========================================================================
# 11. LISTAR PROVEEDORES
# ===========================================================================

def listar_proveedores() -> str:
    """
    Lista todos los proveedores activos registrados en el sistema.

    Returns:
        Lista de proveedores con contacto y país de origen.
    """
    try:
        proveedores = queries.listar_proveedores()
        if not proveedores:
            return "🏭 No hay proveedores registrados."

        lineas = [f"🏭 **PROVEEDORES ACTIVOS ({len(proveedores)})**\n"]
        for p in proveedores:
            lineas.append(
                f"• **{p['nombre']}** | "
                f"Tel: {p.get('telefono') or 'N/A'} | "
                f"País: {p.get('pais_origen') or 'N/A'} | "
                f"Contacto: {p.get('contacto') or 'N/A'}"
            )
        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en listar_proveedores tool: %s", e, exc_info=True)
        return f"❌ Error al listar proveedores: {str(e)}"


# ===========================================================================
# 12. REGISTRAR PROVEEDOR
# ===========================================================================

def registrar_proveedor(
    nombre: str,
    contacto: str = "",
    telefono: str = "",
    email: str = "",
    pais_origen: str = "",
    notas: str = "",
    confirmar: bool = False,
) -> str:
    """
    Registra un nuevo proveedor de café verde en el sistema.

    Args:
        nombre: Nombre del proveedor o finca (Obligatorio).
        contacto: Persona de contacto.
        telefono: Teléfono de contacto.
        email: Correo electrónico.
        pais_origen: País de origen del café.
        notas: Observaciones adicionales.

    Returns:
        Confirmación del registro con el resumen del proveedor creado.
    """
    try:
        db = get_client()

        # Validar si el proveedor ya existe
        existentes = queries.buscar_proveedor(nombre)
        if existentes:
            return f"⚠️ Ya existe un proveedor activo registrado con un nombre similar: **{existentes[0]['nombre']}**."

        if not nombre or not nombre.strip():
            return "❌ No puedo registrar un proveedor sin un nombre real. Dame el nombre del proveedor."

        if not confirmar:
            return (
                f"📝 **Confirmación requerida**\n"
                f"- Nombre: {nombre}\n"
                f"- Contacto: {contacto or 'No proporcionado'}\n"
                f"- Teléfono: {telefono or 'No proporcionado'}\n"
                f"- Email: {email or 'No proporcionado'}\n"
                f"- País: {pais_origen or 'No proporcionado'}\n"
                f"No voy a inventar datos. Responde exactamente 'sí, registrar' para crear este proveedor con los datos que me diste."
            )

        # Crear proveedor (solo campos que existen en la BD)
        payload = {
            "nombre": nombre,
            "activo": True
        }
        if contacto: payload["contacto"] = contacto
        if telefono: payload["telefono"] = telefono
        if email: payload["email"] = email
        if pais_origen: payload["pais_origen"] = pais_origen
        if notas: payload["notas"] = notas

        proveedor_creado = queries.crear_proveedor(payload)

        resumen = (
            f"✅ **Proveedor registrado correctamente**\n"
            f"- **Nombre:** {proveedor_creado['nombre']}\n"
            f"- **Contacto:** {proveedor_creado.get('contacto') or 'N/A'}\n"
            f"- **Teléfono:** {proveedor_creado.get('telefono') or 'N/A'}\n"
            f"- **Email:** {proveedor_creado.get('email') or 'N/A'}\n"
            f"- **País:** {proveedor_creado.get('pais_origen') or 'N/A'}\n"
            f"- **Notas:** {proveedor_creado.get('notas') or 'N/A'}"
        )
        return resumen

    except Exception as e:
        logger.error("Error en registrar_proveedor tool: %s", e, exc_info=True)
        return f"❌ Error técnico al registrar el proveedor: {str(e)}"


# ===========================================================================
# 13. REGISTRAR CLIENTE
# ===========================================================================

def registrar_cliente(
    nombre: str,
    telefono: str = "",
    email: str = "",
    direccion: str = "",
    ruc_cedula: str = "",
    tipo_tostado_preferido: str = "",
    tamano_grano_preferido: str = "",
    presentacion_preferida: str = "",
    acidez_preferida: str = "",
    cuerpo_preferido: str = "",
    notas_sabor: str = "",
    precio_habitual_kg: float = 0.0,
    credito_autorizado: bool = False,
    limite_credito: float = 0.0,
    notas: str = "",
    confirmar: bool = False,
) -> str:
    """
    Crea un nuevo cliente en el sistema con todos sus datos de ficha técnica y preferencias de café.
    Resuelve automáticamente descripciones textuales en UUIDs de catálogos de la base de datos.

    Args:
        nombre: Nombre completo del cliente (Obligatorio).
        telefono: Número telefónico.
        email: Correo electrónico.
        direccion: Dirección física.
        ruc_cedula: Identificación fiscal o cédula.
        tipo_tostado_preferido: Preferencia de tueste ('Ligero', 'Medio', 'Intenso', etc.).
        tamano_grano_preferido: Preferencia de tamaño ('Grande', 'Mediano', 'Pequeño').
        presentacion_preferida: Presentación habitual ('Grano', 'Molido', 'Ambos').
        acidez_preferida: Nivel de acidez (Alta, Media, Baja).
        cuerpo_preferido: Nivel de cuerpo (Ligero, Medio, Intenso).
        notas_sabor: Descripción sensorial ('Chocolate', 'Frutal', etc.).
        precio_habitual_kg: Precio de venta acordado por kg.
        credito_autorizado: Si se le permite comprar a crédito (True/False).
        limite_credito: Límite de crédito en USD.
        notas: Notas de observaciones adicionales.

    Returns:
        Confirmación del registro con el resumen de la ficha del cliente creado.
    """
    try:
        db = get_client()

        # Validar si el cliente ya existe
        existentes = queries.buscar_clientes(nombre)
        if existentes:
            return f"⚠️ Ya existe un cliente activo registrado con un nombre similar: **{existentes[0]['nombre']}**."

        if not nombre or not nombre.strip():
            return "❌ No puedo registrar un cliente sin un nombre real. Dame el nombre completo del cliente."

        if not confirmar:
            return (
                f"📝 **Confirmación requerida**\n"
                f"- Nombre: {nombre}\n"
                f"- Teléfono: {telefono or 'No proporcionado'}\n"
                f"- Email: {email or 'No proporcionado'}\n"
                f"- Dirección: {direccion or 'No proporcionada'}\n"
                f"No voy a inventar datos. Responde exactamente 'sí, registrar' para crear este cliente con los datos que me diste."
            )

        # Bloquear creación si el usuario no aportó datos reales y explícitos
        if not any([telefono, email, direccion, ruc_cedula, tipo_tostado_preferido, tamano_grano_preferido, presentacion_preferida, acidez_preferida, cuerpo_preferido, notas_sabor, precio_habitual_kg > 0, notas]):
            return "❌ No puedo crear un cliente con datos vacíos o inventados. Dame al menos el nombre y, si quieres, alguno de los datos reales adicionales."

        # Inicializar payload de creación
        payload: dict = {
            "nombre": nombre,
            "activo": True
        }
        if telefono: payload["telefono"] = telefono
        if email: payload["email"] = email
        if direccion: payload["direccion"] = direccion
        if ruc_cedula: payload["ruc_cedula"] = ruc_cedula
        if acidez_preferida: payload["acidez_preferida"] = acidez_preferida
        if cuerpo_preferido: payload["cuerpo_preferido"] = cuerpo_preferido
        if notas_sabor: payload["notas_sabor"] = notas_sabor
        if precio_habitual_kg > 0: payload["precio_habitual_kg"] = precio_habitual_kg
        payload["credito_autorizado"] = credito_autorizado
        if limite_credito > 0: payload["limite_credito"] = limite_credito
        if notas: payload["notas"] = notas

        # Resolver catálogos solo si el valor existe realmente en la base de datos.
        # 1. Tipo Tostado
        if tipo_tostado_preferido:
            resp = db.table("tipos_tostado").select("id, nombre").ilike("nombre", f"%{tipo_tostado_preferido}%").execute()
            if resp.data:
                payload["tipo_tostado_preferido_id"] = resp.data[0]["id"]
                tipo_tostado_preferido = resp.data[0]["nombre"]
            else:
                try:
                    uuid.UUID(tipo_tostado_preferido)
                    payload["tipo_tostado_preferido_id"] = tipo_tostado_preferido
                except ValueError:
                    return (
                        f"⚠️ No encontré '{tipo_tostado_preferido}' en el catálogo de tipos de tostado. "
                        "No voy a inventar un valor. Elige uno real o deja este campo vacío."
                    )

        # 2. Tamaño de Grano
        if tamano_grano_preferido:
            resp = db.table("tamanos_grano").select("id, nombre").ilike("nombre", f"%{tamano_grano_preferido}%").execute()
            if resp.data:
                payload["tamano_grano_preferido_id"] = resp.data[0]["id"]
                tamano_grano_preferido = resp.data[0]["nombre"]
            else:
                try:
                    uuid.UUID(tamano_grano_preferido)
                    payload["tamano_grano_preferido_id"] = tamano_grano_preferido
                except ValueError:
                    return (
                        f"⚠️ No encontré '{tamano_grano_preferido}' en el catálogo de tamaños de grano. "
                        "No voy a inventar un valor. Elige uno real o deja este campo vacío."
                    )

        # 3. Tipo Presentación
        if presentacion_preferida:
            resp = db.table("tipos_presentacion").select("id, nombre").ilike("nombre", f"%{presentacion_preferida}%").execute()
            if resp.data:
                payload["presentacion_preferida_id"] = resp.data[0]["id"]
                presentacion_preferida = resp.data[0]["nombre"]
            else:
                try:
                    uuid.UUID(presentacion_preferida)
                    payload["presentacion_preferida_id"] = presentacion_preferida
                except ValueError:
                    return (
                        f"⚠️ No encontré '{presentacion_preferida}' en el catálogo de presentaciones. "
                        "No voy a inventar un valor. Elige uno real o deja este campo vacío."
                    )

        # Crear cliente usando el payload con los UUIDs correctos
        cliente_creado = queries.crear_cliente(ClienteCreate(**payload))

        resumen = (
            f"✅ **Cliente registrado correctamente**\n"
            f"- **Nombre:** {cliente_creado['nombre']}\n"
            f"- **Teléfono:** {cliente_creado.get('telefono') or 'N/A'}\n"
            f"- **Email:** {cliente_creado.get('email') or 'N/A'}\n"
            f"- **Dirección:** {cliente_creado.get('direccion') or 'N/A'}\n"
            f"- **Crédito:** {'Autorizado — Límite ' + formato_usd(float(cliente_creado['limite_credito'])) if cliente_creado.get('credito_autorizado') else 'No autorizado'}\n"
            f"- **Tueste preferido:** {tipo_tostado_preferido or 'N/A'}\n"
            f"- **Tamaño de grano:** {tamano_grano_preferido or 'N/A'}\n"
            f"- **Presentación:** {presentacion_preferida or 'N/A'}\n"
            f"- **Perfil sensorial:** {cliente_creado.get('acidez_preferida') or 'N/A'} (acidez) | {cliente_creado.get('cuerpo_preferido') or 'N/A'} (cuerpo)\n"
            f"- **Notas de sabor:** {cliente_creado.get('notas_sabor') or 'N/A'}"
        )
        return resumen

    except Exception as e:
        logger.error("Error en registrar_cliente: %s", e, exc_info=True)
        return f"❌ Error técnico al registrar el cliente: {str(e)}"

