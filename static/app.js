/**
 * static/app.js
 * Lógica del chat web — AgenteCafe v2.0
 * Comunicación con el backend FastAPI (/api/chat, /api/history).
 */

// ─────────────────────────────────────────────────────────────────────────────
// ESTADO GLOBAL
// ─────────────────────────────────────────────────────────────────────────────

/** Persistir sesión en localStorage para sobrevivir recargas */
let sessionId = localStorage.getItem('cafe_session_id') || crypto.randomUUID();
localStorage.setItem('cafe_session_id', sessionId);

let isWaiting = false;   // Evitar múltiples envíos simultáneos

// ─────────────────────────────────────────────────────────────────────────────
// REFERENCIAS AL DOM
// ─────────────────────────────────────────────────────────────────────────────

const el = {
  messages:   document.getElementById('messages'),
  typing:     document.getElementById('typing'),
  form:       document.getElementById('chatForm'),
  input:      document.getElementById('msgInput'),
  sendBtn:    document.getElementById('sendBtn'),
  statusDot:  document.getElementById('statusDot'),
  statusText: document.getElementById('statusText'),
};

// ─────────────────────────────────────────────────────────────────────────────
// INICIALIZACIÓN
// ─────────────────────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  loadHistory();
  el.input.focus();
});

// ─────────────────────────────────────────────────────────────────────────────
// RENDERIZADO DE MENSAJES
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Agrega un mensaje al área de chat con animación.
 * @param {'user'|'assistant'} role
 * @param {string} text  — Texto plano o con markdown básico
 * @param {string} [intentLabel] — Chip de intención (solo en mensajes del agente)
 */
function addMessage(role, text, intentLabel) {
  const isUser = role === 'user';

  const wrapper = document.createElement('div');
  wrapper.className = `flex ${isUser ? 'justify-end' : 'justify-start'} animate-fade-up`;

  // Contenedor del mensaje + meta
  const col = document.createElement('div');
  col.className = `flex flex-col ${isUser ? 'items-end' : 'items-start'} max-w-[82%] gap-1`;

  // Burbuja
  const bubble = document.createElement('div');
  bubble.className = `msg-content rounded-2xl px-4 py-3 text-sm shadow-sm leading-relaxed ${
    isUser
      ? 'bg-gradient-to-br from-amber-600 to-orange-700 text-white rounded-br-sm'
      : 'bg-white border border-cafe-200 text-cafe-900 rounded-tl-sm'
  }`;
  bubble.innerHTML = formatMarkdown(text);

  col.appendChild(bubble);

  // Chip de intención (solo agente)
  if (!isUser && intentLabel && intentLabel !== 'DESCONOCIDO') {
    const chip = document.createElement('span');
    chip.className = 'intent-chip bg-cafe-100 text-cafe-600';
    chip.textContent = intentionLabel(intentLabel);
    col.appendChild(chip);
  }

  wrapper.appendChild(col);
  el.messages.appendChild(wrapper);
  scrollToBottom();
}

/**
 * Formatea markdown básico a HTML seguro.
 */
function formatMarkdown(text) {
  return text
    // Negritas
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    // Cursivas
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    // Backticks
    .replace(/`([^`]+)`/g, '<code class="bg-black/10 px-1 rounded text-xs font-mono">$1</code>')
    // Saltos de línea
    .replace(/\n/g, '<br>');
}

/**
 * Mapea intención a etiqueta legible.
 */
function intentionLabel(intent) {
  const map = {
    VENTA: '💰 Venta', COMPRA: '📥 Compra', INVENTARIO: '📦 Inventario',
    CLIENTE: '👥 Cliente', GASTO: '💸 Gasto', REPORTE: '📊 Reporte',
    CIERRE: '🔒 Cierre', SALUDO: '👋 Saludo',
  };
  return map[intent] || intent;
}

// ─────────────────────────────────────────────────────────────────────────────
// INDICADOR DE ESCRITURA Y ESTADO
// ─────────────────────────────────────────────────────────────────────────────

function setTyping(show) {
  el.typing.classList.toggle('hidden', !show);
  el.sendBtn.disabled = show;
  el.input.disabled = show;
  isWaiting = show;

  if (show) {
    scrollToBottom();
  }
}

function setStatus(online) {
  el.statusDot.className = `w-1.5 h-1.5 rounded-full ${
    online ? 'bg-emerald-400 animate-pulse-slow' : 'bg-red-400'
  }`;
  el.statusText.textContent = online
    ? 'Conectado • Gemini 2.5 Flash'
    : 'Sin conexión — reintentando...';
}

function scrollToBottom(smooth = true) {
  el.messages.scrollTo({
    top: el.messages.scrollHeight,
    behavior: smooth ? 'smooth' : 'instant',
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// COMUNICACIÓN CON EL BACKEND
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Envía un mensaje al backend y muestra la respuesta.
 * @param {string} text
 */
async function sendMessage(text) {
  if (!text.trim() || isWaiting) return;

  addMessage('user', text);
  setTyping(true);

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mensaje: text, session_id: sessionId }),
    });

    if (!response.ok) {
      const errText = await response.text();
      throw new Error(`HTTP ${response.status}: ${errText.slice(0, 200)}`);
    }

    const data = await response.json();

    // Actualizar session_id (por si el backend generó uno nuevo)
    if (data.session_id && data.session_id !== sessionId) {
      sessionId = data.session_id;
      localStorage.setItem('cafe_session_id', sessionId);
    }

    addMessage('assistant', data.respuesta, data.intencion);
    setStatus(true);

  } catch (error) {
    console.error('[AgenteCafe] Error:', error);
    setStatus(false);
    addMessage('assistant',
      '❌ **Error de conexión**\n\n' +
      'No pude contactar al servidor. Verifica que:\n' +
      '• El servidor FastAPI está corriendo\n' +
      '• Tienes conexión a internet\n\n' +
      `*Detalle: ${error.message}*`
    );
  } finally {
    setTyping(false);
    el.input.focus();
  }
}

/**
 * Carga el historial previo desde el backend al iniciar.
 */
async function loadHistory() {
  try {
    const response = await fetch(`/api/history/${sessionId}`);
    if (!response.ok) throw new Error('No history');

    const data = await response.json();

    if (data.messages && data.messages.length > 0) {
      el.messages.innerHTML = '';
      data.messages.forEach(msg => {
        addMessage(msg.role === 'user' ? 'user' : 'assistant', msg.content);
      });
      scrollToBottom(false);
    } else {
      showWelcome();
    }
  } catch {
    showWelcome();
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// MENSAJE DE BIENVENIDA
// ─────────────────────────────────────────────────────────────────────────────

function showWelcome() {
  el.messages.innerHTML = '';
  addMessage('assistant',
    '☕ **¡Hola! Soy CaféBot**, tu asistente administrativo inteligente.\n\n' +
    'Puedo ayudarte con todo lo de tu tostadora:\n\n' +
    '📦 **Inventario** — "¿Cuánto stock de café hay?"\n' +
    '💰 **Ventas** — "Vendí 50kg a Jesús a $18/kg"\n' +
    '📥 **Compras** — "Compré 100kg de café verde a $12"\n' +
    '💸 **Gastos** — "Gasté $80 en empaques"\n' +
    '👥 **Clientes** — "¿Cuánto me debe Carlos?"\n' +
    '📊 **Reportes** — "Reporte de junio 2026"\n' +
    '🔒 **Cierre de mes** — "Cierra el mes de julio"\n\n' +
    '*Todos los datos vienen de tu base de datos real. No invento información.*'
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// ACCIONES PÚBLICAS
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Envía un mensaje de acción rápida desde el sidebar.
 */
function quickSend(text) {
  if (isWaiting) return;
  el.input.value = text;
  el.form.dispatchEvent(new Event('submit'));
}

/**
 * Limpia el chat localmente y muestra bienvenida.
 */
function clearChat() {
  if (isWaiting) return;
  if (!confirm('¿Limpiar la conversación? El historial en el servidor se mantendrá.')) return;
  el.messages.innerHTML = '';
  showWelcome();
}

// ─────────────────────────────────────────────────────────────────────────────
// EVENT LISTENERS
// ─────────────────────────────────────────────────────────────────────────────

el.form.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = el.input.value.trim();
  if (!text || isWaiting) return;
  el.input.value = '';
  sendMessage(text);
});

// Ctrl+L → limpiar chat
document.addEventListener('keydown', (e) => {
  if (e.ctrlKey && e.key === 'l') {
    e.preventDefault();
    clearChat();
  }
  // Escape → enfocar input
  if (e.key === 'Escape') {
    el.input.focus();
  }
});

// Auto-resize placeholder en móvil
el.input.addEventListener('input', () => {
  // Limitar visualmente si es muy largo
  if (el.input.value.length > 3900) {
    el.input.style.borderColor = '#f59e0b';
  } else {
    el.input.style.borderColor = '';
  }
});
