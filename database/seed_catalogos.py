"""
database/seed_catalogos.py
Script idempotente para sembrar catálogos iniciales en Supabase.
Ejecutar una sola vez al inicializar el proyecto:
    python -m database.seed_catalogos
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Cargar .env desde la raíz del proyecto (independiente del CWD)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

# Asegurar que podemos importar módulos del proyecto
sys.path.insert(0, str(ROOT_DIR))

from supabase import Client, create_client  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
)
logger = logging.getLogger(__name__)


def _get_db() -> Client:
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_key = (
        os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_KEY")
    )
    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Faltan credenciales de Supabase. Define SUPABASE_URL y "
            "SUPABASE_SERVICE_KEY (o SUPABASE_KEY) en .env"
        )
    return create_client(supabase_url, supabase_key)


def _upsert_nombre(db: Client, tabla: str, nombre: str, descripcion: str) -> None:
    """Inserta o actualiza un registro por nombre (idempotente)."""
    try:
        db.table(tabla).upsert(
            {"nombre": nombre, "descripcion": descripcion},
            on_conflict="nombre",
        ).execute()
        logger.info("  ✓ %s → %s", tabla, nombre)
    except Exception as exc:  # pragma: no cover
        logger.error("  ✗ Error en %s/%s: %s", tabla, nombre, exc)


def seed_catalogos() -> None:
    db = _get_db()

    logger.info("Sembrando catálogos base en Supabase...")

    # 1. Tipos de tostado
    for nombre in ("Ligero", "Medio", "Oscuro"):
        _upsert_nombre(db, "tipos_tostado", nombre, f"Tueste tipo {nombre}")

    # 2. Tamaños de grano
    for nombre in ("Grande", "Mediano", "Pequeño"):
        _upsert_nombre(db, "tamanos_grano", nombre, f"Grano {nombre}")

    # 3. Tipos de presentación
    for nombre in ("Grano", "Molido", "Ambos"):
        _upsert_nombre(db, "tipos_presentacion", nombre, f"Presentación en {nombre}")

    # 4. Categorías de tostado
    for nombre in ("Sin Seleccionar", "PT", "Descarte"):
        _upsert_nombre(db, "categorias_tostado", nombre, f"Categoría: {nombre}")

    # 5. Tipos de gasto
    for nombre in ("Fijo", "Variable"):
        _upsert_nombre(db, "tipos_gasto", nombre, f"Tipo de gasto {nombre}")

    # Necesitamos los IDs de tipos_gasto para los siguientes registros
    tipos_gasto_map: dict[str, str] = {}
    resp = db.table("tipos_gasto").select("id, nombre").execute()
    for row in resp.data or []:
        tipos_gasto_map[row["nombre"]] = row["id"]

    # 6. Categorías de gasto (requieren tipo_gasto_id)
    categorias_gasto = [
        ("Servicios", "Variable", "Luz, agua, internet, etc."),
        ("Empaque", "Variable", "Bolsas de café, etiquetas, etc."),
        ("Materia Prima", "Variable", "Compra de café verde u otros insumos."),
        ("Alquiler", "Fijo", "Alquiler del local o galpón."),
        ("Sueldos", "Fijo", "Pago de nómina de personal."),
        ("Otros", "Variable", "Otros gastos no categorizados."),
    ]

    for nombre, tipo, descripcion in categorias_gasto:
        tipo_id = tipos_gasto_map.get(tipo)
        if not tipo_id:
            logger.warning("  Saltando %s: falta ID de tipo %s", nombre, tipo)
            continue

        # Verificar si ya existe (no hay unique constraint en nombre, usar insert guard)
        existe = db.table("categorias_gasto").select("id").eq("nombre", nombre).execute()
        if existe.data:
            logger.info("  ↻ Ya existe categoría_gasto: %s", nombre)
            continue

        try:
            db.table("categorias_gasto").insert(
                {"nombre": nombre, "tipo_gasto_id": tipo_id, "descripcion": descripcion}
            ).execute()
            logger.info("  ✓ categorias_gasto → %s", nombre)
        except Exception as exc:  # pragma: no cover
            logger.error("  ✗ Error creando %s: %s", nombre, exc)

    logger.info("Catálogos sembrados exitosamente.")


if __name__ == "__main__":
    seed_catalogos()
