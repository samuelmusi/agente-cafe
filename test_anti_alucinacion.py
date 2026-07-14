"""
Script de prueba para verificar el comportamiento anti-alucinación del agente.
Prueba diferentes escenarios para asegurar que el agente usa datos reales de la BD.
"""

import requests
import json
import sys

# Configurar encoding para Windows
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE_URL = "http://localhost:8000"

def test_chat(mensaje):
    """Envía un mensaje al chat y devuelve la respuesta."""
    response = requests.post(f"{BASE_URL}/api/chat", json={"mensaje": mensaje})
    if response.status_code == 200:
        return response.json()
    else:
        return {"error": response.status_code, "detail": response.text}

def print_test(nombre_test, mensaje, respuesta):
    """Imprime el resultado de un test."""
    print(f"\n{'='*60}")
    print(f"TEST: {nombre_test}")
    print(f"{'='*60}")
    print(f"Mensaje: {mensaje}")
    print(f"\nRespuesta del agente:")
    print(respuesta.get("respuesta", "Error"))
    print(f"\nIntención detectada: {respuesta.get('intencion', 'N/A')}")

def main():
    print("Pruebas Anti-Alucinacion - AgenteCafe")
    print("="*60)
    
    # Test 1: Consultar clientes (debe usar herramienta de lectura)
    print_test(
        "Consulta de clientes",
        "cuantos clientes tengo",
        test_chat("cuantos clientes tengo")
    )
    
    # Test 2: Consultar inventario (debe usar herramienta de lectura)
    print_test(
        "Consulta de inventario",
        "que stock tengo",
        test_chat("que stock tengo")
    )
    
    # Test 3: Consultar deuda de cliente (debe usar herramienta de lectura)
    print_test(
        "Consulta de deuda",
        "cuanto me debe Juan",
        test_chat("cuanto me debe Juan")
    )
    
    # Test 4: Intento de registro sin datos (debe pedir esquema primero)
    print_test(
        "Registro de cliente sin datos",
        "quiero registrar un cliente",
        test_chat("quiero registrar un cliente")
    )
    
    # Test 5: Consultar ventas (debe usar herramienta de lectura)
    print_test(
        "Consulta de ventas",
        "muestrame las ventas de este mes",
        test_chat("muestrame las ventas de este mes")
    )
    
    # Test 6: Intento de venta con datos incompletos (debe validar)
    print_test(
        "Venta sin datos suficientes",
        "vender cafe",
        test_chat("vender cafe")
    )
    
    print("\n" + "="*60)
    print("Pruebas completadas")
    print("="*60)

if __name__ == "__main__":
    main()
