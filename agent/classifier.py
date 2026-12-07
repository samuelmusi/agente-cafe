"""
agent/classifier.py v4.0
Clasifica la intención del mensaje del usuario usando palabras clave.
Sirve como pre-filtro rápido antes de llamar al modelo, reduciendo
latencia y uso de tokens en casos sencillos.

Intenciones reconocidas:
  - VENTA:             el usuario quiere registrar una venta
  - COMPRA:            el usuario quiere registrar una compra
  - INVENTARIO:        consulta de stock o productos
  - CLIENTE:           consulta o registro de clientes
  - CLIENTE_NUEVO:     registro explícito de nuevo cliente
  - PROVEEDOR:         consulta o registro de proveedores
  - PROVEEDOR_NUEVO:   registro explícito de nuevo proveedor
  - GASTO:             registro de un gasto
  - PAGO:              registro de cobro o pago
  - TOSTADO:           proceso de tostado de café
  - MERMA:             pérdida o merma de producto
  - AJUSTE_INVENTARIO: ajuste manual de stock
  - HISTORIAL:         consulta de historial de eventos
  - REPORTE:           solicita un reporte contable
  - CIERRE:            quiere cerrar el mes contable
  - SALUDO:            saludo genérico
  - DESCONOCIDO:       no se pudo clasificar
"""

from __future__ import annotations

import re
from enum import Enum


class Intencion(str, Enum):
    VENTA = "VENTA"
    COMPRA = "COMPRA"
    INVENTARIO = "INVENTARIO"
    CLIENTE = "CLIENTE"
    PROVEEDOR = "PROVEEDOR"
    GASTO = "GASTO"
    HISTORIAL = "HISTORIAL"
    REPORTE = "REPORTE"
    CIERRE = "CIERRE"
    SALUDO = "SALUDO"
    TOSTADO = "TOSTADO"
    MERMA = "MERMA"
    AJUSTE_INVENTARIO = "AJUSTE_INVENTARIO"
    PAGO = "PAGO"
    CLIENTE_NUEVO = "CLIENTE_NUEVO"
    PROVEEDOR_NUEVO = "PROVEEDOR_NUEVO"
    DESCONOCIDO = "DESCONOCIDO"


# Orden importa: primero los más específicos, luego los más generales.
_KEYWORDS: list[tuple[Intencion, list[str]]] = [
    # Cierres y reportes primero (muy específicos)
    (Intencion.CIERRE,            ["cerrar mes", "cierre de mes", "cierre mensual", "cerrar periodo", "cierra el mes"]),
    (Intencion.REPORTE,           ["reporte", "balance", "informe", "cuanto gane", "ganancia"]),

    # Historial (consultas de eventos pasados / resumen del día)
    (Intencion.HISTORIAL,         ["qué hice hoy", "qué registré", "qué vendí hoy", "qué compré hoy", "historial", "qué pasó hoy", "resumen del día", "actividades de hoy", "qué hice", "qué registré hoy", "resumen de lo que hice", "resumen de hoy", "qué ventas hice", "que ventas hice", "qué venta hice", "que venta hice", "qué compras hice", "que compras hice", "qué hicimos", "que hicimos", "dime qué hicimos", "dime que hicimos", "qué hiciste hoy", "que hiciste hoy", "qué se logró hacer", "que se logró hacer", "qué hice el día de hoy", "que hice el día de hoy", "qué vendí el día de hoy", "qué compré el día de hoy"]),

    # Registro explícito de nuevas entidades (más específico que CLIENTE/PROVEEDOR genérico)
    (Intencion.CLIENTE_NUEVO,     ["nuevo cliente", "registra cliente", "registra al cliente", "registra a", "registrar a", "cliente nuevo", "registrar cliente", "regístralo", "registralo", "regístrame", "registrame", "crear cliente", "agrega cliente", "agregar cliente"]),
    (Intencion.PROVEEDOR_NUEVO,   ["nuevo proveedor", "registra proveedor", "registra al proveedor", "proveedor nuevo", "registrar proveedor", "crear proveedor", "agrega proveedor"]),

    # Mermas y ajustes de inventario (deben ir ANTES de VENTA porque 'inventario' contiene 'venta')
    (Intencion.AJUSTE_INVENTARIO, ["ajuste de inventario", "ajuste inventario", "ajust", "corrección de stock", "actualiza stock"]),
    (Intencion.MERMA,             ["merma", "merm", "pérdida", "perdida", "desperdicio"]),

    # Inventario
    (Intencion.INVENTARIO,        ["stock", "inventario", "cuanto hay", "cuánto hay", "existencia", "disponible", "queda", "cuánto tengo", "cuanto tengo"]),

    # Tostado
    (Intencion.TOSTADO,           ["tosté", "toste", "proceso de tostado", "lote de tostado"]),

    # Ventas (incluye "café tostado" para contexto de venta)
    (Intencion.VENTA,             ["vendí", "vendi", "venta", "le vendí", "cobré", "cobrar", "factur", "café tostado", "cafe tostado"]),

    # Compras (incluye "café verde" para contexto de compra)
    (Intencion.COMPRA,            ["compr", "pedido", "abastec", "llegó", "llego mercancia", "café verde", "cafe verde"]),

    # Gastos
    (Intencion.GASTO,             ["gasto", "gasté", "gaste", "pagué luz", "pague luz", "egreso", "alquiler", "servicio luz", "agua", "internet", "pagué", "pague"]),

    # Clientes y proveedores genéricos (incluye typos comunes)
    (Intencion.CLIENTE,           ["cliente", "clientes", "quién me debe", "quien me debe"]),
    (Intencion.PROVEEDOR,         ["proveedor", "proveedores", "provedor", "provedores", "povedor", "povedores"]),

    # Pagos y cobros
    (Intencion.PAGO,              ["pagó", "pago de", "cobré", "cobre", "abono", "pagó el cliente", "me pagó"]),

    # Saludos
    (Intencion.SALUDO,            ["hola", "buenos días", "buenas tardes", "buenas noches", "hey", "saludos"]),
]

# Variantes (incluye typos comunes de escritura) para detectar proveedor/cliente
_PROVEEDOR_WORDS = ["proveedor", "proveedores", "provedor", "provedores", "povedor", "povedores"]
_CLIENTE_WORDS = ["cliente", "clientes"]

# Verbos/patrones por acción al hablar de entidades
_REGISTRO_VERBOS = [
    "registra", "registrar", "regístrame", "registrame", "registral", "registrarle",
    "crear", "crea", "agrega", "agregar", "añadir", "añade", "anadir", "dar de alta",
]
_CONSULTA_PALABRAS = [
    "lista", "listar", "muestra", "mostrar", "muéstrame", "muestrame", "listame",
    "ver", "dame", "dime", "cuántos", "cuantos", "tengo", "tienes", "hay",
    "enseñame", "ensename", "enséñame", "cuales", "cuáles", "quien", "quién",
]
_EDICION_PALABRAS = [
    "edita", "editas", "editar", "actualiza", "actualizas", "actualizar",
    "modifica", "modificas", "modificar", "cambia", "cambias", "cambiar",
]
_ELIMINACION_PALABRAS = [
    "elimina", "eliminas", "eliminar", "borra", "borrar", "quita", "quitar",
    "remueve", "remover",
]


def _contiene_palabras(palabras: list[str], texto: str) -> bool:
    """True si el texto contiene alguna palabra como palabra completa
    (límites de palabra). Evita falsos positivos como "ver" dentro de "verde"."""
    return any(re.search(rf"\b{re.escape(p)}\b", texto) for p in palabras)


def clasificar_intencion(texto: str) -> Intencion:
    """
    Clasifica el texto en una intención de negocio.

    Args:
        texto: Mensaje del usuario (ya en texto plano).

    Returns:
        Intencion enum value.
    """
    texto_normalizado = texto.lower().strip()

    # Detección de entidad (cliente/proveedor) ANTES del loop genérico:
    # evita que "Registra a marcos ... como proveedor" se clasifique como
    # cliente_nuevo por la palabra genérica "registra a", o que
    # "muéstrame a los proveedores" caiga en cliente.
    tiene_proveedor = any(w in texto_normalizado for w in _PROVEEDOR_WORDS)
    tiene_cliente = any(w in texto_normalizado for w in _CLIENTE_WORDS)

    # Acción de negocio (compra/venta/tostado/gasto...) vs. registro de entidad.
    # "Registra 200kg que compré al proveedor lucas" es una COMPRA, no un registro.
    _ACCION_NEGOCIO = [
        "compré", "compre", "compra", "compras", "comprando", "comprar",
        "vendí", "vendi", "venta", "ventas", "vender", "vendiendo", "le vendí",
        "tosté", "toste", "tostar", "tostado", "tueste",
        "gasté", "gaste", "gasto", "gastos", "pagué", "pague", "cobré", "cobre",
        "merma", "desperdicio", "abono",
    ]
    tiene_accion_negocio = any(w in texto_normalizado for w in _ACCION_NEGOCIO)

    if tiene_proveedor or tiene_cliente:
        # "clientes YA registrados" = lista, NO registro (excluir participio).
        t_sin_participio = re.sub(r"\bregistrad[oa]s?\b", "", texto_normalizado)
        es_registro_verb = _contiene_palabras(_REGISTRO_VERBOS, t_sin_participio)
        es_consulta = _contiene_palabras(_CONSULTA_PALABRAS, texto_normalizado)
        es_edicion = _contiene_palabras(_EDICION_PALABRAS, texto_normalizado)
        es_eliminacion = _contiene_palabras(_ELIMINACION_PALABRAS, texto_normalizado)
        # "nuevo/nueva" implica registro SOLO si no es una consulta.
        es_registro = es_registro_verb or (
            bool(re.search(r"\bnuev[oa]\b", t_sin_participio)) and not es_consulta
        )

        # "registra a X como proveedor" / "nuevo proveedor" = registro de ENTIDAD.
        # "registra 200kg que compré al proveedor lucas" = compra (no registro).
        es_registro_entidad_explicito = bool(
            re.search(
                r"registr\w*\s+(?:a|al|como|un|una|el|la)\s*(?:proveedor|cliente)",
                t_sin_participio,
            )
            or re.search(r"(?:proveedor|cliente)\s+\bnuev[oa]\b", t_sin_participio)
            or re.search(r"\bnuev[oa]\s+(?:proveedor|cliente)\b", t_sin_participio)
            or re.search(
                r"(?:crear|crea|agrega|agregar|añadir|anadir|dar de alta)\s+(?:a|al|un|una)?\s*(?:proveedor|cliente)",
                t_sin_participio,
            )
        )
        # Si el mensaje es una acción de negocio y NO un registro explícito de
        # entidad, dejar que el loop de keywords clasifique (COMPRA/VENTA/...).
        es_accion_entidad = not (tiene_accion_negocio and not es_registro_entidad_explicito)

        if tiene_proveedor and es_accion_entidad:
            if es_registro:
                return Intencion.PROVEEDOR_NUEVO
            if es_consulta or es_edicion or es_eliminacion:
                return Intencion.PROVEEDOR
        if tiene_cliente and es_accion_entidad:
            if es_registro:
                return Intencion.CLIENTE_NUEVO
            if es_consulta or es_edicion or es_eliminacion:
                return Intencion.CLIENTE

    for intencion, keywords in _KEYWORDS:
        for kw in keywords:
            if kw in texto_normalizado:
                return intencion

    return Intencion.DESCONOCIDO
