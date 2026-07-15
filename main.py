"""
main.py
Punto de entrada FastAPI — AgenteCafe Web App v2.0
Sirve la API del agente + Frontend estático integrado.
Sin WPPConnect. Sin WhatsApp. Todo por navegador.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from config.settings import settings
from database.supabase_client import init_supabase

# ── Routers del agente existentes (CRUD API) ────────────────────────────────
from actions.inventario import router as inventario_router
from actions.ventas import router as ventas_router
from actions.compras import router as compras_router
from actions.contabilidad import router as contabilidad_router
from actions.clientes import router as clientes_router
from actions.cierre_mes import router as cierre_router

# ── Nuevo: Router del chat web ──────────────────────────────────────────────
from web.chat import router as chat_router

# ---------------------------------------------------------------------------
# Configuración de logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Ciclo de vida de la aplicación
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa recursos al arrancar y los libera al apagar."""
    logger.info("🚀 Iniciando %s v2.0 (Web App)...", settings.app_name)
    try:
        init_supabase()
        logger.info("✅ Conexión a Supabase establecida.")
    except Exception as exc:
        logger.error("❌ No se pudo conectar a Supabase: %s", exc, exc_info=True)
        raise

    logger.info("🌐 Interfaz web disponible en http://0.0.0.0:8000")
    yield
    logger.info("🛑 Apagando %s.", settings.app_name)


# ---------------------------------------------------------------------------
# Instancia principal de FastAPI
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.app_name,
    description=(
        "Agente administrativo IA para tostadora de café. "
        "Interfaz web integrada + API REST completa."
    ),
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middlewares
# ---------------------------------------------------------------------------
# En producción, se recomienda definir CORS_ORIGINS explícitamente.
# Si está vacío, se permite cualquier origen (modo desarrollo).
_cors_origins = settings.cors_origins or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Routers de la API REST (CRUD existente — se mantienen para integración)
# ---------------------------------------------------------------------------
app.include_router(inventario_router, prefix="", tags=["Inventario"])
app.include_router(ventas_router, prefix="", tags=["Ventas"])
app.include_router(compras_router, prefix="", tags=["Compras"])
app.include_router(contabilidad_router, prefix="", tags=["Contabilidad"])
app.include_router(clientes_router, prefix="", tags=["Clientes"])
app.include_router(cierre_router, prefix="", tags=["Cierre de Mes"])

# ── Nuevo: Router del chat web (/api/chat, /api/history) ───────────────────
app.include_router(chat_router)

# ── Archivos estáticos (JS, CSS, imágenes) ─────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------------------------------------------------------------------------
# Rutas web
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
async def root():
    """Sirve la interfaz web principal del agente."""
    return FileResponse("static/index.html")


@app.get("/health", summary="Estado del servicio", tags=["Sistema"])
async def health_check():
    """Health check para Railway / Render / Docker."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": "2.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "debug": settings.debug,
    }


# ---------------------------------------------------------------------------
# Punto de entrada para desarrollo local
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )
