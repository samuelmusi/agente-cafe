import os
import sys
from dotenv import load_dotenv

# Load .env file
load_dotenv("c:/Users/Usuario/OneDrive/Escritorio/agente-cafe/.env")

# Add project root to sys.path to import modules
sys.path.append("c:/Users/Usuario/OneDrive/Escritorio/agente-cafe")

from database.supabase_client import init_supabase, get_client
from database import queries
from database.models import ClienteCreate

def run_tests():
    init_supabase()
    db = get_client()
    
    print("--- Running Writes Test (ASCII) ---")
    
    # 1. Try to create a test client
    print("Testing client creation...")
    try:
        payload = ClienteCreate(
            nombre="Cliente Test S.A.",
            telefono="0987654321",
            email="test@client.com",
            direccion="Calle de Prueba 123",
            precio_habitual_kg=12.50
        )
        cliente = queries.crear_cliente(payload)
        print(f"SUCCESS: Created client ID: {cliente['id']}")
    except Exception as e:
        print(f"FAILED: to create client: {e}")
        
    # 2. Try to list products (cafe_tostado)
    print("Testing listing products (cafe_tostado)...")
    try:
        productos = queries.listar_productos()
        print(f"SUCCESS: Retrieved {len(productos)} products.")
        for p in productos:
            print(f"  - {p['nombre']}: stock {p['stock']} kg")
    except Exception as e:
        print(f"FAILED: to list products: {e}")

if __name__ == "__main__":
    run_tests()
