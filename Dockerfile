# ═══════════════════════════════════════════════════════════════════════════
# Dockerfile — AgenteCafe Web App v2.0
# Deploy en Railway (detección automática) o cualquier host con Docker.
# ═══════════════════════════════════════════════════════════════════════════

FROM python:3.11-slim

# ── Variables de entorno de build ──────────────────────────────────────────
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# ── Dependencias del sistema (mínimas) ─────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ── Instalar dependencias Python ───────────────────────────────────────────
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# ── Copiar código fuente ───────────────────────────────────────────────────
COPY . .

# ── Usuario no-root (seguridad) ────────────────────────────────────────────
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app
USER appuser

# ── Puerto expuesto ────────────────────────────────────────────────────────
EXPOSE 8000

# ── Health check (Railway usa esto para verificar liveness) ───────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# ── Comando de inicio ──────────────────────────────────────────────────────
# --workers 1: Railway Free plan (512 MB RAM) — aumentar en plan pago
CMD ["uvicorn", "main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--log-level", "info"]
