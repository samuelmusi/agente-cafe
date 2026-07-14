# AGENTS.md — Notas para IAs y futuros contribuidores

Este documento define convenciones, trampas conocidas y reglas de seguridad
para cualquier agente de código (humano o IA) que trabaje en **AgenteCafe**.

---

## 🔐 Seguridad

- **NUNCA** subas el archivo `.env` al repositorio. Ya está en `.gitignore`
  pero si por error lo subes, **rota inmediatamente las claves**.
- Las claves de **Supabase** (especialmente `SUPABASE_SERVICE_KEY`) y la
  clave de **Groq** (`GROQ_API_KEY`) son secretos. Comprometerlas da acceso
  a la BD completa y al consumo de LLM.
- En producción define **SIEMPRE**:
  - `SECRET_KEY` (≥ 16 caracteres, aleatorio).
  - `CORS_ORIGINS` con la lista explícita de dominios permitidos.

## 🛠️ Convenciones de código

- **Sin comentarios** a menos que el usuario lo pida explícitamente.
- Python 3.11+. Tipado con type hints preferentemente.
- Async/await en endpoints; lógica bloqueante va a `run_in_executor`.
- Pydantic v2 para validación. Modelos en `database/models.py`.

## ⚙️ Variables de entorno requeridas

```env
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_KEY=<anon-key>
SUPABASE_SERVICE_KEY=<service-role-key>   # solo para scripts admin
GROQ_API_KEY=gsk_...
GROQ_MODEL=llama-3.1-8b-instant          # por defecto
APP_NAME=AgenteCafe
DEBUG=false
SECRET_KEY=<random-16+>
CORS_ORIGINS=https://mi-dominio.com      # opcional
```

## 🧱 Estructura de módulos

- `config/` — settings y system_prompt (única fuente de verdad del prompt).
- `agent/` — cerebro IA (classifier, parser, llm, tools, intent_helpers).
- `database/` — cliente Supabase, queries, modelos Pydantic, schema_info.
- `actions/` — routers REST (CRUD clásico, expuesto en `/docs`).
- `web/` — router del chat IA (`/api/chat`, `/api/history`).
- `utils/` — helpers puros (formato moneda, fechas, meses).
- `static/` — frontend (HTML + JS).

## ⚠️ Reglas anti-alucinación (NO TOCAR sin entender el sistema)

El sistema **fuerza** el uso de herramientas para CUALQUIER consulta de datos.
No agregues respuestas hardcodeadas a preguntas de negocio en
`agent/llm.py` — siempre debe ir vía tool.

Archivos clave de este flujo:
- `agent/intent_helpers.py:56` — `herramienta_lectura_forzada()` decide qué tool invocar.
- `agent/llm.py:498` — `generate_text()` ejecuta tool forzada según intención.
- `database/schema_info.py:155` — catálogo en vivo para evitar valores inventados.

## 🧪 Cómo probar

```bash
# Tests unitarios (no requieren BD real)
pytest -q

# Smoke test contra Supabase (requiere .env configurado)
python -m database.test_writes

# Sembrar catálogos base (idempotente)
python -m database.seed_catalogos

# Verificar integridad de tablas
python check_schema.py

# Probar chat manualmente
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
# Abre http://localhost:8000 → escribe "hola"

# Test programático del agente
python test_anti_alucinacion.py
python test_registro_cliente.py
```

## 🚫 Errores comunes

1. Rutas hardcodeadas tipo `c:/Users/...` — usa siempre `Path(__file__).resolve().parent`.
2. Importar `google-genai` — NO está en uso. Solo se usa `groq`.
3. Modelos Pydantic v1 vs v2: este proyecto usa **Pydantic v2**.

## 📦 Deploy

- Railway detecta el `Dockerfile` automáticamente.
- Define las variables de entorno en el Dashboard de Railway (no `.env`).
- Healthcheck: `GET /health` debe devolver `200 OK`.
