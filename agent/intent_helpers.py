"""
agent/intent_helpers.py
Utilidades para distinguir consultas de registros y forzar herramientas de lectura.
"""

from __future__ import annotations

import re

from agent.classifier import Intencion
from agent.parser import _FILLER_WORDS, es_nombre_plausible

_REGISTRO_KEYWORDS = [
    "registrar", "registro", "registra", "regístrame", "registrame", "registral",
    "crear", "nuevo", "nueva", "agregar", "añadir",
    "anadir", "dar de alta", "inscribir",
    "vendí", "vendi", "venta", "ventas", "vender", "vendiendo", "le vendí",
    "cobré", "cobrar", "factur",
    "compré", "compre", "compra", "compras", "comprando", "comprar",
    "pedido", "abastec", "llegó mercancia", "llego mercancia",
    "tosté", "toste", "tostar", "tostando", "tueste", "proceso de tostado",
    "gasté", "gaste", "pagué", "pague", "egreso",
    "abono", "merma", "desperdicio", "ajuste de inventario",
]

_ELIMINACION_KEYWORDS = [
    "elimina", "eliminar", "borra", "borrar", "quita", "quitar", "remueve", "remover",
    "borrar cliente", "eliminar cliente", "borrar proveedor", "eliminar proveedor",
]

_EDICION_KEYWORDS = [
    "edita", "editar", "actualiza", "actualizar", "modifica", "modificar", "cambia", "cambiar",
    "editar cliente", "actualizar cliente", "modificar cliente",
    "editar proveedor", "actualizar proveedor", "modificar proveedor",
]

_CONSULTA_KEYWORDS = [
    "cuántos", "cuantos", "cuánto", "cuanto", "cuánta", "cuanta",
    "listar", "lista", "muestra", "mostrar", "ver", "dame", "dime",
    "consultar", "consulta", "buscar", "busca", "quién", "quien",
    "cuales", "cuáles", "tengo", "hay", "existe", "información", "informacion",
    "detalle", "ficha", "debe", "deuda", "adeuda", "clientes", "proveedores",
    "hice", "he hecho", "qué hice", "que hice", "qué registré", "que registre",
    "qué vendí", "que vendi", "qué compré", "que compre",
    "qué vendí hoy", "qué compré hoy", "resumen", "hicimos", "qué hicimos",
    "que hicimos", "qué hiciste", "que hiciste", "qué ventas", "que ventas",
    "qué compras", "que compras", "qué venta", "que venta", "qué hicimos hoy",
]

_NON_NAME_WORDS = {
    "tengo", "registrados", "registrado", "registrada", "registradas",
    "hay", "cuantos", "cuántos", "cuanto", "cuánto",
    "todos", "todas", "lista", "listar", "muestra", "mostrar", "ver", "dame", "dime",
    "muéstrame", "muestrame", "listame", "enseñame", "ensename", "enséñame",
    "tengos", "existen", "existe", "actuales", "actualmente", "que", "qué", "mis", "los", "las",
    "un", "una", "unos", "unas", "nuevos", "nuevo", "nueva", "nuevas", "cliente", "clientes",
    "proveedor", "proveedores", "nueva", "nuevo", "direccion", "dirección", "telefono", "teléfono",
    "cuales", "cuáles", "quien", "quién", "quienes", "quiénes",
    "edita", "editas", "editar", "actualiza", "actualizas", "actualizar",
    "modifica", "modificas", "modificar", "cambia", "cambias", "cambiar",
    "elimina", "eliminas", "eliminar", "borra", "borrar", "quita", "quitar",
    "ok", "okey", "vale", "bueno", "listo", "dale", "ya", "perfecto",
    # Variantes/typos de proveedor y palabras genéricas que nunca son nombre
    "provedor", "provedores", "povedor", "povedores", "proveedore",
    "losproveedores", "losprovedores", "losclientes", "elproveedor", "elprovedor", "elcliente",
    "nombre", "en", "del", "al", "con", "por", "para", "su", "sus", "entre", "hasta", "desde", "sin",
    "lote",
}


def es_intencion_registro(texto: str) -> bool:
    """True si el usuario quiere crear/registrar algo nuevo."""
    t = texto.lower().strip()
    
    # Si contiene palabras claras de consulta o pregunta al inicio/contexto, NO es registro
    if any(q in t for q in ["qué hice", "que hice", "qué registré", "que registre", "qué vendí", "que vendi", "qué compré", "que compre", "cuánto", "cuanto", "cuántos", "cuantos", "lista", "muestra", "mostrar", "consultar", "qué ventas", "que ventas", "qué compras", "que compras", "qué venta hice", "que venta hice", "qué hicimos", "que hicimos", "qué hiciste", "que hiciste", "qué se logró", "que se logró", "resumen"]):
        # A menos que contenga explícitamente palabras imperativas de registro
        if not any(r in t for r in ["registra", "registrar", "crear", "agrega", "agregar", "añadir"]):
            return False

    # 'registrado(s)/registrada(s)' es participio ("clientes YA registrados")
    # = pedir la LISTA, NO registrar. Quitarlo evita que "registra" (subcadena)
    # dispare la intención de registro.
    t_sin_participio = re.sub(r"\bregistrad[oa]s?\b", "", t)
    # "inventario" contiene "venta" como subcadena: "ver inventario" NO es
    # registro de una venta, es una consulta de stock.
    t_sin_participio = re.sub(r"\binventari[oa]s?\b", "", t_sin_participio)

    return any(kw in t_sin_participio for kw in _REGISTRO_KEYWORDS)


def es_intencion_eliminacion(texto: str) -> bool:
    """True si el usuario quiere eliminar algo."""
    t = texto.lower()
    return any(kw in t for kw in _ELIMINACION_KEYWORDS)


def es_intencion_edicion(texto: str) -> bool:
    """True si el usuario quiere editar algo."""
    t = texto.lower()
    return any(kw in t for kw in _EDICION_KEYWORDS)


def es_consulta_datos(texto: str) -> bool:
    """True si el usuario pide ver/consultar datos existentes."""
    t = texto.lower()
    return any(kw in t for kw in _CONSULTA_KEYWORDS)


_CAMPOS_EDITAR_PALABRAS = (
    "direccion", "dirección", "direcion", "ubicacion", "ubicación", "domicilio",
    "telefono", "teléfono", "celular", "numero", "número", "números", "num",
)


def _nombre_por_patrones(texto: str) -> str | None:
    """Nombre que aparece claramente indicado tras 'cliente/proveedor/preposición'
    o antes de 'por'. Nunca usa el fallback de primera palabra."""
    t = texto.lower()

    def _candidato_ok(candidato: str) -> bool:
        c = candidato.strip(",. ")
        return (
            bool(c)
            and c.isalnum()
            and c.lower() not in _NON_NAME_WORDS
            and es_nombre_plausible(c)
        )

    # "edita al cliente Samuel por samuel carias, telefono 2638999" -> "Samuel"
    if "por" in t:
        partes = texto.split("por")
        antes_por = partes[0].strip()
        for prep in ["cliente ", "proveedor ", "a ", "al ", "de ", "del ", "con "]:
            if prep in antes_por.lower():
                idx = antes_por.lower().rfind(prep) + len(prep)
                candidato = antes_por[idx:].strip().split()[0] if antes_por[idx:].strip().split() else None
                if _candidato_ok(candidato or ""):
                    return candidato.strip(",. ")

    # Tras palabras clave de entidad o preposiciones
    for prep in ["cliente ", "proveedor ", "a ", "al ", "de ", "del ", "con ", "por ", "para "]:
        if prep in t:
            idx = t.find(prep) + len(prep)
            resto = texto[idx:].strip().split()
            if resto:
                candidato = resto[0].strip(",. ")
                if _candidato_ok(candidato):
                    return candidato
    return None


def extraer_nombre_propio(texto: str) -> str | None:
    """
    Intenta extraer un nombre después de patrones comunes.
    Filtra palabras genéricas de consulta (ej: 'tengo', 'registrados')
    y verbos/relleno (ej: 'registra', 'quiero', 'que necesitas').
    """
    nombre = _nombre_por_patrones(texto)
    if nombre:
        return nombre
    # Si no, extraer la primera palabra que parezca nombre (nunca un verbo/filler)
    palabras = texto.split()
    for p in palabras:
        p_clean = p.strip(",. ")
        if (
            p_clean.lower() not in _NON_NAME_WORDS
            and len(p_clean) > 2
            and p_clean.isalpha()
            and es_nombre_plausible(p_clean)
        ):
            return p_clean
    return None


def extraer_nombre_edicion(texto: str) -> str | None:
    """
    Nombre para mensajes de EDICIÓN. Si el usuario edita un campo concreto
    (dirección, teléfono, ubicación...), solo se acepta un nombre bien indicado
    (tras 'cliente/proveedor/a/al/del...' o antes de 'por'); nunca el fallback
    genérico, para no tomar el valor del campo como nombre ("... dirección maracay").
    """
    t = texto.lower()
    if any(w in t for w in _CAMPOS_EDITAR_PALABRAS):
        return _nombre_por_patrones(texto)
    return extraer_nombre_propio(texto)


def extraer_nombre_proveedor_compra(texto: str) -> str | None:
    """
    Proveedor en una COMPRA: debe estar claramente indicado
    ('proveedor X', 'al proveedor X', 'compré ... a/con X').
    Nunca usa el fallback genérico, para no tomar 'lote', 'oda' ni la
    cantidad como proveedor.
    """
    t = texto.lower()
    if "compr" not in t and "proveedor" not in t:
        return None

    # "al proveedor X" / "del proveedor X" / "el proveedor X" / "proveedor X"
    m = re.search(
        r"\b(?:al|del|el|de|con|a)\s+proveedor\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
        texto,
        re.IGNORECASE,
    )
    if not m:
        m = re.search(
            r"\bproveedor\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
            texto,
            re.IGNORECASE,
        )
    if m:
        nombre = m.group(1).strip(".,;:")
        if (
            es_nombre_plausible(nombre)
            and nombre.lower() not in _NON_NAME_WORDS
        ):
            return nombre

    # "compré ... a X" / "compré ... con X" (sin palabra 'proveedor')
    m = re.search(
        r"(?:compr[ée]|compra|comprando)\s+.*?\b(?:a|con)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
        texto,
        re.IGNORECASE,
    )
    if m:
        nombre = m.group(1).strip(".,;:")
        if (
            es_nombre_plausible(nombre)
            and nombre.lower() not in _NON_NAME_WORDS
        ):
            return nombre

    return None


def extraer_nombre_nuevo(texto: str) -> str | None:
    """
    Extrae el NUEVO nombre en ediciones: "coloca Samuel carias", "por samuel carias",
    "cambia el nombre a X". Devuelve None si no hay cambio de nombre.
    Un NUEVO nombre nunca es un número (teléfono): "su teléfono por 0412..." NO
    es un cambio de nombre.
    """

    _CAMPOS_EDITABLES = re.compile(
        r"^(?:direccion|dirección|direcion|ubicacion|ubicación|domicilio|telefono|teléfono|numero|número|correo|celular)\b",
        re.IGNORECASE,
    )
    _PREFIJOS_INICIALES = re.compile(
        r"^(?:el|la|los|las|un|una|en|de|del|a|al|su|sus|mi|mis|como|por|para|con)\s+",
        re.IGNORECASE,
    )

    def _limpiar_nombre(resto: str) -> str | None:
        resto = re.split(r"\b(?:y|añade|anade|su|sus|con|que|o|por|telefono|teléfono|direccion|dirección|numero|número)\b|,", resto, flags=re.IGNORECASE)[0]
        palabras = [p for p in resto.split() if p and p.lower() not in _FILLER_WORDS]
        nombre = " ".join(palabras[:3]).strip(" ,.;:")
        # Un nombre debe contener letras (nunca solo un teléfono/numero).
        if not re.search(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ]", nombre):
            return None
        if es_nombre_plausible(nombre):
            return nombre
        return None

    match = re.search(
        r"(?:coloca|colocar|pon|ponga|ponle|ponerle|cambia|cambiar|renombra|renombrar|deja|dejar|nuevo nombre)\s+",
        texto,
        re.IGNORECASE,
    )
    if match:
        resto = texto[match.end():]
        # Quitar artículos/preposiciones iniciales ("coloca en su dirección X",
        # "cambia el nombre de X", "coloca como nombre X").
        while True:
            m = _PREFIJOS_INICIALES.match(resto)
            if m:
                resto = resto[m.end():]
            else:
                break
        # Si edita un CAMPO (dirección, teléfono, ubicación...), NO es cambio de nombre.
        if _CAMPOS_EDITABLES.match(resto):
            return None
        # Calificador "nombre": "coloca nombre X", "coloca como nombre X" -> X.
        resto = re.sub(r"^nombre\s+", "", resto, flags=re.IGNORECASE)
        # "cambia el nombre de X por Y" -> el nuevo nombre es lo que va tras "por".
        if " por " in resto.lower():
            resto = resto.split(" por ", 1)[1]
        return _limpiar_nombre(resto)

    if " por " in texto.lower():
        return _limpiar_nombre(texto.split(" por ", 1)[1])

    return None


def herramienta_forzada(intencion: Intencion, texto: str) -> str | None:
    """
    Devuelve el nombre de la herramienta que DEBE ejecutarse,
    o None si no aplica forzar herramienta.
    """
    t = texto.lower()

    # Prioridad 1: Eliminación
    if es_intencion_eliminacion(texto):
        if "cliente" in t:
            return "eliminar_entidad"
        if "proveedor" in t:
            return "eliminar_entidad"

    # Prioridad 2: Edición
    if es_intencion_edicion(texto):
        if "cliente" in t:
            return "editar_entidad"
        if "proveedor" in t:
            return "editar_entidad"

    # Prioridad 3: Consultas
    if es_intencion_registro(texto):
        return None

    if intencion == Intencion.INVENTARIO:
        return "consultar_inventario"

    if intencion == Intencion.HISTORIAL:
        return "consultar_resumen_hoy"

    if intencion in (Intencion.CLIENTE, Intencion.CLIENTE_NUEVO):
        # Si es CLIENTE_NUEVO, nunca forzar consulta - dejar que el LLM registre
        if intencion == Intencion.CLIENTE_NUEVO:
            return None
        # Si es CLIENTE (no nuevo) y no es intención de registro, forzar consulta
        if not es_intencion_registro(texto):
            return "consultar_entidades"
        return None

    if intencion in (Intencion.PROVEEDOR, Intencion.PROVEEDOR_NUEVO):
        # Si es PROVEEDOR_NUEVO, nunca forzar consulta - dejar que el LLM registre
        if intencion == Intencion.PROVEEDOR_NUEVO:
            return None
        # Si es PROVEEDOR (no nuevo) y no es intención de registro, forzar consulta
        if not es_intencion_registro(texto):
            return "consultar_entidades"
        return None

    if intencion == Intencion.DESCONOCIDO:
        if es_intencion_registro(texto):
            return None

        if es_consulta_datos(texto):
            if "stock" in t or "inventario" in t or "café" in t or "cafe" in t:
                return "consultar_inventario"
            if "cliente" in t:
                return "consultar_entidades"
            if "proveedor" in t:
                return "consultar_entidades"
            if "hoy" in t or "historial" in t or "qué hice" in t or "qué registré" in t:
                return "consultar_resumen_hoy"

    return None
