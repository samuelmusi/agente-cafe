"""
Test específico para registrar un cliente con datos completos.
"""

import requests
import sys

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

def main():
    print("Test Registro de Cliente - Datos Completos")
    print("="*60)
    
    # Paso 1: Pedir esquema
    print("\n--- Paso 1: Pedir registro de cliente ---")
    respuesta1 = test_chat("quiero registrar un cliente")
    print(f"Respuesta: {respuesta1.get('respuesta', 'Error')}")
    
    # Paso 2: Enviar datos del cliente
    print("\n--- Paso 2: Enviar datos del cliente ---")
    datos_cliente = """Nombre: samuel carias
Telefono: 0627181829
Email: samu@gmail.com
Direccion: la pica
RUC: 8383030
Tipo tostado: intenso
Precio habitual: 12
Credito autorizado: si
Limite credito: 12
Notas: el mejor cafe
Notas sabor: cafe lindo
Acidez: media
Cuerpo: ligero"""
    
    respuesta2 = test_chat(datos_cliente)
    print(f"Respuesta: {respuesta2.get('respuesta', 'Error')}")
    
    # Paso 3: Confirmar registro
    print("\n--- Paso 3: Confirmar registro ---")
    respuesta3 = test_chat("si, registrar")
    print(f"Respuesta: {respuesta3.get('respuesta', 'Error')}")
    
    print("\n" + "="*60)
    print("Test completado")
    print("="*60)

if __name__ == "__main__":
    main()
