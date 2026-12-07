# AgenteCafe — Asistente Administrativo IA para Tostadora de Café (v4.0)

> **Agente conversacional inteligente** que gestiona inventario, ventas, compras, gastos, clientes y reportes de una tostadora de café artesanal usando lenguaje natural. Conectado directamente a Supabase (PostgreSQL) y potenciado por **NVIDIA Nemotron 3 Ultra** (OpenAI-compatible) con **Groq Llama 3.3 70B** como fallback.

## 🎯 Arquitectura Event-Sourcing Pura

**v4.0 introduce una arquitectura event-sourcing pura:**
- El agente **SOLO inserta eventos** en `eventos_negocio`
- **PostgreSQL triggers** procesan eventos asíncronamente y actualizan snapshots
- Eliminadas todas las escrituras directas a snapshots desde el agente
- Consistencia garantizada por la base de datos

---

## 🗣️ Interacción Natural

El agente **entiende lenguaje coloquial** y extrae los datos necesarios:

```
Usuario: "Vendí 50kg de café tostado medio a Jesús a $18/kg en efectivo"
→ Agente: Registra evento 'venta' → Trigger procesa → Snapshots actualizados

Usuario: "Compré 100kg café verde pergamino especialidad arábica de Loja a $12/kg"
→ Agente: Registra evento 'compra' → Trigger procesa → Inventario actualizado

Usuario: "¿Qué hice hoy?"
→ Agente: Consulta resumen del día → Muestra ventas, compras, gastos
```

**Audio**: Click en 🎙️ en el chat web → habla → se transcribe (Web Speech API nativo) y procesa.

---

## 🏗️ Arquitectura v4.0

```
┌─────────────────────────────────────────────────────────────────┐
│                        USUARIO                                    │
│   (Chat Web / Audio)                                             │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FASTAPI (main.py)                             │
│  • /api/chat       → Chat IA con estado de sesión                │
│  • /api/history    → Historial conversación                      │
│  • /api/events/{session_id}/status → Polling estado eventos      │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    AGENTE IA (agent/)                            │
│  • classifier    → Clasifica intención (keywords)                 │
│  • intent_help  → Fuerza tools de lectura                       │
│  • llm (NVIDIA)  → Genera respuesta o llama tool                 │
│  • tools (5)     → registrar_evento, consultar_*                  │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    SUPABASE (PostgreSQL)                          │
│  • eventos_negocio     → Eventos crudos (INSERT only)           │
│  • entidades           → Clientes, proveedores                    │
│  • inventario_snapshot → Stock actual (auto por triggers)        │
│  • finanzas_snapshot   → Contabilidad mensual (auto)             │
│  • lotes_tostado       → Trazabilidad producción                 │
│  • PostgreSQL Triggers → Procesan eventos asíncronamente       │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🧠 Flujo del Agente

1. **Clasifica intención** → `classifier.py` (keywords, rápido, sin LLM)
2. **Contexto** → `chat.py` → Indica qué tool usar según intención
3. **NVIDIA Nemotron** → `llm.py` → genera respuesta o **llama tool**
4. **Tools forzadas** → `intent_helpers.py` obliga consultas directas (anti-alucinación)
5. **Ejecución** → `tools.py` → `queries.py` → **INSERT en eventos_negocio**
6. **PostgreSQL Triggers** → Procesan evento → Actualizan snapshots
7. **Respuesta** → Datos reales, nunca inventados

---

## 🛠️ Herramientas del Agente (5 Tools)

| Tool | Descripción |
|------|-------------|
| `registrar_evento` | Registra CUALQUIER evento (venta, compra, tostado, gasto, pago, cliente_nuevo, proveedor_nuevo, merma, ajuste_inventario, consulta) |
| `consultar_inventario` | Stock actual café tostado y café verde |
| `consultar_historial` | Eventos de la sesión actual |
| `consultar_entidades` | Clientes o proveedores registrados |
| `consultar_resumen_hoy` | Resumen de eventos del día (ventas, compras, gastos) |

**El LLM decide QUÉ evento crear**. Los triggers PostgreSQL hacen el resto.

---

## 🌐 Endpoints Principales

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/` | UI Chat Web |
| `POST` | `/api/chat` | Enviar mensaje al agente |
| `GET` | `/api/history/{session_id}` | Historial conversación |
| `DELETE` | `/api/history/{session_id}` | Limpiar sesión |
| `GET` | `/api/events/{session_id}/status` | Estado eventos de sesión (polling) |
| `GET` | `/api/events/history` | Historial completo eventos (auditoría) |
| `PATCH` | `/api/events/{evento_id}/data` | Corregir datos evento fallido |
| `POST` | `/api/events/{evento_id}/retry` | Reintentar procesamiento fallido |
| `GET` | `/health` | Health check |

---

## 🚀 Ejecución

### Local
```bash
# 1. Crear venv e instalar
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt

# 2. Configurar .env
cp .env.example .env   # editar con tus claves

# 3. Ejecutar
python main.py
# → http://localhost:8000
```

### Docker
```bash
docker build -t agente-cafe .
docker run -p 8000:8000 --env-file .env agente-cafe
```

### Railway / Render
- Conecta repo → variables de entorno desde `.env` → deploy automático

---

## 🗄️ Esquema BD (Supabase)

### Tablas Principales:
- `eventos_negocio` — Eventos crudos (INSERT only, triggers procesan)
- `entidades` — Clientes, proveedores
- `lotes_tostado` — Trazabilidad producción
- `inventario_snapshot` — Stock actual (auto-actualizado por triggers)
- `finanzas_snapshot` — Contabilidad mensual (auto)
- `log_agente` — Auditoría
- `config_agente` — Configuración del agente

### Funciones RPC:
- `get_daily_summary()` — Resumen de eventos del día

---

## 💡 Ejemplos de Uso

### Registrar venta
```
Usuario: "Vendí 50kg café tostado medio a Jesús a $18/kg en efectivo"
→ Agente: Registra evento 'venta' → Trigger actualiza inventario y finanzas
```

### Consultar inventario
```
Usuario: "¿Qué stock tengo?"
→ Agente: 📦 Ejecuta consultar_inventario → Muestra tostado + verde
```

### Historial del día
```
Usuario: "¿Qué hice hoy?"
→ Agente: � Ejecuta consultar_resumen_hoy → Muestra ventas, compras, gastos
```

---

## 📄 Licencia
MIT — Libre para uso comercial y personal.

---

## 📊 Estado Actual (v4.0)

| Componente | Estado |
|------------|--------|
| BD Supabase (v4.0) | ✅ Schema event-sourcing |
| Agent core (5 tools) | ✅ Event-sourcing puro |
| System prompt v4.0 | ✅ Actualizado |
| PostgreSQL triggers | ✅ Implementados |
| Frontend Web | ✅ Funcional |

---

**Desarrollado con:** FastAPI + NVIDIA Nemotron 3 Ultra + Supabase (PostgreSQL) + Tailwind CSS

**Licencia:** MIT — Libre para uso comercial y personal.