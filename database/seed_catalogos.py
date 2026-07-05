import os
import sys
from dotenv import load_dotenv

# Load .env file
load_dotenv("c:/Users/Usuario/OneDrive/Escritorio/agente-cafe/.env")

# Add project root to sys.path to import modules
sys.path.append("c:/Users/Usuario/OneDrive/Escritorio/agente-cafe")

from supabase import create_client

def seed():
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_key = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        print("Missing Supabase credentials in .env")
        return
        
    db = create_client(supabase_url, supabase_key)
    
    # 1. seed tipos_tostado
    print("Seeding 'tipos_tostado'...")
    tostados = ["Ligero", "Medio", "Oscuro"]
    for t in tostados:
        try:
            db.table("tipos_tostado").upsert({"nombre": t, "descripcion": f"Tostado tipo {t}"}, on_conflict="nombre").execute()
            print(f"  Upserted tostado: {t}")
        except Exception as e:
            print(f"  Error seeding tostado {t}: {e}")

    # 2. seed tamanos_grano
    print("Seeding 'tamanos_grano'...")
    granos = ["Grande", "Mediano", "Pequeño"]
    for g in granos:
        try:
            db.table("tamanos_grano").upsert({"nombre": g, "descripcion": f"Grano {g}"}, on_conflict="nombre").execute()
            print(f"  Upserted grano: {g}")
        except Exception as e:
            print(f"  Error seeding grano {g}: {e}")

    # 3. seed tipos_presentacion
    print("Seeding 'tipos_presentacion'...")
    presentaciones = ["Grano", "Molido", "Ambos"]
    for p in presentaciones:
        try:
            db.table("tipos_presentacion").upsert({"nombre": p, "descripcion": f"Presentación en {p}"}, on_conflict="nombre").execute()
            print(f"  Upserted presentacion: {p}")
        except Exception as e:
            print(f"  Error seeding presentacion {p}: {e}")

    # 4. seed categorias_tostado
    print("Seeding 'categorias_tostado'...")
    cat_tostados = ["Sin Seleccionar", "PT", "Descarte"]
    for ct in cat_tostados:
        try:
            db.table("categorias_tostado").upsert({"nombre": ct, "descripcion": f"Categoría tostado: {ct}"}, on_conflict="nombre").execute()
            print(f"  Upserted categoria tostado: {ct}")
        except Exception as e:
            print(f"  Error seeding categoria tostado {ct}: {e}")

    # 5. seed tipos_gasto
    print("Seeding 'tipos_gasto'...")
    gastos = ["Fijo", "Variable"]
    tipos_gasto_ids = {}
    for tg in gastos:
        try:
            resp = db.table("tipos_gasto").upsert({"nombre": tg, "descripcion": f"Gasto {tg}"}, on_conflict="nombre").execute()
            print(f"  Upserted tipo gasto: {tg}")
            if resp.data:
                tipos_gasto_ids[tg] = resp.data[0]["id"]
        except Exception as e:
            print(f"  Error seeding tipo gasto {tg}: {e}")
            
    # If ids are not returned because of upsert behavior, fetch them
    if not tipos_gasto_ids:
        try:
            resp = db.table("tipos_gasto").select("id, nombre").execute()
            for row in resp.data:
                tipos_gasto_ids[row["nombre"]] = row["id"]
        except Exception as e:
            print(f"  Error fetching tipo gasto IDs: {e}")

    # 6. seed categorias_gasto
    print("Seeding 'categorias_gasto'...")
    cat_gastos = [
        ("Servicios", "Variable", "Luz, agua, internet, etc."),
        ("Empaque", "Variable", "Bolsas de café, etiquetas, etc."),
        ("Materia Prima", "Variable", "Compra de café verde u otros insumos."),
        ("Alquiler", "Fijo", "Alquiler del local o galpón."),
        ("Sueldos", "Fijo", "Pago de nómina de personal."),
        ("Otros", "Variable", "Otros gastos no categorizados.")
    ]
    for name, type_name, desc in cat_gastos:
        type_id = tipos_gasto_ids.get(type_name)
        if not type_id:
            print(f"  Skipping {name}: ID for type {type_name} not found")
            continue
        try:
            # Use insert instead of upsert since no unique constraint on nombre
            existing = db.table("categorias_gasto").select("id").eq("nombre", name).execute()
            if existing.data:
                print(f"  Already exists: {name}")
                continue
            db.table("categorias_gasto").insert({
                "nombre": name,
                "tipo_gasto_id": type_id,
                "descripcion": desc
            }).execute()
            print(f"  Upserted categoria gasto: {name}")
        except Exception as e:
            print(f"  Error seeding categoria gasto {name}: {e}")

    print("Seeding complete.")

if __name__ == "__main__":
    seed()
