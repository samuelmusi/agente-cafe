"""
agent/tools.py v4.0
Herramientas (tools/functions) que el agente puede invocar para interactuar
con la base de datos de forma autónoma.

ARQUITECTURA EVENT-SOURCING PURO:
- El agente SOLO hace INSERT en eventos_negocio
- PostgreSQL triggers procesan todo automáticamente
- El agente NUNCA escribe directamente en otras tablas
- Respuestas en lenguaje de negocio, NO técnico

7 herramientas disponibles:
1. registrar_evento     - Inserta evento en eventos_negocio
2. consultar_inventario - Lee inventario_snapshot
3. consultar_entidades  - Lee entidades (clientes/proveedores)
4. eliminar_entidad     - Elimina cliente o proveedor (marca como inactivo)
5. editar_entidad       - Edita datos de cliente o proveedor
6. consultar_historial  - Lee eventos_negocio de una sesión
7. consultar_resumen_hoy - Resumen de eventos de hoy
"""

from __future__ import annotations

import logging
from typing import Optional

from agent.parser import parsear_mensaje, es_nombre_plausible, normalizar_tipo_tostado
from agent.intent_helpers import extraer_nombre_propio
from database import queries
from database.models import EventoNegocioCreate
from database.supabase_client import get_client, init_supabase
from utils.helpers import asegurar_uuid

logger = logging.getLogger(__name__)


def _mensaje_error(operacion: str, exc: Exception) -> str:
    """Devuelve un mensaje genérico al usuario (sin detalles técnicos internos).
    En modo debug sí se incluye el detalle para facilitar el desarrollo."""
    from config.settings import settings
    if settings.debug:
        return f"❌ Error al {operacion}: {exc}"
    logger.error("Error al %s: %s", operacion, exc, exc_info=True)
    return (
        f"❌ Ocurrió un problema al {operacion}. "
        "Intenta de nuevo en unos segundos."
    )


_CAMPOS_REQUERIDOS_ENTIDAD = ("telefono", "direccion")


def datos_entidad_faltantes(payload: dict) -> list[str]:
    """Devuelve los campos obligatorios que faltan en el payload de una entidad."""
    faltan = []
    for campo in _CAMPOS_REQUERIDOS_ENTIDAD:
        valor = (payload.get(campo) or "").strip()
        if not valor:
            faltan.append(campo)
    return faltan


def mensaje_datos_entidad_requeridos(tipo_nombre: str, nombre: str, faltan: list[str]) -> str:
    """Mensaje que muestra qué datos obligatorios faltan y los opcionales."""
    lineas = [f"👥 Para registrar a **{nombre}** como {tipo_nombre} necesito:\n"]
    if "telefono" in faltan:
        lineas.append("  - 📞 **Teléfono** (obligatorio, ej: 04127197123)")
    if "direccion" in faltan:
        lineas.append("  - 📍 **Dirección** (obligatoria, ej: Maracay)")
    if tipo_nombre == "cliente":
        lineas.append("")
        lineas.append(
            "Opcionales: ☕ tipo de tostado preferido (claro / medio / intenso), "
            "🌱 acidez, ✍️ nota de sabor."
        )
    return "\n".join(lineas)


def mensaje_registro_entidad_completo(tipo_nombre: str) -> str:
    """Mensaje que pide TODOS los datos para registrar una entidad (sin nombre aún)."""
    lineas = [f"👥 Para registrar un {tipo_nombre} necesito:\n"]
    lineas.append("  - **Nombre**")
    lineas.append("  - 📞 **Teléfono** (obligatorio, ej: 04127197123)")
    lineas.append("  - 📍 **Dirección** (obligatoria, ej: Maracay)")
    if tipo_nombre == "cliente":
        lineas.append("")
        lineas.append(
            "Opcionales: ☕ tipo de tostado preferido (claro / medio / intenso), "
            "🌱 acidez, ✍️ nota de sabor."
        )
    lineas.append("")
    lineas.append(f"Empieza con el nombre (ej: 'Registra a Samuel como {tipo_nombre}').")
    return "\n".join(lineas)


# ===========================================================================
# 1. REGISTRAR EVENTO (ÚNICA HERRAMIENTA DE ESCRITURA)
# ===========================================================================

def registrar_evento(
    tipo_evento: str,
    payload_json: dict,
    mensaje_usuario: str = "",
    session_id: Optional[str] = None,
) -> str:
    """
    Registra un evento en eventos_negocio.
    El trigger de PostgreSQL procesa el evento automáticamente.
    
    Args:
        tipo_evento: Tipo de evento (venta, compra, gasto, tostado, pago, etc.)
        payload_json: Datos estructurados del evento
        mensaje_usuario: Mensaje original del usuario (para auditoría)
        session_id: ID de sesión para agrupar eventos
        
    Returns:
        Respuesta en lenguaje natural para el usuario
        
    Raises:
        Exception: Si falla el INSERT en eventos_negocio (falla ruidosa)
    """
    try:
        # Validar tipo_evento
        tipos_validos = {
            'venta', 'compra', 'gasto', 'tostado', 'pago',
            'cliente_nuevo', 'proveedor_nuevo', 'merma',
            'ajuste_inventario', 'consulta'
        }
        if tipo_evento not in tipos_validos:
            return f"❌ Tipo de evento no válido: '{tipo_evento}'. Válidos: {', '.join(sorted(tipos_validos))}"

        # BUG 10 FIX: Si payload está vacío, usar parser local para extraer datos
        if not payload_json or not isinstance(payload_json, dict) or len(payload_json) == 0:
            logger.warning("Payload vacío para %s, usando parser local: %s", tipo_evento, mensaje_usuario)
            entidades = parsear_mensaje(mensaje_usuario)
            payload_json = _construir_payload_desde_parser(tipo_evento, entidades, mensaje_usuario)

        # Validar payload después del parser
        if not payload_json or not isinstance(payload_json, dict) or len(payload_json) == 0:
            return "❌ El payload no puede estar vacío. Proporciona los datos del evento."

        # "intenso" = "oscuro" (mismo tipo de tostado).
        if isinstance(payload_json, dict) and payload_json.get("tipo_tostado"):
            payload_json["tipo_tostado"] = normalizar_tipo_tostado(payload_json["tipo_tostado"])

        # BUG 23 FIX: Validar que el cliente existe antes de vender
        if tipo_evento == "venta":
            cliente = (payload_json.get("cliente") or "").strip()
            if not cliente or cliente in ("Cliente desconocido", "Cliente"):
                return (
                    "👥 ¿A quién le vendiste? El cliente tiene que estar registrado antes "
                    "(ej: 'Vendí 50kg a Jesús'). Si no está, regístralo primero."
                )
            clientes = queries.listar_entidades(tipo="cliente", activo=True)
            cliente_existe = any(
                cliente.lower() in c.get("nombre", "").lower()
                for c in clientes
            )
            if not cliente_existe:
                return f"❌ El cliente **{cliente}** no está registrado. Primero regístralo como cliente antes de venderle."

        # BUG 35 FIX: Validar que el proveedor existe antes de comprar
        if tipo_evento == "compra":
            proveedor = (payload_json.get("proveedor") or "").strip()
            if not proveedor or proveedor in ("Proveedor desconocido", "Proveedor"):
                return (
                    "🏭 ¿De qué proveedor es la compra? El proveedor tiene que estar registrado "
                    "antes (ej: 'Compré 100kg a Finca Colombia')."
                )
            proveedores = queries.listar_entidades(tipo="proveedor", activo=True)
            proveedor_existe = any(
                proveedor.lower() in p.get("nombre", "").lower()
                for p in proveedores
            )
            if not proveedor_existe:
                return f"❌ El proveedor **{proveedor}** no está registrado. Primero regístralo como proveedor antes de comprarle."

            # CRÍTICO (lotes): el café verde SIEMPRE se identifica por lote.
            # Si el usuario no lo dijo, pedirlo en vez de inventar "Desconocido".
            lote = payload_json.get("lote") or payload_json.get("nombre") or ""
            if not str(lote).strip():
                return (
                    "🌱 Para registrar la compra de café verde necesito el **lote** "
                    "(ej: 'lote 1', 'lote 2'). Si quieres, también puedes darle un nombre al café "
                    "(ej: 'lote 2 amanecer'). ¿En qué lote lo registro?"
                )

        # Validar que clientes/proveedores nuevos tengan nombre real.
        # Anti-alucinación: rechazar verbos/relleno ("Registra", "que necesitas", "crear"...).
        if tipo_evento in ("cliente_nuevo", "proveedor_nuevo"):
            tipo_nombre = "cliente" if tipo_evento == "cliente_nuevo" else "proveedor"
            nombre = (payload_json.get("nombre") or "").strip()
            if not es_nombre_plausible(nombre):
                return mensaje_registro_entidad_completo(tipo_nombre)
            # Nombre + teléfono + dirección son OBLIGATORIOS. Si falta alguno,
            # NO registrar: mostrar qué datos hace falta dar.
            faltan = datos_entidad_faltantes(payload_json)
            if faltan:
                return mensaje_datos_entidad_requeridos(tipo_nombre, nombre, faltan)

        # BUG 25 FIX: Validar stock disponible antes de vender.
        # El café tostado se identifica por tipo (claro/medio/oscuro/intenso):
        # validar contra el stock del MISMO tipo que se vende.
        if tipo_evento == "venta":
            cantidad_kg = payload_json.get("cantidad_kg", 0)
            if cantidad_kg and cantidad_kg > 0:
                inventario = queries.obtener_inventario()
                tostado = [p for p in inventario if p.get("tipo_producto") == "tostado"]
                if tostado:
                    tipo = (payload_json.get("tipo_tostado") or "").strip()
                    if tipo:
                        del_tipo = [
                            p for p in tostado
                            if (p.get("tipo_tostado") or "").lower() == tipo.lower()
                        ]
                        total_tipo = sum(
                            p.get("cantidad_disponible_kg", 0) or p.get("cantidad_kg", 0)
                            for p in del_tipo
                        )
                        if cantidad_kg > total_tipo:
                            resumen = ", ".join(
                                f"{p.get('tipo_tostado') or '?'} "
                                f"({int(p.get('cantidad_disponible_kg', 0) or p.get('cantidad_kg', 0))}kg)"
                                for p in tostado
                            ) or "nada"
                            return (
                                f"❌ No hay suficiente stock de café tostado **{tipo}** para vender "
                                f"{cantidad_kg}kg. Disponible ahora: {resumen}."
                            )
                    else:
                        total_disponible = sum(
                            p.get("cantidad_disponible_kg", 0) or p.get("cantidad_kg", 0)
                            for p in tostado
                        )
                        if cantidad_kg > total_disponible:
                            return f"❌ Stock insuficiente. Solo tienes {total_disponible}kg de café tostado disponible, pero quieres vender {cantidad_kg}kg."

        # Asegurar inicialización de Supabase
        try:
            db = get_client()
        except RuntimeError:
            init_supabase()
            db = get_client()

        # Crear evento usando queries.py
        evento_data = EventoNegocioCreate(
            tipo_evento=tipo_evento,
            payload_json=payload_json,
            mensaje_original_usuario=mensaje_usuario,
            session_id=asegurar_uuid(session_id) if session_id else None,
        )
        
        resultado = queries.insertar_evento(evento_data)
        
        if not resultado:
            return "❌ No se pudo registrar el evento en la base de datos."

        # Verificar que el trigger de PostgreSQL procesó el evento correctamente.
        # El trigger es AFTER INSERT (síncrono), así que aquí ya hay estado real.
        # Esto evita el "éxito falso": si el trigger falló, se avisa al usuario.
        if tipo_evento in ("compra", "venta", "tostado", "merma", "ajuste_inventario"):
            evento = queries.obtener_evento(resultado.get("id", ""))
            if evento and evento.get("estado_procesamiento") == "error":
                error_msg = (evento.get("error_procesamiento") or "").strip()
                logger.error("Evento %s procesado con error: %s", resultado.get("id"), error_msg)
                if error_msg:
                    return f"❌ {error_msg}"

        logger.info("Evento registrado exitosamente: %s - %s", resultado.get("id"), tipo_evento)
        
        return _respuesta_registro(tipo_evento, payload_json)
        
    except Exception as e:
        logger.error("Error en registrar_evento: %s", e, exc_info=True)
        return _mensaje_error("registrar el evento", e)




def _construir_payload_desde_parser(tipo_evento: str, entidades, mensaje_usuario: str) -> dict:
    """Construye payload_json desde entidades extraídas por el parser local."""
    payload = {}

    if tipo_evento == "venta":
        payload = {
            "cliente": entidades.nombre_cliente or "Cliente desconocido",
            "producto": "Café Tostado",
            "cantidad_kg": entidades.cantidad or 0,
            "precio_kg": entidades.precio or 0,
            "metodo_pago": "efectivo",
        }
        # El tipo de tostado solo se incluye si el usuario lo mencionó.
        if entidades.tipo_tostado:
            payload["tipo_tostado"] = entidades.tipo_tostado
    elif tipo_evento == "compra":
        # Anti-alucinación: NO hardcodear variedad/origen. El LLM debe pedirlos al usuario.
        payload = {
            "proveedor": entidades.nombre_proveedor or "Proveedor desconocido",
            "producto": "Café Verde",
            "etapa": "verde",
            "calidad": "AA",
            "cantidad_kg": entidades.cantidad or 0,
            "precio_kg": entidades.precio or 0,
            # LOTE: obligatorio. El café verde se identifica por lote.
            "lote": entidades.lote or entidades.nombre_cafe or "",
            # variedad y origen se omiten si el usuario no los mencionó
        }
        if entidades.nombre_cafe:
            payload["nombre"] = entidades.nombre_cafe
        if entidades.variedad:
            payload["variedad"] = entidades.variedad
        if entidades.origen:
            payload["origen"] = entidades.origen
    elif tipo_evento == "tostado":
        cantidad = entidades.cantidad or 0
        # Anti-alucinación: NO hardcodear tipo_tostado/origen/variedad.
        payload = {
            "cantidad_usada_kg": cantidad,
            "cantidad_resultante_kg": cantidad,
            "tiempo_minutos": 15,
            # tipo_tostado, origen y variedad se omiten si el usuario no los mencionó
        }
        if entidades.tipo_tostado:
            payload["tipo_tostado"] = entidades.tipo_tostado
        if entidades.lote:
            payload["lote"] = entidades.lote
        if entidades.origen:
            payload["origen"] = entidades.origen
        if entidades.variedad:
            payload["variedad"] = entidades.variedad
    elif tipo_evento == "gasto":
        payload = {
            "monto": entidades.precio or 0,
            "categoria": "General",
            "descripcion": mensaje_usuario
        }
    elif tipo_evento == "cliente_nuevo":
        nombre = entidades.nombre_cliente or extraer_nombre_propio(mensaje_usuario)
        if not es_nombre_plausible(nombre):
            return {}
        payload = {
            "nombre": nombre,
            "telefono": entidades.telefono or "",
            "direccion": entidades.direccion or "",
        }
        # Preferencias opcionales del cliente.
        if entidades.tipo_tostado:
            payload["tipo_tostado"] = entidades.tipo_tostado
        if entidades.acidez:
            payload["acidez"] = entidades.acidez
        if entidades.notas_sabor:
            payload["notas_sabor"] = entidades.notas_sabor
    elif tipo_evento == "proveedor_nuevo":
        nombre = entidades.nombre_proveedor or extraer_nombre_propio(mensaje_usuario)
        if not es_nombre_plausible(nombre):
            return {}
        payload = {
            "nombre": nombre,
            "telefono": entidades.telefono or "",
            "direccion": entidades.direccion or "",
        }

    logger.info("Payload construido desde parser: %s", payload)
    return payload


def _respuesta_registro(tipo_evento: str, payload: dict) -> str:
    """Genera una respuesta amigable después de registrar un evento."""
    if tipo_evento == "cliente_nuevo":
        nombre = payload.get("nombre", "el cliente")
        return f"✅ Listo, ya tenemos a **{nombre}** como cliente. ¿Algo más?"
    if tipo_evento == "proveedor_nuevo":
        nombre = payload.get("nombre", "el proveedor")
        return f"✅ Listo, ya tenemos a **{nombre}** como proveedor. ¿Algo más?"
    if tipo_evento == "venta":
        cliente = payload.get("cliente", payload.get("nombre", "el cliente"))
        kg = payload.get("cantidad_kg", "?")
        precio = payload.get("precio_kg", "?")
        total = kg * precio if isinstance(kg, (int, float)) and isinstance(precio, (int, float)) else "?"
        return f"✅ Venta registrada para **{cliente}** — {kg}kg a ${precio}/kg. Total: ${total}. ¿Algo más?"
    if tipo_evento == "compra":
        proveedor = payload.get("proveedor", payload.get("nombre", "el proveedor"))
        kg = payload.get("cantidad_kg", "?")
        precio = payload.get("precio_kg", "?")
        total = kg * precio if isinstance(kg, (int, float)) and isinstance(precio, (int, float)) else "?"
        lote = payload.get("lote") or ""
        base = f"✅ Compra registrada con **{proveedor}** — {kg}kg a ${precio}/kg. Total: ${total}."
        # Confirmar el conteo real del lote (café verde que queda disponible).
        if lote:
            try:
                verde = [
                    p for p in queries.obtener_inventario("verde")
                    if str(p.get("lote") or "").strip() == str(lote).strip()
                ]
                if verde:
                    disp = verde[0].get("cantidad_disponible_kg", 0) or 0
                    base += f" Lote **{lote}** tiene {disp}kg disponibles."
            except Exception:
                pass
        return f"{base} ¿Algo más?"
    if tipo_evento == "gasto":
        desc = payload.get("descripcion", "gasto")
        monto = payload.get("monto", "?")
        return f"✅ Gasto registrado: **{desc}** por ${monto}. ¿Algo más?"
    if tipo_evento == "pago":
        nombre = payload.get("nombre", "")
        monto = payload.get("monto", "?")
        tipo = payload.get("tipo", "")
        if tipo == "entrada":
            return f"✅ Cobro registrado: ${monto} recibido de **{nombre}**. ¿Algo más?"
        return f"✅ Pago registrado: ${monto} a **{nombre}**. ¿Algo más?"
    if tipo_evento == "tostado":
        kg_usados = payload.get("cantidad_usada_kg", "?")
        kg_resultado = payload.get("cantidad_resultante_kg", "?")
        tipo_t = payload.get("tipo_tostado", "")
        lote = payload.get("lote") or ""
        base = f"✅ Tostado registrado: {kg_usados}kg verde → {kg_resultado}kg tostado {tipo_t}."
        if lote:
            try:
                verde = [
                    p for p in queries.obtener_inventario("verde")
                    if str(p.get("lote") or "").strip() == str(lote).strip()
                ]
                if verde:
                    disp = verde[0].get("cantidad_disponible_kg", 0) or 0
                    base += f" Quedan **{disp}kg** de café verde en el lote {lote}."
            except Exception:
                pass
        return f"{base} ¿Algo más?"
    if tipo_evento == "merma":
        kg = payload.get("cantidad_kg", "?")
        return f"✅ Merma registrada: {kg}kg. ¿Algo más?"
    if tipo_evento == "ajuste_inventario":
        return f"✅ Ajuste de inventario registrado. ¿Algo más?"
    
    return f"✅ Evento registrado correctamente. ¿Algo más?"


# ===========================================================================
# 2. CONSULTAR INVENTARIO (inventario_snapshot)
# ===========================================================================

def consultar_inventario() -> str:
    """
    Consulta el inventario actual desde inventario_snapshot.
    Incluye productos con stock 0 (agotados).
    Respuesta en lenguaje natural.
    """
    try:
        data = queries.obtener_inventario()
        
        if not data:
            return "📦 **Inventario vacío**. No hay café registrado todavía."
        
        return _formatear_inventario(data)
        
    except Exception as e:
        logger.error("Error en consultar_inventario: %s", e, exc_info=True)
        return _mensaje_error("consultar el inventario", e)


def eliminar_entidad(tipo: str, nombre: str) -> str:
    """
    Elimina (marca como inactivo) un cliente o proveedor.
    Usa un evento de ajuste para mantener la integridad del event-sourcing.
    """
    try:
        # Buscar la entidad primero - coincidencia exacta o muy cercana
        entidades = queries.listar_entidades(tipo=tipo, activo=True)
        encontrada = None

        # Primero buscar coincidencia exacta (case-insensitive)
        for ent in entidades:
            if nombre.lower().strip() == ent.get("nombre", "").lower().strip():
                encontrada = ent
                break

        # Si no hay coincidencia exacta, buscar coincidencia parcial
        if not encontrada:
            for ent in entidades:
                if nombre.lower() in ent.get("nombre", "").lower():
                    encontrada = ent
                    break

        if not encontrada:
            return f"❌ No encontré {tipo}s con el nombre **{nombre}**. No está registrado. ¿Quieres registrarlo como nuevo?"

        # Crear evento de ajuste para marcar como inactivo
        evento_data = EventoNegocioCreate(
            tipo_evento="ajuste_inventario",
            payload_json={
                "accion": "eliminar_entidad",
                "tipo_entidad": tipo,
                "entidad_id": encontrada["id"],
                "nombre": encontrada["nombre"]
            },
            mensaje_original_usuario=f"Eliminar {tipo}: {nombre}",
            session_id=None,
        )

        queries.insertar_evento(evento_data)

        # Marcar como inactivo directamente (workaround mientras triggers no funcionan)
        try:
            from database.supabase_client import get_client
            db = get_client()
            resultado = db.table("entidades").update({"activo": False}).eq("id", encontrada["id"]).execute()
            logger.info("Update Supabase resultado: %s", resultado)
        except Exception as e:
            logger.error("Error al marcar activo=False en Supabase: %s", e, exc_info=True)
            return f"❌ Error al actualizar la base de datos: {str(e)}"

        logger.info("Entidad eliminada: %s - %s", tipo, encontrada["nombre"])
        return f"✅ {tipo.capitalize()} **{encontrada['nombre']}** eliminado correctamente. ¿Algo más?"

    except Exception as e:
        logger.error("Error en eliminar_entidad: %s", e, exc_info=True)
        return _mensaje_error(f"eliminar el {tipo}", e)


def editar_entidad(tipo: str, nombre: str, telefono: Optional[str] = None, direccion: Optional[str] = None, nombre_nuevo: Optional[str] = None) -> str:
    """
    Edita datos de un cliente o proveedor.
    Usa un evento de ajuste para mantener la integridad del event-sourcing.
    """
    try:
        # Buscar la entidad primero - coincidencia exacta o muy cercana
        entidades = queries.listar_entidades(tipo=tipo, activo=True)
        encontrada = None

        # Primero buscar coincidencia exacta (case-insensitive)
        for ent in entidades:
            if nombre.lower().strip() == ent.get("nombre", "").lower().strip():
                encontrada = ent
                break

        # Si no hay coincidencia exacta, buscar coincidencia parcial
        if not encontrada:
            for ent in entidades:
                if nombre.lower() in ent.get("nombre", "").lower():
                    encontrada = ent
                    break

        if not encontrada:
            return f"❌ No encontré {tipo}s con el nombre **{nombre}**. No está registrado. ¿Quieres registrarlo como nuevo?"

        # Construir campos a actualizar
        campos_actualizar = {}
        if nombre_nuevo and es_nombre_plausible(nombre_nuevo):
            campos_actualizar["nombre"] = nombre_nuevo
        if telefono:
            campos_actualizar["telefono"] = telefono
        if direccion:
            campos_actualizar["direccion"] = direccion

        if not campos_actualizar:
            return f"❌ No proporcionaste datos para actualizar. Por favor indica al menos uno: nombre, teléfono o dirección."

        # Crear evento de ajuste para registrar el cambio
        evento_data = EventoNegocioCreate(
            tipo_evento="ajuste_inventario",
            payload_json={
                "accion": "editar_entidad",
                "tipo_entidad": tipo,
                "entidad_id": encontrada["id"],
                "nombre": encontrada["nombre"],
                "campos_actualizados": campos_actualizar
            },
            mensaje_original_usuario=f"Editar {tipo}: {nombre}",
            session_id=None,
        )

        queries.insertar_evento(evento_data)

        # Actualizar directamente (workaround mientras triggers no funcionan)
        db = queries.get_client()
        db.table("entidades").update(campos_actualizar).eq("id", encontrada["id"]).execute()

        logger.info("Entidad editada: %s - %s - campos: %s", tipo, encontrada["nombre"], campos_actualizar)
        return f"✅ {tipo.capitalize()} **{campos_actualizar.get('nombre', encontrada['nombre'])}** actualizado correctamente. ¿Algo más?"

    except Exception as e:
        logger.error("Error en editar_entidad: %s", e, exc_info=True)
        return _mensaje_error(f"editar el {tipo}", e)


def _formatear_inventario(data: list[dict]) -> str:
    """Formatea datos de inventario en texto legible."""
    tostado = [p for p in data if p.get("tipo_producto") == "tostado"]
    verde = [p for p in data if p.get("tipo_producto") == "verde"]

    lineas = ["📦 **INVENTARIO ACTUAL**\n"]

    if tostado:
        lineas.append("☕ **Café Tostado (listo para venta):**")
        for p in tostado:
            kg = p.get("cantidad_disponible_kg", 0)
            emoji = "✅" if kg and kg > 0 else "⚠️"
            nombre = p.get("nombre_producto", "Sin nombre")
            tipo_t = p.get("tipo_tostado", "")
            lote = p.get("lote", "")
            detalle = f" ({tipo_t})" if tipo_t else ""
            if lote:
                detalle += f" del lote {lote}"
            lineas.append(
                f"  {emoji} **{nombre}{detalle}** — {kg}kg disponibles"
            )

    if verde:
        lineas.append("\n🌱 **Café Verde (materia prima):**")
        for p in verde:
            kg = p.get("cantidad_disponible_kg", 0)
            nombre = p.get("nombre_producto", "Sin nombre")
            origen = p.get("origen", "")
            variedad = p.get("variedad", "")
            lote = p.get("lote", "")
            detalle_parts = []
            if lote:
                detalle_parts.append(f"lote {lote}")
            if nombre and nombre.lower() not in ("café verde", "cafe verde"):
                detalle_parts.append(nombre)
            if origen:
                detalle_parts.append(origen)
            if variedad:
                detalle_parts.append(variedad)
            detalle = f" ({', '.join(detalle_parts)})" if detalle_parts else ""
            lineas.append(
                f"  🌱 **Café Verde{detalle}** — {kg}kg disponibles"
            )

    if not tostado and not verde:
        lineas.append("📦 Inventario vacío. Registra tu primera compra o tostado.")

    return "\n".join(lineas)


# ===========================================================================
# 3. CONSULTAR HISTORIAL (eventos de una sesión)
# ===========================================================================

def consultar_historial(session_id: str = "", limit: int = 20) -> str:
    """
    Consulta el historial de eventos de una sesión.
    Para responder 'qué hice hoy' o 'qué registré'.
    """
    try:
        if session_id and session_id != "default":
            try:
                valid_uuid = asegurar_uuid(session_id)
                data = queries.listar_eventos_por_session(valid_uuid, limit)
            except Exception:
                data = []
        else:
            data = []

        if not data:
            return "📭 No hay eventos registrados en esta sesión todavía."

        lineas = [f"📜 **Historial** (últimos {len(data)} eventos):\n"]

        for e in data:
            ts = (e.get("created_at") or "")[:19].replace("T", " ")
            tipo = e.get("tipo_evento", "?")
            estado = e.get("estado_procesamiento", "?")
            payload = e.get("payload_json", {}) or {}
            resumen = str(payload)[:60]

            estado_emoji = {
                "completo": "✅",
                "pendiente": "⏳",
                "en_proceso": "⚙️",
                "error": "❌",
            }.get(estado, "❓")

            lineas.append(
                f"  {ts} | {tipo.upper()} | {estado_emoji} {estado} | {resumen}"
            )

        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en consultar_historial: %s", e, exc_info=True)
        return _mensaje_error("consultar el historial", e)


# ===========================================================================
# 4. CONSULTAR ENTIDADES (clientes / proveedores)
# ===========================================================================

def consultar_entidades(tipo: str, nombre: Optional[str] = None) -> str:
    """
    Consulta clientes o proveedores registrados en entidades.
    """
    try:
        if nombre:
            try:
                encontrada = queries.buscar_entidad_por_nombre(tipo, nombre)
                data = [encontrada] if encontrada else []
            except Exception:
                # Si la búsqueda con ilike falla (errores de red/HTTP2 intermitentes),
                # listar todo y filtrar en memoria (más confiable).
                logger.warning("buscar_entidad_por_nombre falló, usando listado+filtro")
                data = [
                    e for e in queries.listar_entidades(tipo, activo=True)
                    if nombre.lower() in e.get("nombre", "").lower()
                ]
        else:
            data = queries.listar_entidades(tipo, activo=True)

        if not data:
            if nombre:
                return (
                    f"❌ No encontré {'clientes' if tipo == 'cliente' else 'proveedores'} "
                    f"con el nombre **{nombre}**.\n"
                    "¿Quieres registrarlo como nuevo?"
                )
            return (
                f"📭 No hay {'clientes' if tipo == 'cliente' else 'proveedores'} registrados todavía.\n"
                "¿Quieres registrar uno nuevo?"
            )

        emoji = "👥" if tipo == "cliente" else "🏭"
        titulo = "CLIENTES" if tipo == "cliente" else "PROVEEDORES"
        lineas = [f"{emoji} **{titulo} ({len(data)}):**\n"]

        for e in data:
            nombre_e = e.get("nombre", "Sin nombre")
            tel = e.get("telefono", "")
            direccion = e.get("direccion", "")
            saldo = e.get("saldo_pendiente", 0) or 0
            kg_comprado = e.get("total_comprado_kg", 0) or 0
            kg_vendido = e.get("total_vendido_kg", 0) or 0

            detalles = []
            if tel:
                detalles.append(f"📞 {tel}")
            if direccion:
                detalles.append(f"📍 {direccion}")
            if tipo == "cliente" and saldo > 0:
                detalles.append(f"💰 Debe: ${saldo:.2f}")
            if tipo == "proveedor" and kg_comprado > 0:
                detalles.append(f"📦 Comprado: {kg_comprado}kg")
            if tipo == "cliente" and kg_vendido > 0:
                detalles.append(f"📊 Vendido: {kg_vendido}kg")

            detalle_str = " | ".join(detalles) if detalles else ""
            lineas.append(f"  • **{nombre_e}**{' — ' + detalle_str if detalle_str else ''}")

        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en consultar_entidades tipo=%s: %s", tipo, e, exc_info=True)
        return _mensaje_error(f"consultar {'clientes' if tipo == 'cliente' else 'proveedores'}", e)


# ===========================================================================
# 5. CONSULTAR RESUMEN HOY (resumen de eventos del día)
# ===========================================================================

def consultar_resumen_hoy() -> str:
    """
    Consulta el resumen de eventos de hoy.
    Para responder 'qué vendí hoy', 'qué compré hoy', 'resumen de lo que hice hoy'.
    Muestra la LISTA de ventas y compras del día (tiempo real) con su suma total en dólares.
    Solo muestra eventos con payload válido.
    """
    try:
        resumen = queries.obtener_resumen_hoy()
        eventos_hoy = queries.obtener_eventos_hoy(tipos=["venta", "compra"])

        lineas = ["📊 **RESUMEN DE HOY**\n"]

        def _payload_valido_venta(p: dict) -> bool:
            return bool(p and p.get("cliente") and p.get("cantidad_kg") and p.get("precio_kg"))

        def _payload_valido_compra(p: dict) -> bool:
            return bool(p and p.get("proveedor") and p.get("cantidad_kg") and p.get("precio_kg"))

        ventas = [e for e in eventos_hoy if e.get("tipo_evento") == "venta" and _payload_valido_venta(e.get("payload_json", {}))]
        compras = [e for e in eventos_hoy if e.get("tipo_evento") == "compra" and _payload_valido_compra(e.get("payload_json", {}))]

        if ventas:
            lineas.append("💰 **VENTAS DE HOY:**")
            total_ventas = 0.0
            total_kg_ventas = 0.0
            for e in ventas:
                p = e.get("payload_json", {}) or {}
                cliente = p.get("cliente") or "?"
                kg = p.get("cantidad_kg", 0) or 0
                precio = p.get("precio_kg", 0) or 0
                tipo_t = p.get("tipo_tostado") or ""
                subtotal = (kg or 0) * (precio or 0)
                total_ventas += subtotal
                total_kg_ventas += kg
                detalle = f" (tostado {tipo_t})" if tipo_t else ""
                lineas.append(
                    f"  • **{cliente}** — {kg}kg{detalle} a ${precio}/kg = **${subtotal:.2f}**"
                )
            lineas.append(
                f"\n  🧮 **Total: {len(ventas)} venta(s) | {total_kg_ventas:.1f}kg | ${total_ventas:.2f}**"
            )
        elif resumen.get("ventas", 0) > 0:
            lineas.append(
                f"💰 Ventas hoy: {resumen['ventas']} | "
                f"Total: ${resumen.get('total_ventas_monto', 0):.2f}"
            )

        if compras:
            lineas.append("\n📥 **COMPRAS DE HOY:**")
            total_compras = 0.0
            total_kg_compras = 0.0
            for e in compras:
                p = e.get("payload_json", {}) or {}
                proveedor = p.get("proveedor") or "?"
                kg = p.get("cantidad_kg", 0) or 0
                precio = p.get("precio_kg", 0) or 0
                lote = p.get("lote") or ""
                subtotal = (kg or 0) * (precio or 0)
                total_compras += subtotal
                total_kg_compras += kg
                detalle = f" (lote {lote})" if lote else ""
                lineas.append(
                    f"  • **{proveedor}** — {kg}kg{detalle} a ${precio}/kg = **${subtotal:.2f}**"
                )
            lineas.append(
                f"\n  🧮 **Total: {len(compras)} compra(s) | {total_kg_compras:.1f}kg | ${total_compras:.2f}**"
            )
        elif resumen.get("compras", 0) > 0:
            lineas.append(
                f"\n📥 Compras hoy: {resumen['compras']} | "
                f"Total: ${resumen.get('total_compras_monto', 0):.2f}"
            )

        if resumen.get("gastos", 0) > 0:
            lineas.append(
                f"\n💸 Gastos hoy: {resumen['gastos']} | "
                f"Total: ${resumen.get('total_gastos_monto', 0):.2f}"
            )

        if not ventas and not compras and not resumen.get("gastos", 0):
            lineas.append("📭 No hay eventos registrados hoy.")

        return "\n".join(lineas)

    except Exception as e:
        logger.error("Error en consultar_resumen_hoy: %s", e, exc_info=True)
        return _mensaje_error("consultar el resumen de hoy", e)