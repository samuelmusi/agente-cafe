"""
agent/parser.py
Extrae entidades estructuradas del mensaje del usuario.
Combina expresiones regulares para datos numéricos/fechas con
el modelo LLM para extracción semántica de nombres y entidades complejas.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ── Entidades ────────────────────────────────────────────────────────────────

@dataclass
class EntidadesExtraidas:
    """Resultado del parseo de un mensaje de usuario."""
    cantidad: Optional[float] = None
    precio: Optional[float] = None
    nombre_producto: Optional[str] = None
    nombre_cliente: Optional[str] = None
    nombre_proveedor: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    mes: Optional[int] = None
    anio: Optional[int] = None
    concepto: Optional[str] = None
    categoria_gasto: Optional[str] = None
    # Campos para compras y tostados (anti-alucinación)
    variedad: Optional[str] = None
    origen: Optional[str] = None
    tipo_tostado: Optional[str] = None
    # LOTE: identifica cada compra de café verde (requisito del negocio)
    lote: Optional[str] = None
    nombre_cafe: Optional[str] = None
    # Preferencias del cliente (opcionales al registrar)
    acidez: Optional[str] = None
    notas_sabor: Optional[str] = None
    extras: dict = field(default_factory=dict)


# ── Patrones de expresiones regulares ──────────────────────────────────────

_RE_CANTIDAD = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:kg|kl|kilos?|libras?|unidades?|bolsas?|paquetes?|sacos?)",
    re.IGNORECASE,
)
_RE_PRECIO = re.compile(
    r"\$\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*(?:dólares?|dolares?|usd|bs|\$\s*/\s*kg|el kilo|por kilo)",
    re.IGNORECASE,
)
_RE_MES_ANIO = re.compile(
    r"(?:mes\s+)?(\d{1,2})[/\-\s](\d{4})",
)
_RE_ANIO_SOLO = re.compile(r"\b(202\d)\b")
_RE_TELEFONO = re.compile(
    r"(?:teléfono|telefono|celular|tel|phone)?\s*:?\s*(\+?\d[\d\s\-\.]{4,14}\d)",
    re.IGNORECASE,
)
_RE_DIRECCION = re.compile(
    r"(?:dirección|direccion|direcion|ubicación|ubicacion|domicilio)\s*(?:nueva|nuevo)?\s*:?\s*([^,\n]+?)(?=\s+(?:dirección|direccion|direcion|ubicación|ubicacion|domicilio|telefono|teléfono|celular|numero|número)|\s*[,;]|$)",
    re.IGNORECASE,
)

# Palabras que nunca son un nombre real de persona/negocio (verbos, artículos, relleno).
# Sirve para NO registrar basura como "Registra", "que necesitas", "crear", etc.
_FILLER_WORDS = {
    "registra", "registrar", "registral", "registrame", "registre", "registro",
    "crear", "crea", "cree", "agregar", "agrega", "añadir", "añade", "anadir",
    "quiero", "quiere", "quieres", "necesito", "necesitas", "necesita", "hay",
    "tengo", "tienes", "dame", "da", "pon", "ponle", "coloca", "cambia", "cambias",
    "cambiar", "modifica", "modificas", "modificar", "edita", "editas", "editar",
    "actualiza", "actualizas", "actualizar", "elimina", "eliminas", "eliminar",
    "borra", "borrar", "quita", "quitar", "remueve", "remover",
    # Interjecciones y muletillas de inicio
    "ok", "okey", "oké", "vale", "bueno", "bien", "listo", "dale", "ya", "perfecto",
    "nuevo", "nueva", "nuevos", "nuevas", "un", "una", "unos", "unas",
    "este", "esta", "estos", "estas", "ese", "esa", "esos", "esas", "eso", "esto",
    "el", "la", "los", "las", "a", "al", "de", "del", "que", "y", "o", "u",
    "es", "son", "su", "sus", "mi", "mis", "como", "para", "por", "se", "le",
    "en", "con", "entre", "hasta", "desde", "sin", "sobre", "nombre", "lote",
    "alguien", "alguno", "algun", "cliente", "clientes", "proveedor", "proveedores",
    "persona", "gente", "muchacho", "muchacha", "señor", "señora",
    "el señor", "la señora", "el muchacho", "la muchacha",
    # Verbos de negocio y unidades (nunca nombres)
    "vendí", "vendi", "vender", "venta", "ventas", "vendiste",
    "compré", "compre", "comprar", "compra", "compras",
    "gasté", "gaste", "gasto", "gastos", "gastar",
    "tosté", "toste", "tostar", "tostado", "tostada", "tueste",
    "pagué", "pague", "pago", "pagos", "pagar", "cobré", "cobre", "cobrar",
    "kilo", "kilos", "kg", "libra", "libras", "unidad", "unidades",
    "bolsa", "bolsas", "saco", "sacos", "paquete", "paquetes",
    "dólares", "dolares", "usd", "pesos", "bs", "soles",
    "café", "cafe", "verde", "tostado", "tostada", "granos", "grano",
}

# Delimitadores que cortan la captura del nombre.
_RE_DELIM_NOMBRE = re.compile(
    r"[,;:()]|\b(?:con|telefono|teléfono|celular|tel|direccion|dirección|ubicacion|ubicación|domicilio|numero|número|num|su|sus|es|son|que|y|o|u|de|del|para|a|al|por|como|cliente|proveedor|donde|en)\b",
    re.IGNORECASE,
)

# Prefijos de acción al inicio ("registra a", "quiero registrar un nuevo", etc.)
_RE_PREFIJO_ACCION = re.compile(
    r"^(?:quiero|quiere|quieren|quisiera|quieres)?\s*(?:registra|registrar|registral|registrame|registre|registrarle|crear|crea|agregar|agrega|añadir|anadir|dar\s+de\s+alta|dame\s+de\s+alta|darme\s+de\s+alta)\b\s*",
    re.IGNORECASE,
)

_MESES_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}

# Variedades de café conocidas para extracción explícita
_VARIEDADES = ["arábica", "arabica", "robústa", "robusta", "geisha", "bourbon", "caturra", "typica", "castillo", "catuai"]

# Tipos de tostado conocidos
_TIPOS_TOSTADO = ["claro", "medio", "oscuro", "intenso", "extraóscuro", "extra oscuro", "city", "full city", "french", "italian"]


def normalizar_tipo_tostado(tipo: Optional[str]) -> Optional[str]:
    """Normaliza el tipo de tostado a los valores estándar del negocio.
    "intenso" es lo mismo que "oscuro"."""
    if not tipo:
        return None
    t = tipo.strip().lower()
    if t == "intenso":
        return "oscuro"
    return t

# Lote: "lote 2", "lote 2 amanecer", "lote 1", "(lote 2, amanecer)"
_RE_LOTE = re.compile(r"lote\s+([a-z0-9]+)", re.IGNORECASE)
_RE_LOTE_NOMBRE = re.compile(r"lote\s+[a-z0-9]+\s*,?\s+([a-záéíóúñ]+)", re.IGNORECASE)

# Palabras que nunca son nombre de café ni de lote
_NOMBRE_NO_CAFE = {
    "de", "del", "la", "el", "los", "las", "con", "a", "para", "del", "por", "que",
    "kg", "kilos", "kilo", "cafe", "café", "verde", "tostado", "en", "al", "mas", "más",
    "compra", "compre", "compré", "a", "años", "otra", "otro", "lote",
}


def _extraer_mes_anio(texto: str) -> tuple[Optional[int], Optional[int]]:
    """Extrae mes y año del texto (formato MM/YYYY, MM-YYYY, MM YYYY o nombre de mes)."""
    match = _RE_MES_ANIO.search(texto)
    if match:
        return int(match.group(1)), int(match.group(2))

    texto_lower = texto.lower()
    mes_encontrado = None
    for nombre, num in _MESES_ES.items():
        if nombre in texto_lower:
            mes_encontrado = num
            break

    anio_match = _RE_ANIO_SOLO.search(texto)
    anio_encontrado = int(anio_match.group(1)) if anio_match else None

    return mes_encontrado, anio_encontrado


def _extraer_numero(texto: str, excluir_mes_anio: bool = True) -> Optional[float]:
    """Extrae el primer número del texto que parezca una cantidad con unidad."""
    if excluir_mes_anio:
        texto_limpio = re.sub(r'\b\d{1,2}[\s/-]\d{4}\b', '', texto)
    else:
        texto_limpio = texto

    match = _RE_CANTIDAD.search(texto_limpio)
    if match:
        valor = match.group(1)
        return float(valor.replace(",", "."))
    return None


def _extraer_precio(texto: str) -> Optional[float]:
    """Extrae el primer precio mencionado en el texto."""
    match = _RE_PRECIO.search(texto)
    if match:
        valor = match.group(1) or match.group(2)
        return float(valor.replace(",", "."))
    return None


def es_nombre_plausible(nombre: Optional[str]) -> bool:
    """True si el texto parece un nombre real (no un verbo/filler/relleno)."""
    if not nombre:
        return False
    palabras = re.split(r"\s+", nombre.strip())
    if not palabras:
        return False
    primera = palabras[0].lower().strip(".,;:")
    if primera in _FILLER_WORDS:
        return False
    if len(primera) < 2:
        return False
    return True


def _limpiar_telefono(raw: str) -> str:
    """Normaliza un teléfono: solo dígitos (y '+' inicial si aplica)."""
    s = raw.strip()
    if s.startswith("+"):
        return "+" + re.sub(r"\D", "", s)
    return re.sub(r"\D", "", s)


def _extraer_telefono(texto: str) -> Optional[str]:
    """Extrae un teléfono: prefiere el que sigue a 'teléfono/tel/número', si no
    captura el primer número de 6+ dígitos (los teléfonos locales tienen 6-11)."""
    match = re.search(
        r"(?:tel[é]?fono|celular|tel|num(?:ero)?|número)\s*[:.#]?\s*(\+?\d[\d\s\-\.]{4,14}\d)",
        texto,
        re.IGNORECASE,
    )
    if match:
        tel = _limpiar_telefono(match.group(1))
        if len(tel) >= 6:
            return tel

    for m in re.finditer(r"(?<![$\w])(\d[\d\s\-\.]{4,14}\d)(?!\w)", texto):
        tel = _limpiar_telefono(m.group(1))
        if 6 <= len(tel) <= 15:
            return tel
    return None


def _extraer_direccion(texto: str) -> Optional[str]:
    """Extrae una dirección/ubicación."""
    direccion = None
    matches = list(_RE_DIRECCION.finditer(texto))
    if matches:
        # Usar la ÚLTIMA mención: "edita la dirección del proveedor Luis y coloca
        # en su dirección bolivar" -> el valor es "bolivar", no todo lo anterior.
        direccion = matches[-1].group(1).strip()
    else:
        # Sin palabra clave: si hay teléfono, tomar lo que sigue hasta 'como'.
        m_tel = re.search(r"(\d[\d\s\-\.]{4,14}\d)", texto)
        if m_tel:
            resto = texto[m_tel.end():]
            resto = re.sub(r"\s+como\s+(?:cliente|proveedor)\b.*$", "", resto, flags=re.IGNORECASE)
            resto = resto.strip(" ,;:.")
            if resto and any(ch.isalpha() for ch in resto):
                direccion = resto

    if not direccion:
        return None

    # Quitar sufijos " como cliente/proveedor" en cualquier rama
    # ("direccion maracaybo como proveedor" -> "maracaybo").
    direccion = re.sub(
        r"\s+como\s+(?:cliente|proveedor)\b.*$", "", direccion, flags=re.IGNORECASE
    )

    # Cortar la dirección en marcadores de preferencias del cliente
    # ("Maracay y prefiere tostado medio, acidez baja" -> "Maracay").
    direccion = re.split(
        r"\s+(?:y\s+)?(?:prefiere|prefiero|le\s+gusta|me\s+gusta|le\s+encanta|"
        r"gusta\s+el|tipo\s+de\s+tostado|acidez|nota\s+de\s+sabor|notas?\b)",
        direccion,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]

    # Limpiar: quitar "es/en/su/de/del" iniciales ("es maracay" -> "maracay"),
    # pero conservar artículos que pueden ser parte del nombre ("la pica").
    direccion = re.sub(
        r"^(?:es|en|mi|su|de|del|y|o|a|al|ubicacion|ubicación|direccion|dirección|direcion)\s+",
        "",
        direccion,
        flags=re.IGNORECASE,
    )
    direccion = re.sub(r"^(?:es|en|mi|su|de|del)\s+", "", direccion, flags=re.IGNORECASE)
    direccion = direccion.strip(" ,;:.¡!¿?")
    return direccion or None


def _extraer_nombre(texto: str, tipo: str) -> Optional[str]:
    """Extrae el nombre de un cliente/proveedor que se pide registrar.
    Es robusto: ignora verbos de acción ('registra a X' -> X) y relleno
    ('quiero un nuevo cliente que necesitas' -> None, hay que preguntar)."""

    # --- Patrones semánticos por tipo (ventas/compras con preposición) ---
    if tipo == "cliente":
        m = re.search(
            r"(?:vend[íi]|venta)\s+.*?\b(?:a|para)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
            texto,
            re.IGNORECASE,
        )
        if m:
            nombre = m.group(1).strip(".,;:")
            if es_nombre_plausible(nombre):
                return nombre
    elif tipo == "proveedor":
        m = re.search(
            r"(?:compr[ée]|compra|comprando)\s+.*?\b(?:a|con)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
            texto,
            re.IGNORECASE,
        )
        if m:
            nombre = m.group(1).strip(".,;:")
            if es_nombre_plausible(nombre):
                return nombre

    # --- Registro puro: "registra a X como cliente" ---
    t = texto

    # 1) Quitar prefijos de acción: "registra a", "quiero registrar un nuevo", etc.
    t = _RE_PREFIJO_ACCION.sub("", t)

    # 2) Quitar determinantes/relleno al inicio, repetidamente.
    while True:
        m = re.match(
            r"^(?:este|esta|estos|estas|ese|esa|esos|esas|eso|esto|un|una|unos|unas|el|la|los|las|nuevo|nueva|nuevos|nuevas|a|al|de|del|para|como|cliente|proveedor|y|o|u|es|son|se|le|al|siguiente)\s+",
            t,
            re.IGNORECASE,
        )
        if m:
            t = t[m.end():]
        else:
            break

    # 3) Quitar sufijos "como cliente/proveedor ...".
    t = re.sub(r"\s+como\s+(?:cliente|proveedor)\b.*$", "", t, flags=re.IGNORECASE)

    # 4) Cortar por delimitadores (números, comas, 'con', 'telefono', 'que', etc.)
    chunk = _RE_DELIM_NOMBRE.split(t)[0]

    # 5) Quitar números y símbolos.
    chunk = re.sub(r"[\d\W]+", " ", chunk)

    palabras = [p for p in chunk.split() if p]
    # Descartar palabras de relleno al inicio ("que necesitas" -> nada).
    while palabras and palabras[0].lower() in _FILLER_WORDS:
        palabras.pop(0)
    if not palabras:
        return None

    nombre = " ".join(palabras[:3]).strip(" .,;:")
    if not es_nombre_plausible(nombre):
        return None
    return nombre


def parsear_mensaje(texto: str) -> EntidadesExtraidas:
    """Extrae entidades estructuradas del mensaje del usuario."""
    entidades = EntidadesExtraidas()

    entidades.mes, entidades.anio = _extraer_mes_anio(texto)
    entidades.cantidad = _extraer_numero(texto, excluir_mes_anio=True)
    entidades.precio = _extraer_precio(texto)

    # Extraer teléfono si existe (robusto: acepta números locales de 6+ dígitos)
    entidades.telefono = _extraer_telefono(texto)

    # Extraer dirección si existe
    entidades.direccion = _extraer_direccion(texto)

    texto_lower = texto.lower()
    if "compr" in texto_lower or "proveedor" in texto_lower:
        # Patrón fuerte: "al proveedor X", "del proveedor X", "proveedor X"
        # (evita que "lote", "oda" o la cantidad se tomen como proveedor).
        m_prov = re.search(
            r"\b(?:al|del|el|de|con|a)\s+proveedor\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
            texto,
            re.IGNORECASE,
        )
        if not m_prov:
            m_prov = re.search(
                r"\bproveedor\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,30})",
                texto,
                re.IGNORECASE,
            )
        if m_prov:
            candidato = m_prov.group(1).strip(".,;:")
            if es_nombre_plausible(candidato):
                entidades.nombre_proveedor = candidato
            else:
                entidades.nombre_proveedor = _extraer_nombre(texto, "proveedor")
        else:
            entidades.nombre_proveedor = _extraer_nombre(texto, "proveedor")
    elif "vend" in texto_lower or "vent" in texto_lower or "cliente" in texto_lower:
        entidades.nombre_cliente = _extraer_nombre(texto, "cliente")

    # Extraer variedad de café explícitamente mencionada
    for variedad in _VARIEDADES:
        if variedad in texto_lower:
            entidades.variedad = variedad.capitalize()
            break

    # Extraer tipo de tostado explícitamente mencionado
    for tostado in _TIPOS_TOSTADO:
        if tostado in texto_lower:
            entidades.tipo_tostado = tostado
            break
    # "intenso" = "oscuro" (mismo tipo de tostado).
    if entidades.tipo_tostado:
        entidades.tipo_tostado = normalizar_tipo_tostado(entidades.tipo_tostado)

    # Extraer acidez preferida (cliente): "acidez media", "acidez baja"
    match_acidez = re.search(r"acidez\s+([a-záéíóúñ]{3,20})", texto, re.IGNORECASE)
    if match_acidez:
        candidato = match_acidez.group(1).strip().lower()
        if candidato not in _NOMBRE_NO_CAFE and len(candidato) > 2:
            entidades.acidez = match_acidez.group(1).strip()

    # Extraer nota(s) de sabor preferida (cliente): "nota de sabor chocolate",
    # "notas a caramelo", "nota chocolate y caramelo".
    match_sabor = re.search(
        r"(?:notas?\s+(?:de\s+sabor|de\s+|a\s+|a\s+sabor)?|sabor\s+(?:a\s+)?)\s*([a-záéíóúñ]{3,20}(?:\s+[a-záéíóúñ]{3,20}){0,2})",
        texto,
        re.IGNORECASE,
    )
    if match_sabor:
        candidato_sabor = match_sabor.group(1).strip().lower()
        palabras_sabor = [p for p in candidato_sabor.split() if p not in _NOMBRE_NO_CAFE]
        if palabras_sabor:
            entidades.notas_sabor = " ".join(palabras_sabor[:3])

    # Extraer LOTE de café verde (ej: "lote 2", "lote 2 amanecer")
    match_lote = _RE_LOTE.search(texto)
    if match_lote:
        entidades.lote = match_lote.group(1).strip().rstrip(",.;:")
        match_nombre = _RE_LOTE_NOMBRE.search(texto)
        if match_nombre:
            candidato = match_nombre.group(1).strip().lower()
            if candidato not in _NOMBRE_NO_CAFE and len(candidato) > 1:
                entidades.nombre_cafe = match_nombre.group(1).strip()

    # Si no hay "lote N" pero el usuario habla de comprar y menciona un nombre tras "café",
    # capturarlo como nombre del café (ej: "café amanecer").
    if not entidades.nombre_cafe and ("compr" in texto_lower or "tost" in texto_lower):
        match_nombre_cafe = re.search(
            r"(?:caf[eé]|verde)\s+(?:de\s+)?([a-záéíóúñ]{3,20})",
            texto,
            re.IGNORECASE,
        )
        if match_nombre_cafe:
            candidato = match_nombre_cafe.group(1).strip().lower()
            if candidato not in _NOMBRE_NO_CAFE:
                entidades.nombre_cafe = match_nombre_cafe.group(1).strip()

    # Extraer origen (país/región) usando patrón simple tras "de" o "origen"
    match_origen = re.search(
        r'(?:origen|de\s+)([A-ZÁÉÍÓÚÑa-záéíóúñ]{3,30})',
        texto,
        re.IGNORECASE,
    )
    if match_origen:
        candidato = match_origen.group(1).strip()
        # Evitar falsos positivos con palabras comunes
        palabras_excluir = {"café", "verde", "tostado", "kilo", "kilogramo", "proveedor", "cliente", "que", "con", "los", "las", "del"}
        if candidato.lower() not in palabras_excluir and len(candidato) > 2:
            entidades.origen = candidato.capitalize()

    logger.debug(
        "Entidades extraídas → cantidad: %s | precio: %s | cliente: %s | proveedor: %s | tel: %s | dir: %s | variedad: %s | origen: %s | tipo_tostado: %s | lote: %s | nombre_cafe: %s | acidez: %s | notas_sabor: %s",
        entidades.cantidad, entidades.precio, entidades.nombre_cliente, entidades.nombre_proveedor,
        entidades.telefono, entidades.direccion, entidades.variedad, entidades.origen,
        entidades.tipo_tostado, entidades.lote, entidades.nombre_cafe,
        entidades.acidez, entidades.notas_sabor
    )
    return entidades


__all__ = ["EntidadesExtraidas", "parsear_mensaje"]
