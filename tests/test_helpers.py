"""
Tests de las utilidades (formato moneda, fechas, meses).
"""

import pytest
from datetime import date, datetime

from utils.helpers import formato_usd, formato_monto, formato_fecha, nombre_mes, truncar


def test_formato_usd_basico():
    assert formato_usd(1234.5) == "$1,234.50"


def test_formato_usd_cero():
    assert formato_usd(0) == "$0.00"


def test_formato_usd_negativo():
    assert formato_usd(-50.25) == "-$50.25"


def test_formato_usd_millon():
    assert formato_usd(1500000) == "$1,500,000.00"


def test_formato_monto_personalizado():
    assert formato_monto(100, "€") == "€100.00"
    assert formato_monto(100, "Bs.") == "Bs.100.00"


def test_formato_fecha_date():
    assert formato_fecha(date(2026, 7, 13)) == "13/07/2026"


def test_formato_fecha_datetime():
    assert formato_fecha(datetime(2026, 7, 13, 14, 30)) == "13/07/2026 14:30"


def test_formato_fecha_string():
    assert formato_fecha("2026-07-13") == "13/07/2026"


def test_formato_fecha_string_invalido_devuelve_original():
    assert formato_fecha("no-es-fecha") == "no-es-fecha"


def test_nombre_mes_valido():
    assert nombre_mes(1) == "Enero"
    assert nombre_mes(6) == "Junio"
    assert nombre_mes(12) == "Diciembre"


def test_nombre_mes_invalido():
    with pytest.raises(ValueError):
        nombre_mes(0)
    with pytest.raises(ValueError):
        nombre_mes(13)


def test_truncar_corto():
    assert truncar("hola", 100) == "hola"


def test_truncar_largo():
    texto = "x" * 100
    resultado = truncar(texto, 10)
    assert len(resultado) == 10
    assert resultado.endswith("...")
