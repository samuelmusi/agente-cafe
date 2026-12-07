# Guía de Despliegue - AgenteCafe v4.0

Esta guía explica cómo desplegar AgenteCafe en diferentes plataformas.

## 📋 Requisitos Previos

- Cuenta de Supabase con proyecto PostgreSQL
- API keys de NVIDIA Nemotron (primario) y Groq (fallback)
- Python 3.10+

---

## 🗄️ Configuración de Supabase

### 1. Ejecutar el script SQL v4.0

```bash
# En el SQL Editor de Supabase, ejecuta el contenido de:
supabase_triggers_v4.sql
```

Este script crea:
- Tablas: `eventos_negocio`, `entidades`, `inventario_snapshot`, `lotes_tostado`, `finanzas_snapshot`, `log_agente`, `config_agente`
- Funciones RPC: `get_daily_summary()`
- Triggers PostgreSQL para procesamiento asíncrono de eventos

### 2. Obtener claves de Supabase

En tu proyecto Supabase:
- **Project URL**: Settings → API → Project URL
- **Anon Key**: Settings → API → anon/public key
- **Service Role Key**: Settings → API → service_role (necesario para bypass RLS)

---

## 🔑 Configuración de API Keys

### NVIDIA Nemotron (LLM primario)

1. Crear cuenta en [NVIDIA NGC](https://build.nvidia.com/)
2. Obtener API key desde [NVIDIA API Catalog](https://build.nvidia.com/explore/discover)
3. Usar endpoint: `https://integrate.api.nvidia.com/v1`

### Groq (LLM fallback)

1. Crear cuenta en [Groq Console](https://console.groq.com/)
2. Obtener API key desde API Keys section
3. Usar endpoint: `https://api.groq.com/openai/v1`

---

## 🚀 Despliegue Local

### 1. Clonar y configurar

```bash
git clone <repo-url>
cd agente-cafe
cp .env.example .env
# Editar .env con tus claves reales
```

### 2. Instalar dependencias

```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### 3. Ejecutar

```bash
python main.py
# → http://localhost:8000
```

---

## 🐳 Despliegue con Docker

### 1. Crear Dockerfile (si no existe)

```dockerfile
FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "main.py"]
```

### 2. Construir y ejecutar

```bash
docker build -t agente-cafe .
docker run -p 8000:8000 --env-file .env agente-cafe
```

---

## ☁️ Despliegue en Railway

### 1. Conectar repo

1. Crear cuenta en [Railway](https://railway.app/)
2. New Project → Deploy from GitHub repo
3. Seleccionar tu repo de AgenteCafe

### 2. Configurar variables de entorno

En Railway → Settings → Variables:

```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_KEY=your-service-key
NVIDIA_API_KEY=your-nvidia-key
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
GROQ_API_KEY=your-groq-key
GROQ_BASE_URL=https://api.groq.com/openai/v1
AGENT_API_KEY=your-secret-key
DEBUG=False
APP_NAME=AgenteCafe
```

### 3. Deploy automático

Railway detectará cambios en el repo y redeployará automáticamente.

---

## 🌐 Despliegue en Render

### 1. Conectar repo

1. Crear cuenta en [Render](https://render.com/)
2. New → Web Service → Connect GitHub repo
3. Seleccionar tu repo de AgenteCafe

### 2. Configurar build

```
Build Command: pip install -r requirements.txt
Start Command: python main.py
```

### 3. Configurar variables de entorno

En Render → Environment:

```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_KEY=your-service-key
NVIDIA_API_KEY=your-nvidia-key
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
GROQ_API_KEY=your-groq-key
GROQ_BASE_URL=https://api.groq.com/openai/v1
AGENT_API_KEY=your-secret-key
DEBUG=False
APP_NAME=AgenteCafe
```

### 4. Deploy

Render hará deploy automático al detectar cambios.

---

## 🔒 Seguridad en Producción

### 1. Usar AGENT_API_KEY

El endpoint `/api/chat` está protegido por `auth.py`. Para usarlo desde frontend, incluye el header:

```javascript
headers: {
  'X-API-Key': 'your-agent-api-key'
}
```

### 2. Deshabilitar DEBUG

```bash
DEBUG=False  # En producción
```

### 3. Configurar CORS

```bash
CORS_ORIGINS=https://yourdomain.com  # Solo tu dominio en producción
```

### 4. Usar SERVICE_ROLE_KEY

`SUPABASE_SERVICE_KEY` permite bypass RLS. Nunca exponer esta key en el frontend.

---

## 🧪 Verificación del Despliegue

### 1. Health check

```bash
curl https://your-domain.com/health
# → {"status": "ok", "service": "AgenteCafe", "version": "4.0.0", ...}
```

### 2. Test del chat

```bash
curl -X POST https://your-domain.com/api/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-agent-api-key" \
  -d '{"mensaje": "Hola", "session_id": null}'
```

### 3. Verificar triggers en Supabase

```sql
-- Verificar que los triggers existen
SELECT trigger_name, event_manipulation, event_object_table
FROM information_schema.triggers
WHERE trigger_schema = 'public';
```

---

## 📊 Monitoreo

### Logs

- **Railway**: Logs tab en el dashboard
- **Render**: Logs tab en el dashboard
- **Docker**: `docker logs <container-id>`

### Base de datos

- **Supabase**: Dashboard → Database → Logs
- Ver tabla `log_agente` para auditoría del agente

---

## 🔄 Actualizaciones

### Railway/Render

- Push al repo → Deploy automático
- Para deploy manual: click "Manual Deploy" → "Latest commit"

### Docker

```bash
docker build -t agente-cafe:latest .
docker stop agente-cafe
docker rm agente-cafe
docker run -d -p 8000:8000 --name agente-cafe --env-file .env agente-cafe:latest
```

---

## 🆘 Solución de Problemas

### Error: "AGENT_API_KEY no configurado"

- Verificar que `AGENT_API_KEY` está en variables de entorno
- Reiniciar el servicio después de agregar la variable

### Error: "No se pudo conectar a Supabase"

- Verificar `SUPABASE_URL` y `SUPABASE_SERVICE_KEY`
- Verificar que el proyecto Supabase está activo
- Verificar que el script SQL v4.0 se ejecutó correctamente

### Triggers no funcionan

- Verificar que `supabase_triggers_v4.sql` se ejecutó sin errores
- Verificar que las funciones RPC existen: `get_daily_summary()`
- Revisar logs de Supabase para errores de triggers

---

## 📞 Soporte

Para problemas específicos:
- Revisar logs del servicio
- Revisar logs de Supabase
- Verificar variables de entorno
- Verificar que el schema v4.0 está desplegado
