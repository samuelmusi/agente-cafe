"""
agent/tools.py
Herramientas (tools/functions) que Gemini puede invocar para interactuar
con la base de datos de Supabase de forma interactiva y realizar escrituras reales.
"""

from __future__ import annotations

import logging
from datetime import date
from database import queries
from database.supabase_client import get_client
from database.models import ClienteCreate, VentaCreate, DetalleVentaCreate, CompraCreate, DetalleCompraCreate, GastoCreate, CierreMesCreate
from utils.helpers import formato_usd, nombre_mes

logger = logging.getLogger(__name__)


# ===========================================================================
# 1. HERRAMIENTA: REGISTRAR VENTA
# ===========================================================================

def registrar_venta(
    cliente_nombre: str,
    descripcion_cafe: str,
    cantidad_kg: float,
    precio_kg: float,
    metodo_pago: str = "efectivo",
    notas: str = ""
) -> str:
    """
    Registra una venta de café tostado a un cliente. Descuenta stock del inventario.
    
    Args:
        cliente_nombre: Nombre del cliente (ej: 'Carlos Pérez', 'Jesús'). Si no existe, se creará automáticamente.
        descripcion_cafe: Término de búsqueda para localizar el lote/tipo de café tostado (ej: 'Medio', 'Grande', o 'LOT-2026-001').
        cantidad_kg: Kilogramos de café vendidos.
        precio_kg: Precio acordado por kilogramo.
        metodo_pago: Método de pago ('efectivo', 'transferencia', 'tarjeta', 'crédito').
        notas: Notas u observaciones sobre la venta.
        
    Returns:
        Un mensaje de confirmación o un error detallado si algo falla.
    """
    try:
        db = get_client()
        
        # A. Buscar o crear cliente
        clientes = queries.buscar_clientes(cliente_nombre)
        if not clientes:
            # Crear cliente nuevo
            cliente_payload = ClienteCreate(nombre=cliente_nombre)
            cliente = queries.crear_cliente(cliente_payload)
            msg_cliente = f"✨ Nuevo cliente '{cliente_nombre}' creado."
            cliente_id = cliente["id"]
        else:
            cliente = clientes[0]
            msg_cliente = f"👥 Cliente existente '{cliente['nombre']}' seleccionado."
            cliente_id = cliente["id"]
            
        # B. Buscar cafe_tostado
        todos_productos = queries.listar_productos()
        cafe_tostado_id = None
        cafe_nombre_completo = ""
        
        criterio = descripcion_cafe.lower()
        coincidencias = []
        for p in todos_productos:
            if criterio in p["nombre"].lower() or criterio in p["descripcion"].lower():
                coincidencias.append(p)
                
        if not coincidencias:
            # Si no hay stock creado para ese tipo, listamos los disponibles
            opciones = ", ".join([p["nombre"] for p in todos_productos])
            return (
                f"❌ No se encontró ningún café tostado disponible en inventario que coincida con '{descripcion_cafe}'.\n"
                f"Existencias actuales:\n{opciones or 'No hay stock de café tostado registrado.'}"
            )
            
        # Tomar la coincidencia con mayor stock o la primera
        coincidencia = coincidencias[0]
        cafe_tostado_id = coincidencia["id"]
        cafe_nombre_completo = coincidencia["nombre"]
        
        # C. Validar stock
        if coincidencia["stock"] < cantidad_kg:
            return (
                f"❌ Stock insuficiente de '{cafe_nombre_completo}'.\n"
                f"Disponible: {coincidencia['stock']} kg, Solicitado: {cantidad_kg} kg."
            )
            
        # D. Crear venta
        detalle = DetalleVentaCreate(
            cafe_tostado_id=cafe_tostado_id,
            cantidad_kg=cantidad_kg,
            precio_kg=precio_kg,
            notas=notas
        )
        
        venta_payload = VentaCreate(
            cliente_id=cliente_id,
            detalles=[detalle],
            notas=notas,
            metodo_pago=metodo_pago,
            monto_pagado=0.0 if metodo_pago.lower() == "crédito" else (cantidad_kg * precio_kg)
        )
        
        resultado = queries.crear_venta(venta_payload)
        
        return (
            f"✅ **Venta Registrada Exitosamente**\n"
            f"- **Código:** {resultado['codigo_venta']}\n"
            f"- {msg_cliente}\n"
            f"- **Café:** {cafe_nombre_completo}\n"
            f"- **Cantidad:** {cantidad_kg} kg\n"
            f"- **Precio unitario:** {formato_usd(precio_kg)}/kg\n"
            f"- **Total:** {formato_usd(resultado['total'])}\n"
            f"- **Estado:** {resultado['estado'].upper()}\n"
            f"- **Método Pago:** {metodo_pago}"
        )
        
    except Exception as e:
        logger.error("Error en registrar_venta tool: %s", e, exc_info=True)
        return f"❌ Error al registrar la venta: {str(e)}"


# ===========================================================================
# 2. HERRAMIENTA: REGISTRAR COMPRA (CAFÉ VERDE / MATERIA PRIMA)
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
    notas: str = ""
) -> str:
    """
    Registra una compra de café verde a un proveedor e incrementa el stock de materia prima.
    
    Args:
        proveedor_nombre: Nombre del proveedor (ej: 'Finca Las Flores'). Si no existe, se creará automáticamente.
        etapa: Etapa del café verde ('pergamino' o 'verde').
        calidad: Calidad del café verde ('Especialidad', 'Premium', 'Comercial').
        variedad: Variedad botánica (ej: 'Arábica', 'Robusta', 'Bourbon').
        origen: Origen del café (ej: 'Colombia', 'Ecuador', 'Loja').
        cantidad_kg: Kilogramos comprados.
        precio_kg: Costo por kilogramo.
        metodo_pago: Método de pago ('efectivo', 'transferencia', etc.).
        notas: Notas u observaciones de la compra.
        
    Returns:
        Mensaje de éxito o error detallado.
    """
    try:
        db = get_client()
        etapa_normalizada = etapa.lower().strip()
        if etapa_normalizada not in ["pergamino", "verde"]:
            etapa_normalizada = "verde"
            
        # A. Buscar o crear proveedor
        prov_resp = db.table("proveedores").select("*").ilike("nombre", f"%{proveedor_nombre}%").execute()
        if not prov_resp.data:
            # Crear proveedor
            prov_payload = {
                "id": str(uuid.uuid4()),
                "nombre": proveedor_nombre,
                "activo": True
            }
            new_prov = db.table("proveedores").insert(prov_payload).execute()
            proveedor_id = new_prov.data[0]["id"]
            msg_prov = f"✨ Nuevo proveedor '{proveedor_nombre}' creado."
        else:
            proveedor_id = prov_resp.data[0]["id"]
            msg_prov = f"👥 Proveedor '{prov_resp.data[0]['nombre']}' seleccionado."
            
        # B. Buscar o crear café verde (materia prima)
        cv_resp = (
            db.table("cafe_verde")
            .select("*")
            .eq("proveedor_id", proveedor_id)
            .eq("etapa", etapa_normalizada)
            .eq("calidad", calidad)
            .eq("variedad", variedad)
            .execute()
        )
        
        if not cv_resp.data:
            # Crear lote de café verde
            cv_id = str(uuid.uuid4())
            cv_payload = {
                "id": cv_id,
                "proveedor_id": proveedor_id,
                "etapa": etapa_normalizada,
                "calidad": calidad,
                "variedad": variedad,
                "origen": origen,
                "cantidad_kg": 0.0,  # Se incrementará con la compra
                "cantidad_disponible_kg": 0.0,
                "precio_kg": precio_kg,
                "notas": notas
            }
            db.table("cafe_verde").insert(cv_payload).execute()
            msg_cv = f"☕ Lote de Café Verde ({variedad} - {calidad}) inicializado en inventario."
        else:
            cv_id = cv_resp.data[0]["id"]
            msg_cv = f"☕ Lote de Café Verde existente ({variedad} - {calidad}) seleccionado."
            
        # C. Registrar compra
        detalle = DetalleCompraCreate(
            cafe_verde_id=cv_id,
            cantidad_kg=cantidad_kg,
            precio_kg=precio_kg,
            notas=notas
        )
        
        compra_payload = CompraCreate(
            proveedor_id=proveedor_id,
            detalles=[detalle],
            notas=notas,
            metodo_pago=metodo_pago,
            monto_pagado=cantidad_kg * precio_kg
        )
        
        resultado = queries.crear_compra(compra_payload)
        
        return (
            f"✅ **Compra de Café Verde Registrada**\n"
            f"- **Código:** {resultado['codigo_compra']}\n"
            f"- {msg_prov}\n"
            f"- {msg_cv}\n"
            f"- **Variedad:** {variedad} ({etapa_normalizada})\n"
            f"- **Cantidad:** {cantidad_kg} kg\n"
            f"- **Costo:** {formato_usd(precio_kg)}/kg\n"
            f"- **Total Compra:** {formato_usd(resultado['total'])}\n"
            f"- **Stock Actualizado:** Lote de café verde incrementado en +{cantidad_kg} kg"
        )
        
    except Exception as e:
        logger.error("Error en registrar_compra tool: %s", e, exc_info=True)
        return f"❌ Error al registrar la compra: {str(e)}"


# ===========================================================================
# 3. HERRAMIENTA: REGISTRAR GASTO
# ===========================================================================

def registrar_gasto(
    monto: float,
    descripcion: str,
    categoria_nombre: str,
    es_recurrente: bool = False,
    frecuencia: str = "mensual",
    notas: str = ""
) -> str:
    """
    Registra un gasto operativo en la base de datos (luz, agua, empaque, etc.).
    
    Args:
        monto: Importe monetario del gasto.
        descripcion: Concepto del gasto (ej: 'Bolsas trilaminadas para café 250g').
        categoria_nombre: Nombre de la categoría (ej: 'Empaque', 'Servicios', 'Alquiler', 'Otros').
        es_recurrente: True si es un gasto fijo recurrente, False si es ocasional/variable.
        frecuencia: Si es recurrente, la periodicidad ('mensual', 'semanal', etc.).
        notas: Comentarios adicionales.
        
    Returns:
        Mensaje de éxito o error.
    """
    try:
        db = get_client()
        
        # A. Buscar categoría
        cat_resp = db.table("categorias_gasto").select("*").ilike("nombre", f"%{categoria_nombre}%").execute()
        if not cat_resp.data:
            # Crear categoría por defecto si no existe bajo el tipo "Variable"
            tipo_resp = db.table("tipos_gasto").select("id").eq("nombre", "Variable").execute()
            tipo_id = tipo_resp.data[0]["id"] if tipo_resp.data else None
            
            cat_payload = {
                "id": str(uuid.uuid4()),
                "nombre": categoria_nombre,
                "tipo_gasto_id": tipo_id,
                "descripcion": "Categoría creada automáticamente por el agente."
            }
            new_cat = db.table("categorias_gasto").insert(cat_payload).execute()
            categoria_id = new_cat.data[0]["id"]
            msg_cat = f"✨ Categoría '{categoria_nombre}' creada automáticamente."
        else:
            categoria_id = cat_resp.data[0]["id"]
            categoria_nombre_completo = cat_resp.data[0]["nombre"]
            msg_cat = f"📂 Categoría '{categoria_nombre_completo}' seleccionada."
            
        # B. Registrar gasto
        payload = GastoCreate(
            categoria_id=categoria_id,
            descripcion=descripcion,
            monto=monto,
            es_recurrente=es_recurrente,
            frecuencia=frecuencia if es_recurrente else None,
            notas=notas
        )
        
        resultado = queries.crear_gasto(payload)
        
        return (
            f"✅ **Gasto Operativo Registrado**\n"
            f"- **Descripción:** {descripcion}\n"
            f"- **Importe:** {formato_usd(monto)}\n"
            f"- {msg_cat}\n"
            f"- **Recurrente:** {'Sí' if es_recurrente else 'No'}"
        )
        
    except Exception as e:
        logger.error("Error en registrar_gasto tool: %s", e, exc_info=True)
        return f"❌ Error al registrar el gasto: {str(e)}"


# ===========================================================================
# 4. HERRAMIENTA: CONSULTAR INVENTARIO
# ===========================================================================

def consultar_inventario() -> str:
    """
    Consulta y devuelve un reporte detallado del stock actual de café tostado y café verde.
    """
    try:
        productos = queries.listar_productos()
        cafe_verde = queries.listar_cafe_verde()
        
        lineas = []
        lineas.append("📦 **INVENTARIO ACTUAL EN SISTEMA**")
        lineas.append("")
        lineas.append("☕ **Café Tostado (Listo para la Venta):**")
        if productos:
            for p in productos:
                lineas.append(f"  • **{p['nombre']}**: {p['stock']} kg | Costo: {formato_usd(p['precio_costo'])}/kg | Precio Venta Est.: {formato_usd(p['precio_venta'])}/kg")
        else:
            lineas.append("  *No hay café tostado disponible en stock.*")
            
        lineas.append("")
        lineas.append("🌱 **Café Verde (Materia Prima disponible):**")
        if cafe_verde:
            for cv in cafe_verde:
                prov_nombre = cv.get("proveedores", {}).get("nombre", "Desconocido") if cv.get("proveedores") else "Desconocido"
                lineas.append(f"  • **{cv['variedad']}** ({cv['calidad']} - {cv['etapa']}): {cv['cantidad_disponible_kg']} kg | Prov: {prov_nombre} | Compra: {formato_usd(cv['precio_kg'])}/kg")
        else:
            lineas.append("  *No hay café verde disponible en inventario.*")
            
        return "\n".join(lineas)
    except Exception as e:
        logger.error("Error en consultar_inventario tool: %s", e, exc_info=True)
        return f"❌ Error al consultar el inventario: {str(e)}"


# ===========================================================================
# 5. HERRAMIENTA: CONSULTAR REPORTE CONTABLE
# ===========================================================================

def consultar_reporte(mes: int, anio: int) -> str:
    """
    Genera un reporte consolidado de ingresos por ventas, compras de café verde y gastos del mes.
    """
    try:
        rep = queries.obtener_reporte(mes, anio)
        return (
            f"📊 **Reporte Contable de {nombre_mes(mes)} {anio}**\n\n"
            f"- **Ingresos por Ventas:** {formato_usd(rep['ingresos'])} ({rep['num_ventas']} ventas)\n"
            f"- **Compras (Inversión café verde):** {formato_usd(rep['total_compras'])} ({rep['num_compras']} compras)\n"
            f"- **Gastos Operativos:** {formato_usd(rep['total_gastos'])} ({rep['num_gastos']} gastos)\n"
            f"- **Egresos Totales:** {formato_usd(rep['egresos'])}\n"
            f"📈 **Utilidad Neta Estimada:** {formato_usd(rep['utilidad'])}"
        )
    except Exception as e:
        logger.error("Error en consultar_reporte tool: %s", e, exc_info=True)
        return f"❌ Error al generar reporte: {str(e)}"


# ===========================================================================
# 6. HERRAMIENTA: CERRAR MES CONTABLE
# ===========================================================================

def cerrar_mes(mes: int, anio: int) -> str:
    """
    Realiza el cierre contable definitivo del mes y año indicados en la base de datos.
    """
    try:
        payload = CierreMesCreate(mes=mes, anio=anio)
        cierre = queries.crear_cierre_mes(payload)
        
        return (
            f"🔒 **Cierre de Período Contable Ejecutado**\n\n"
            f"El mes de **{nombre_mes(mes)} {anio}** ha sido cerrado correctamente.\n"
            f"- **Ingresos:** {formato_usd(cierre['total_ventas'])}\n"
            f"- **Compras:** {formato_usd(cierre['total_compras'])}\n"
            f"- **Gastos:** {formato_usd(cierre['total_gastos'])}\n"
            f"📈 **Ganancia Neta:** {formato_usd(cierre['ganancia_neta'])}"
        )
    except ValueError as val_err:
        return f"⚠️ {str(val_err)}"
    except Exception as e:
        logger.error("Error en cerrar_mes tool: %s", e, exc_info=True)
        return f"❌ Error al ejecutar el cierre contable: {str(e)}"
