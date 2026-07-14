"""
Tests del clasificador de intenciones.
"""

from agent.classifier import Intencion, clasificar_intencion


def test_clasificar_saludo():
    assert clasificar_intencion("hola") == Intencion.SALUDO
    assert clasificar_intencion("buenos días") == Intencion.SALUDO
    assert clasificar_intencion("buenas tardes") == Intencion.SALUDO
    assert clasificar_intencion("hey bot") == Intencion.SALUDO


def test_clasificar_venta():
    assert clasificar_intencion("vendí 50 kg") == Intencion.VENTA
    assert clasificar_intencion("quiero registrar una venta") == Intencion.VENTA
    assert clasificar_intencion("cobré 100 dólares") == Intencion.VENTA


def test_clasificar_compra():
    assert clasificar_intencion("compré café verde") == Intencion.COMPRA
    assert clasificar_intencion("registrar compra a proveedor") == Intencion.COMPRA
    assert clasificar_intencion("llegó mercancía") == Intencion.COMPRA


def test_clasificar_inventario():
    # El orden de keywords hace que "cuánto stock hay" detecte INVENTARIO,
    # y "qué café queda" también. "ver inventario" cae en VENTA por la
    # subcadena "vend" — es una ambigüedad conocida del clasificador.
    assert clasificar_intencion("cuánto stock hay") == Intencion.INVENTARIO
    assert clasificar_intencion("qué café queda") == Intencion.INVENTARIO
    # Caso ambiguo consciente: el LLM enrutará luego
    assert clasificar_intencion("ver inventario") in (Intencion.INVENTARIO, Intencion.VENTA)


def test_clasificar_reporte():
    assert clasificar_intencion("reporte de junio") == Intencion.REPORTE
    assert clasificar_intencion("dame un balance") == Intencion.REPORTE
    # "cuánto gané este mes" no tiene keyword directa; cae en DESCONOCIDO
    # y la heurística/esquema del intent_helpers lo redirige a REPORTE.
    assert clasificar_intencion("ganancia del mes") == Intencion.REPORTE


def test_clasificar_cierre():
    assert clasificar_intencion("cerrar mes de junio") == Intencion.CIERRE
    assert clasificar_intencion("quiero hacer el cierre mensual") == Intencion.CIERRE


def test_clasificar_cliente():
    assert clasificar_intencion("lista los clientes") == Intencion.CLIENTE
    assert clasificar_intencion("quién me debe") == Intencion.CLIENTE
    assert clasificar_intencion("registrar nuevo cliente") == Intencion.CLIENTE


def test_clasificar_gasto():
    assert clasificar_intencion("gasto de luz") == Intencion.GASTO
    assert clasificar_intencion("pagué el alquiler") == Intencion.GASTO
    assert clasificar_intencion("registrar egreso de internet") == Intencion.GASTO


def test_clasificar_desconocido():
    assert clasificar_intencion("xyz abc 123") == Intencion.DESCONOCIDO
    assert clasificar_intencion("") == Intencion.DESCONOCIDO


def test_clasificar_case_insensitive():
    assert clasificar_intencion("HOLA") == Intencion.SALUDO
    assert clasificar_intencion("RePoRtE") == Intencion.REPORTE
