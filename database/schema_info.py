"""
database/schema_info.py
Esquema real de tablas y catálogos de la base de datos.

La estructura se define en código (fuente de verdad del proyecto).
Los valores de catálogo se consultan en tiempo real desde Supabase.
"""

from __future__ import annotations

from database.supabase_client import get_client

# Tablas soportadas y sus campos reales (según models.py y Supabase)
TABLAS: dict[str, dict] = {
    "clientes": {
        "descripcion": "Fichas de clientes de la tostadora",
        "campos": [
            {"nombre": "nombre", "tipo": "texto", "requerido": True, "descripcion": "Nombre completo del cliente"},
            {"nombre": "telefono", "tipo": "texto", "requerido": False, "descripcion": "Teléfono de contacto"},
            {"nombre": "email", "tipo": "texto", "requerido": False, "descripcion": "Correo electrónico"},
            {"nombre": "direccion", "tipo": "texto", "requerido": False, "descripcion": "Dirección física"},
            {"nombre": "ruc_cedula", "tipo": "texto", "requerido": False, "descripcion": "RUC o cédula"},
            {"nombre": "tipo_tostado_preferido", "tipo": "catalogo", "tabla_catalogo": "tipos_tostado", "requerido": False},
            {"nombre": "tamano_grano_preferido", "tipo": "catalogo", "tabla_catalogo": "tamanos_grano", "requerido": False},
            {"nombre": "presentacion_preferida", "tipo": "catalogo", "tabla_catalogo": "tipos_presentacion", "requerido": False},
            {"nombre": "acidez_preferida", "tipo": "texto", "requerido": False, "descripcion": "Alta, Media o Baja"},
            {"nombre": "cuerpo_preferido", "tipo": "texto", "requerido": False, "descripcion": "Ligero, Medio o Intenso"},
            {"nombre": "notas_sabor", "tipo": "texto", "requerido": False, "descripcion": "Perfil sensorial (ej: Chocolate, Frutal)"},
            {"nombre": "precio_habitual_kg", "tipo": "numero", "requerido": False, "descripcion": "Precio acordado por kg en USD"},
            {"nombre": "credito_autorizado", "tipo": "booleano", "requerido": False, "descripcion": "Si puede comprar a crédito"},
            {"nombre": "limite_credito", "tipo": "numero", "requerido": False, "descripcion": "Límite de crédito en USD"},
            {"nombre": "notas", "tipo": "texto", "requerido": False, "descripcion": "Observaciones adicionales"},
        ],
    },
    "ventas": {
        "descripcion": "Registro de ventas de café tostado",
        "campos": [
            {"nombre": "cliente_nombre", "tipo": "referencia", "tabla": "clientes", "requerido": True},
            {"nombre": "descripcion_cafe", "tipo": "referencia", "tabla": "cafe_tostado", "requerido": True},
            {"nombre": "cantidad_kg", "tipo": "numero", "requerido": True},
            {"nombre": "precio_kg", "tipo": "numero", "requerido": True},
            {"nombre": "metodo_pago", "tipo": "texto", "requerido": False, "descripcion": "efectivo, transferencia, tarjeta, crédito"},
            {"nombre": "notas", "tipo": "texto", "requerido": False},
        ],
    },
    "compras": {
        "descripcion": "Compras de café verde a proveedores",
        "campos": [
            {"nombre": "proveedor_nombre", "tipo": "referencia", "tabla": "proveedores", "requerido": True},
            {"nombre": "etapa", "tipo": "texto", "requerido": True, "descripcion": "pergamino o verde"},
            {"nombre": "calidad", "tipo": "texto", "requerido": True},
            {"nombre": "variedad", "tipo": "texto", "requerido": True},
            {"nombre": "origen", "tipo": "texto", "requerido": True},
            {"nombre": "cantidad_kg", "tipo": "numero", "requerido": True},
            {"nombre": "precio_kg", "tipo": "numero", "requerido": True},
            {"nombre": "metodo_pago", "tipo": "texto", "requerido": False},
            {"nombre": "notas", "tipo": "texto", "requerido": False},
        ],
    },
    "gastos": {
        "descripcion": "Gastos operativos del negocio",
        "campos": [
            {"nombre": "monto", "tipo": "numero", "requerido": True},
            {"nombre": "descripcion", "tipo": "texto", "requerido": True},
            {"nombre": "categoria_nombre", "tipo": "catalogo", "tabla_catalogo": "categorias_gasto", "requerido": True},
            {"nombre": "es_recurrente", "tipo": "booleano", "requerido": False},
            {"nombre": "frecuencia", "tipo": "texto", "requerido": False},
            {"nombre": "notas", "tipo": "texto", "requerido": False},
        ],
    },
    "cafe_tostado": {
        "descripcion": "Inventario de café tostado listo para venta",
        "campos": [
            {"nombre": "lote_id", "tipo": "referencia", "tabla": "lotes_tostado", "requerido": True},
            {"nombre": "categoria_id", "tipo": "catalogo", "tabla_catalogo": "categorias_tostado", "requerido": True},
            {"nombre": "tipo_tostado_id", "tipo": "catalogo", "tabla_catalogo": "tipos_tostado", "requerido": True},
            {"nombre": "tamano_grano_id", "tipo": "catalogo", "tabla_catalogo": "tamanos_grano", "requerido": True},
            {"nombre": "cantidad_kg", "tipo": "numero", "requerido": True},
            {"nombre": "cantidad_disponible_kg", "tipo": "numero", "requerido": True},
            {"nombre": "costo_kg", "tipo": "numero", "requerido": True},
        ],
    },
    "cafe_verde": {
        "descripcion": "Inventario de café verde (materia prima)",
        "campos": [
            {"nombre": "proveedor_id", "tipo": "referencia", "tabla": "proveedores", "requerido": True},
            {"nombre": "etapa", "tipo": "texto", "requerido": True},
            {"nombre": "calidad", "tipo": "texto", "requerido": True},
            {"nombre": "variedad", "tipo": "texto", "requerido": True},
            {"nombre": "origen", "tipo": "texto", "requerido": True},
            {"nombre": "cantidad_kg", "tipo": "numero", "requerido": True},
            {"nombre": "cantidad_disponible_kg", "tipo": "numero", "requerido": True},
            {"nombre": "precio_kg", "tipo": "numero", "requerido": True},
        ],
    },
    "proveedores": {
        "descripcion": "Proveedores de café verde y materia prima",
        "campos": [
            {"nombre": "nombre", "tipo": "texto", "requerido": True, "descripcion": "Nombre del proveedor o finca"},
            {"nombre": "contacto", "tipo": "texto", "requerido": False, "descripcion": "Persona de contacto"},
            {"nombre": "telefono", "tipo": "texto", "requerido": False, "descripcion": "Teléfono de contacto"},
            {"nombre": "email", "tipo": "texto", "requerido": False, "descripcion": "Correo electrónico"},
            {"nombre": "pais_origen", "tipo": "texto", "requerido": False, "descripcion": "País de origen del café"},
            {"nombre": "notas", "tipo": "texto", "requerido": False, "descripcion": "Observaciones adicionales"},
            {"nombre": "activo", "tipo": "booleano", "requerido": False, "descripcion": "Si el proveedor está activo"},
        ],
    },
}

# Mapeo intención → tabla para registros
INTENCION_TABLA: dict[str, str] = {
    "CLIENTE": "clientes",
    "VENTA": "ventas",
    "COMPRA": "compras",
    "GASTO": "gastos",
    "PROVEEDOR": "proveedores",
}


def listar_tablas_disponibles() -> list[str]:
    return list(TABLAS.keys())


def _obtener_valores_catalogo(tabla: str) -> list[str]:
    """Consulta valores reales de un catálogo en Supabase."""
    db = get_client()
    resp = db.table(tabla).select("nombre").order("nombre").execute()
    return [row["nombre"] for row in (resp.data or []) if row.get("nombre")]


def _obtener_categorias_gasto() -> list[str]:
    db = get_client()
    resp = (
        db.table("categorias_gasto")
        .select("nombre, tipos_gasto(nombre)")
        .order("nombre")
        .execute()
    )
    lineas = []
    for row in resp.data or []:
        tipo = row.get("tipos_gasto", {})
        tipo_nombre = tipo.get("nombre", "") if tipo else ""
        lineas.append(f"{row['nombre']} (tipo: {tipo_nombre})" if tipo_nombre else row["nombre"])
    return lineas


def obtener_catalogos_para_tabla(tabla: str) -> dict[str, list[str]]:
    """Devuelve catálogos reales asociados a una tabla."""
    if tabla not in TABLAS:
        return {}

    catalogos: dict[str, list[str]] = {}
    for campo in TABLAS[tabla]["campos"]:
        if campo.get("tipo") != "catalogo":
            continue
        cat_tabla = campo.get("tabla_catalogo", "")
        if not cat_tabla:
            continue
        if cat_tabla == "categorias_gasto":
            valores = _obtener_categorias_gasto()
        else:
            valores = _obtener_valores_catalogo(cat_tabla)
        catalogos[campo["nombre"]] = valores

    return catalogos


def formatear_esquema_tabla(tabla: str) -> str:
    """Genera texto legible con la estructura real de una tabla y sus catálogos."""
    if tabla not in TABLAS:
        disponibles = ", ".join(TABLAS.keys())
        return f"❌ Tabla '{tabla}' no reconocida. Tablas disponibles: {disponibles}"

    info = TABLAS[tabla]
    lineas = [
        f"📋 **ESQUEMA REAL — tabla `{tabla}`**",
        f"_{info['descripcion']}_\n",
        "**Campos:**",
    ]

    for campo in info["campos"]:
        req = "✅ obligatorio" if campo.get("requerido") else "opcional"
        tipo = campo.get("tipo", "texto")
        desc = campo.get("descripcion", "")
        extra = f" — {desc}" if desc else ""
        if tipo == "catalogo":
            extra = f" — catálogo: `{campo.get('tabla_catalogo', '')}`"
        elif tipo == "referencia":
            extra = f" — referencia a tabla `{campo.get('tabla', '')}`"
        lineas.append(f"  • **{campo['nombre']}** ({tipo}, {req}){extra}")

    catalogos = obtener_catalogos_para_tabla(tabla)
    if catalogos:
        lineas.append("\n**Valores de catálogo disponibles en la BD (tiempo real):**")
        for nombre_campo, valores in catalogos.items():
            if valores:
                lineas.append(f"  • {nombre_campo}: {', '.join(valores)}")
            else:
                lineas.append(f"  • {nombre_campo}: _(sin registros en catálogo)_")

    lineas.append(
        "\n⚠️ Solo usa estos campos y valores. No inventes atributos ni opciones que no estén aquí."
    )
    return "\n".join(lineas)
