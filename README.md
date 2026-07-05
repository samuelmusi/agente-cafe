# ☕ AgenteCafe — Web App IA

**Asistente administrativo inteligente** para tostadora de café.  
Backend **Python + FastAPI** con interfaz web integrada, usando **Google Gemini 2.5 Flash** como cerebro y **Supabase** como base de datos. Deploy listo para **Railway**.

---

## 🗂️ Estructura del Proyecto

```
agente-cafe/
├── .env                        # Credenciales (NO subir a Git)
├── requirements.txt            # Dependencias (Python 3.11+)
├── Dockerfile                  # Para Railway / Docker
├── .dockerignore
├── supabase_schema.sql         # Ejecutar en Supabase para crear tablas
├── main.py                     # Punto de entrada FastAPI v2.0
├── config/
│   ├── settings.py             # Variables de entorno (sin WPPConnect)
│   └── system_prompt.py        # Prompt del agente Gemini
├── agent/
│   ├── llm.py                  # Gemini 2.5 Flash (SDK google-genai)
│   ├── classifier.py           # Clasificador de intenciones por keywords
│   └── parser.py               # Extracción de entidades (regex)
├── actions/                    # Routers CRUD de la API REST
│   ├── inventario.py
│   ├── ventas.py
│   ├── compras.py
│   ├── contabilidad.py
│   ├── clientes.py
│   └── cierre_mes.py
├── database/
│   ├── supabase_client.py
│   ├── models.py
│   └── queries.py
├── web/                        ← NUEVO: Capa web
│   ├── __init__.py
│   └── chat.py                 # POST /api/chat, GET /api/history
├── static/                     ← NUEVO: Frontend
│   ├── index.html              # Chat UI con Tailwind CDN
│   └── app.js                  # Lógica del chat
└── utils/
    └── helpers.py
```

---

## 🚀 Instalación y ejecución local

```bash
# 1. Crear entorno virtual
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar credenciales
# Edita .env con SUPABASE_URL, SUPABASE_KEY, GEMINI_API_KEY

# 4. Ejecutar servidor
python main.py
# O directamente:
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# 5. Abrir en navegador
# http://localhost:8000
```

---

## ⚙️ Variables de Entorno (.env)

| Variable | Descripción |
|----------|-------------|
| `SUPABASE_URL` | URL de tu proyecto Supabase |
| `SUPABASE_KEY` | Anon key de Supabase |
| `GEMINI_API_KEY` | API Key de Google AI Studio |
| `APP_NAME` | Nombre de la app (default: AgenteCafe) |
| `DEBUG` | `true` para desarrollo, `false` en producción |
| `SECRET_KEY` | Clave secreta de la app |

---

## 📡 Endpoints API

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/` | Interfaz web principal |
| `GET` | `/health` | Estado del servicio |
| `POST` | `/api/chat` | **Enviar mensaje al agente IA** |
| `GET` | `/api/history/{id}` | Historial de conversación |
| `DELETE` | `/api/history/{id}` | Limpiar historial |
| `GET` | `/stock` | Stock actual |
| `POST` | `/productos` | Crear producto |
| `GET` | `/clientes` | Listar clientes |
| `POST` | `/ventas` | Registrar venta |
| `GET` | `/ventas` | Listar ventas |
| `POST` | `/compras` | Registrar compra |
| `POST` | `/gastos` | Registrar gasto |
| `GET` | `/reporte/{mes}/{anio}` | Reporte mensual |
| `POST` | `/cierre-mes` | Cerrar período contable |
| `GET` | `/docs` | Swagger UI |

---

## 🤖 Flujo del Agente Web

```
Navegador → POST /api/chat
    │
    ├─ Clasificar intención (keywords: venta/compra/inventario/etc.)
    │
    ├─ Construir contexto real desde Supabase (stock, clientes, reportes...)
    │
    ├─ Generar respuesta con Gemini 2.5 Flash + contexto BD
    │
    └─ Devolver JSON → Frontend muestra respuesta
```

---

## 🚢 Deploy en Railway

1. Crear proyecto en [railway.app](https://railway.app)
2. Conectar repositorio GitHub
3. Railway detecta el `Dockerfile` automáticamente
4. Agregar variables de entorno en Railway Dashboard
5. ¡Deploy automático en cada push!

> **Nota:** El plan gratuito de Railway incluye 500 horas/mes. Para 24/7 (720h/mes) usa el plan Hobby ($5/mes).

---

## 🔒 Seguridad

- Nunca subas `.env` a Git (ya está en `.gitignore`)
- En Railway, usa las variables de entorno del dashboard (no `.env`)
- Rota tus API keys periódicamente

---

## 📖 Documentación Interactiva

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc
