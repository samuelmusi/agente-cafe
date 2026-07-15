# AgenteCafe — Asistente Administrativo IA para Tostadora de Café

> **Agente conversacional inteligente** que gestiona inventario, ventas, compras, gastos, clientes y reportes de una tostadora de café artesanal usando lenguaje natural. Conectado directamente a Supabase (PostgreSQL) y potenciado por Groq Llama 3.3 70B.

---

## 🎯 ¿Qué hace?

| Área | Capacidad |
|------|-----------|
| **Inventario** | Stock café tostado/verde, trazabilidad lotes, catálogos (tostado, grano, presentación) |
| **Ventas** | Registrar venta, validar stock, descuento automático, estados (pendiente/parcial/pagada) |
| **Compras** | Registrar compra café verde (pergamino/verde), proveedores, calidades, variedades, orígenes |
| **Gastos** | Gastos operativos con categorías, recurrentes/no recurrentes |
| **Clientes** | CRUD completo: ficha técnica, preferencias sensoriales, crédito, deuda |
| **Proveedores** | CRUD: contacto, teléfono, email, país, región, certificaciones |
| **Pagos** | Cobros a clientes (entrada) y pagos a proveedores (salida), actualiza estados |
| **Reportes** | Contables mensuales: ingresos, compras, gastos, utilidad neta |
| **Cierre Mes** | Cierre contable definitivo con resumen enriquecido |

---

## 🗣️ Interacción Natural

El agente **entiende lenguaje coloquial** y extrae los datos necesarios:

```
Usuario: "Vendí 50kg de café tostado medio a Jesús a $18/kg en efectivo"
→ Agente: Valida cliente, busca producto, pide confirmación, registra venta

Usuario: "Compré 100kg café verde pergamino especialidad arábica de Loja a $12/kg"
→ Agente: Si proveedor no existe, guía para registrarlo, luego registra compra

Usuario: "Gasté $80 en bolsas trilaminadas"
→ Agente: Pide categoría (ej: Empaque), confirma, registra gasto

Usuario: "¿Cuánto me debe Carlos?"
→ Agente: Ejecuta consultar_deuda_cliente, muestra total + detalle ventas pendientes
```

**Audio**: Mantén presionado 🎙️ en el chat web → habla → suelta → se transcribe (Groq Whisper) y procesa.

---

## 🏗️ Arquitectura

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
│  • /api/transcribe → Audio → Texto (Groq Whisper)                │
│  • /api/history    → Historial conversación                      │
│  • /static/*       → Frontend (index.html + app.js)              │
│  • /docs           → Swagger REST (actions/)                     │
└──────────────────────────┬──────────────────────────────────────┘
                           │
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                 ▼
┌────────────────┐ ┌───────────────┐ ┌──────────────────┐
│   AGENTE IA    │ │  BASE DATOS   │ │   CACHÉ SESIONES │
│  (agent/)      │ │  (Supabase)   │ │   (memoria)      │
│                │ │               │ │                  │
│ • classifier   │ │ • clientes    │ │ • messages[]     │
│ • intent_help  │ │ • ventas      │ │ • pending_reg    │
│ • llm (Groq)   │ │ • compras     │ │                  │
│ • tools (17)   │ │ • gastos      │ │                  │
│ • parser       │ │ • inventario  │ │                  │
└────────────────┘ └───────────────┘ └──────────────────┘
```

---

## 📁 Estructura del Proyecto

```
agente-cafe/
├── .env                      # Credenciales (NO subir a Git)
├── .gitignore
├── .dockerignore
├── requirements.txt          # Dependencias Python 3.11+
├── Dockerfile                # Para Railway / Docker
├── supabase_schema.sql       # SQL para crear tablas en Supabase
├── main.py                   # Punto de entrada FastAPI v2.0
│
├── config/                   # Configuración central
│   ├── settings.py           # Carga .env, valida claves
│   └── system_prompt.py      # Prompt del agente (personalidad, reglas, tools)
│
├── agent/                    # Cerebro IA
│   ├── classifier.py         # Clasificador intención (keywords → Intencion enum)
│   ├── intent_helpers.py     # es_registro, es_consulta, forced_tool (anti-alucinación)
│   ├── llm.py                # Capa Groq: generate_text, tool definitions, mapping
│   ├── parser.py             # Extrae entidades: mes, año, montos, nombres
│   ├── tools.py              # 17 tools CRUD (registrar_venta, registrar_compra, ...)
│   └── __init__.py
│
├── database/                 # Capa datos Supabase
│   ├── models.py             # Modelos Pydantic v2 (Cliente, Proveedor, Venta, Compra, Gasto...)
│   ├── queries.py            # CRUD síncrono: crear_cliente, buscar_proveedor, crear_venta...
│   ├── schema_info.py        # Esquema real tablas + catálogos en vivo (anti-alucinación)
│   ├── supabase_client.py    # Cliente Supabase singleton
│   ├── seed_catalogos.py     # Sembrado idempotente catálogos
│   └── test_writes.py        # Test escrituras BD
│
├── actions/                  # Routers REST clásicos (expone /docs)
│   ├── clientes.py
│   ├── ventas.py
│   ├── compras.py
│   ├── inventario.py
│   ├── contabilidad.py
│   ├── cierre_mes.py
│   └── __init__.py
│
├── web/                      # Chat IA Web
│   ├── chat.py               # /api/chat, /api/transcribe, /api/history
│   └── __init__.py
│
├── utils/                    # Helpers puros
│   ├── helpers.py            # formato_usd, nombre_mes, formato_fecha
│   └── __init__.py
│
└── static/                   # Frontend estático
    ├── index.html            # UI: header, sidebar acciones, mensajes, input + audio
    └── app.js                # Lógica: historial, audio recording, markdown básico, quick actions
```

---

## 🔧 Configuración (`.env`)

```env
# Supabase
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
SUPABASE_SERVICE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

# Groq (IA)
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxx
GROQ_MODEL=llama-3.3-70b-versatile

# App
APP_NAME=AgenteCafe
DEBUG=false
SECRET_KEY=clave-secreta-larga-y-segura
AGENT_API_KEY=clave-para-endpoints-admin
```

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

## 🧠 Flujo del Agente (Anti-Alucinación)

1. **Clasifica intención** → `classifier.py` (keywords, rápido, sin LLM)
2. **Contexto esquema** → `chat.py` + `schema_info.py` → SOLO estructura tablas, catálogos reales
3. **Groq LLM** → `llm.py` → genera respuesta o **llama tool**
4. **Tools forzadas** → `intent_helpers.py` obliga `consultar_inventario`, `listar_clientes`, etc. para consultas
5. **Ejecución real** → `tools.py` → `queries.py` → Supabase
6. **Respuesta** → Datos reales, nunca inventados

**Reglas críticas en `system_prompt.py`:**
- ❌ NUNCA inventar clientes, stock, precios, deudas
- ✅ SIEMPRE usar tools para consultas
- ✅ Antes de escribir: pedir confirmación ("sí, registrar")
- ✅ Soft-delete only (activo=false)

---

## 🛠️ Endpoints Principales

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/` | UI Chat Web |
| `POST` | `/api/chat` | Enviar mensaje al agente |
| `POST` | `/api/transcribe` | Audio → Texto (multipart/form-data) |
| `GET` | `/api/history/{session_id}` | Historial conversación |
| `DELETE` | `/api/history/{session_id}` | Limpiar sesión |
| `GET` | `/docs` | Swagger REST (actions/) |
| `GET` | `/health` | Health check |

**Chat Request:**
```json
{ "mensaje": "Vendí 50kg café medio a Carlos a $18", "session_id": "opcional" }
```

**Chat Response:**
```json
{
  "respuesta": "✅ Venta registrada...",
  "session_id": "uuid",
  "intencion": "VENTA",
  "timestamp": "2026-07-1507-14T22:30:00Z"
}
```

---

## 📋 Tools Disponibles (17)

| Tool | Parámetros clave | Descripción |
|------|------------------|-------------|
| `registrar_venta` | cliente, café, kg, precio, método, confirmar | Venta café tostado, descuenta stock |
| `registrar_compra` | proveedor, etapa, calidad, variedad, origen, kg, precio, confirmar | Compra café verde, incrementa stock |
| `registrar_gasto` | monto, descripción, categoría, recurrente, frecuencia, confirmar | Gasto operativo |
| `registrar_cliente` | nombre, teléfono, email, dirección, preferencias, crédito, confirmar | CRUD cliente |
| `registrar_proveedor` | nombre, contacto, teléfono, email, país, región, certif., confirmar | CRUD proveedor |
| `editar_cliente` | nombre_búsqueda, campos a actualizar | Actualiza ficha cliente |
| `eliminar_cliente` | nombre_búsqueda | Soft-delete (activo=false) |
| `consultar_inventario` | — | Stock café tostado + verde |
| `listar_clientes` | — | Clientes activos + deuda |
| `buscar_cliente` | nombre | Ficha completa + deuda |
| `consultar_deuda_cliente` | nombre | Detalle ventas pendientes |
| `listar_ventas` | mes?, año? | Ventas período |
| `listar_proveedores` | — | Proveedores activos |
| `registrar_pago` | tipo(entrada/salida), monto, cliente/proveedor, venta?, método | Cobro o pago |
| `consultar_reporte` | mes, año | Reporte contable mensual |
| `cerrar_mes` | mes, año | Cierre contable definitivo |
| `consultar_esquema_tabla` | tabla | Estructura real + catálogos (anti-alucinación) |

---

## 🗄️ Esquema BD (Supabase)

Tablas principales:
- `clientes` — ficha + preferencias sensoriales + crédito
- `proveedores` — contacto + país/región + certificaciones
- `cafe_tostado` — inventario listo para venta (lote, categoría, tostado, grano, stock, costo)
- `cafe_verde` — materia prima (proveedor, etapa, calidad, variedad, origen, stock, precio)
- `ventas` + `ventas_detalle` — cabecera + líneas (café, kg, precio)
- `compras` + `compras_detalle` — cabecera + líneas (café verde, kg, precio)
- `gastos` — categoría, monto, recurrencia
- `pagos` — tipo entrada/salida, referencia venta/compra
- `periodos_contables` — cierres mensuales
- Catálogos: `tipos_tostado`, `tamanos_grano`, `tipos_presentacion`, `categorias_tostado`, `tipos_gasto`, `categorias_gasto`

---

## 💡 Ejemplos de Uso

### Registrar venta completa
```
Usuario: "Quiero registrar una venta"
Agente: 📝 Pide cliente, café, kg, precio, método → Usuario da datos → Confirma → ✅
```

### Registrar compra con proveedor nuevo
```
Usuario: "Compré 200kg café verde pergamino especialidad bourbon de Finca El Paraíso a $11/kg"
Agente: ⚠️ Proveedor no existe → "Registrar proveedor Finca El Paraíso..." → Usuario confirma → ✅
```

### Consulta inventario
```
Usuario: "¿Qué stock tengo?"
Agente: 📦 Ejecuta consultar_inventario → Muestra tostado + verde con kg, costos, precios
```

### Reporte mensual
```
Usuario: "Reporte de julio 2026"
Agente: 📊 Ejecuta consultar_reporte(7, 2026) → Ingresos, compras, gastos, utilidad
```

---

## 🐛 Troubleshooting

| Problema | Solución |
|----------|----------|
| `ModuleNotFoundError: auth` | Eliminado. Usar `main.py` actualizado |
| `429 Rate limit Groq` | Esperar o upgrade a Dev Tier en console.groq.com |
| `400 tool not in request.tools` | Verificar `llm.py` tiene todas las tools en `_get_tool_definitions()` |
| Audio no transcribe | Requiere HTTPS en producción (Groq Whisper) |
| BD no conecta | Verificar `SUPABASE_URL` y `SUPABASE_KEY` en `.env` |

---

## 📄 Licencia

MIT — Libre para uso comercial y personal.

---

## 👨‍💻 Para Desarrolladores

### Agregar nuevo tool
1. `agent/tools.py` → función `registrar_xxx(...)`
2. `agent/llm.py` → `_get_tool_mapping()` + `_get_tool_definitions()`
3. `agent/tools.py` → `_WRITE_TOOLS.add("registrar_xxx")`
4. `config/system_prompt.py` → Documentar en CAPACIDADES

### Agregar tabla a BD
1. `supabase_schema.sql` → CREATE TABLE
2. `database/models.py` → Modelos Pydantic
3. `database/queries.py` → CRUD functions
4. `database/schema_info.py` → `TABLAS["nueva"]` + `INTENCION_TABLA`
5. `config/system_prompt.py` → Estructura tabla

---

**Desarrollado con:** FastAPI + Groq Llama 3.3 70B + Supabase (PostgreSQL) + Tailwind CSS