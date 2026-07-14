"""
check_schema.py
Verifica conectividad básica con cada tabla de Supabase que usa AgenteCafe.
Hace un SELECT * LIMIT 1 contra cada tabla; si responde 200, existe y es accesible.

Uso:
    python check_schema.py

Nota: PostgREST (REST de Supabase) NO permite consultar information_schema
directamente desde el cliente. Para ver columnas completas, abre el panel de
Supabase o usa un cliente SQL como DBeaver/psql.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")
sys.path.insert(0, str(ROOT_DIR))

from database.supabase_client import get_client, init_supabase  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
)
logger = logging.getLogger(__name__)

TABLAS_A_VERIFICAR = [
    "lotes_tostado",
    "cafe_tostado",
    "cafe_verde",
    "proveedores",
    "categorias_gasto",
    "tipos_gasto",
    "clientes",
    "ventas",
    "ventas_detalle",
    "compras",
    "compras_detalle",
    "gastos",
    "pagos",
    "periodos_contables",
    "entradas_cafe_verde",
    "salidas_cafe_tostado",
    "tipos_tostado",
    "tamanos_grano",
    "tipos_presentacion",
    "categorias_tostado",
]


def main() -> None:
    init_supabase()
    db = get_client()

    disponibles = []
    faltantes = []

    for tabla in TABLAS_A_VERIFICAR:
        try:
            resp = db.table(tabla).select("*").limit(1).execute()
            disponibles.append(tabla)
            filas = len(resp.data)
            logger.info("✓ %-30s (accesible, %d fila(s) en muestra)", tabla, filas)
        except Exception as exc:
            faltantes.append((tabla, str(exc)))
            logger.error("✗ %-30s — %s", tabla, exc)

    print("\n" + "=" * 60)
    print(f"Tablas accesibles: {len(disponibles)}/{len(TABLAS_A_VERIFICAR)}")
    if faltantes:
        print(f"Faltantes o inaccesibles: {len(faltantes)}")
        for tabla, err in faltantes:
            print(f"  • {tabla}: {err[:100]}")
    else:
        print("✓ Todas las tablas están operativas.")
    print("=" * 60)

    if faltantes:
        sys.exit(1)


if __name__ == "__main__":
    main()
