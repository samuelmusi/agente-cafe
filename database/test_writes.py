"""
database/test_writes.py
Smoke test rápido para verificar operaciones de escritura contra Supabase.
Ejecutar solo en entorno de desarrollo:
    python -m database.test_writes
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
sys.path.insert(0, str(ROOT_DIR))

from database import queries  # noqa: E402
from database.models import ClienteCreate  # noqa: E402
from database.supabase_client import get_client, init_supabase  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
)
logger = logging.getLogger(__name__)


def run_tests() -> None:
    logger.info("=== AgenteCafe — Smoke test de escrituras ===")
    init_supabase()
    db = get_client()

    # 1. Crear cliente de prueba
    logger.info("Creando cliente de prueba...")
    try:
        payload = ClienteCreate(
            nombre="Cliente Test S.A.",
            telefono="0987654321",
            email="test@client.com",
            direccion="Calle de Prueba 123",
            precio_habitual_kg=12.50,
        )
        cliente = queries.crear_cliente(payload)
        logger.info("✓ Cliente creado: %s", cliente["id"])
    except Exception as exc:
        logger.error("✗ Error creando cliente: %s", exc)

    # 2. Listar productos (cafe_tostado)
    logger.info("Listando productos (cafe_tostado)...")
    try:
        productos = queries.listar_productos()
        logger.info("✓ %d productos en inventario", len(productos))
        for p in productos:
            logger.info("  • %s — %.2f kg", p["nombre"], float(p["stock"]))
    except Exception as exc:
        logger.error("✗ Error listando productos: %s", exc)

    logger.info("=== Smoke test completado ===")


if __name__ == "__main__":
    run_tests()
