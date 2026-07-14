"""
Tests del parser de entidades (cantidad, precio, mes/año).
"""

from agent.parser import parsear_mensaje


def test_extraer_cantidad_simple():
    e = parsear_mensaje("50 kg de café")
    assert e.cantidad == 50.0


def test_extraer_cantidad_con_unidad():
    e = parsear_mensaje("vendí 25 kilos")
    assert e.cantidad == 25.0


def test_extraer_cantidad_decimal():
    e = parsear_mensaje("son 12.5 kg")
    assert e.cantidad == 12.5


def test_extraer_precio_dolar():
    e = parsear_mensaje("a $20 el kilo")
    assert e.precio == 20.0


def test_extraer_precio_numero():
    e = parsear_mensaje("precio 18 dólares")
    assert e.precio == 18.0


def test_extraer_precio_con_coma():
    e = parsear_mensaje("a $15,50")
    assert e.precio == 15.5


def test_extraer_mes_anio_formato_numerico():
    e = parsear_mensaje("reporte 06/2026")
    assert e.mes == 6
    assert e.anio == 2026


def test_extraer_mes_nombre():
    e = parsear_mensaje("reporte de junio 2026")
    assert e.mes == 6
    assert e.anio == 2026


def test_sin_datos_devuelve_none():
    e = parsear_mensaje("hola bot")
    assert e.cantidad is None
    assert e.precio is None
    assert e.mes is None
    assert e.anio is None
