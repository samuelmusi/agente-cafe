# ═══════════════════════════════════════════════════════════════════════════
# Dockerfile — AgenteCafe Web App v4.0
# Deploy en Railway/Render (detección automática) o cualquier host con Docker.
# El puerto se toma de la variable de entorno PORT (con fallback a 8000).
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

# ── Puerto expuesto (informativo; Render/Railway inyectan PORT) ────────────
EXPOSE 8000

# ── Health check (Railway/Render usan esto para verificar liveness) ────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD sh -c 'curl -f http://localhost:${PORT:-8000}/health || exit 1'

# ── Comando de inicio ──────────────────────────────────────────────────────
# Usa PORT si la plataforma lo define; si no, cae a 8000 (local).
# --workers 1: plan Free (512 MB RAM) — aumentar en plan pago.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --log-level info"]
