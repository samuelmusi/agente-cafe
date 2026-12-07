/**
 * static/app.js v4.0
 * Lógica del chat web — AgenteCafe
 * Arquitectura Event-Sourcing pura con PostgreSQL triggers.
 * Audio: Web Speech API (navegador nativo, gratis, sin API keys).
 */

// ─────────────────────────────────────────────────────────────────────────────
// ESTADO GLOBAL
// ─────────────────────────────────────────────────────────────────────────────

/** Persistir sesión en localStorage para sobrevivir recargas */
let sessionId = localStorage.getItem('cafe_session_id');
// Regenerar si parece ser un evento_id (muy largo) o no existe
if (!sessionId || sessionId.length > 50) {
  sessionId = crypto.randomUUID();
  localStorage.setItem('cafe_session_id', sessionId);
}

let isWaiting = false;           // Evitar múltiples envíos simultáneos
let recognition = null;          // Web Speech API Recognition
let isRecognizing = false;       // Estado de reconocimiento de voz
let pollingInterval = null;      // Intervalo de polling de eventos
let lastEventCount = 0;          // Para detectar nuevos eventos

// ─────────────────────────────────────────────────────────────────────────────
// REFERENCIAS AL DOM
// ─────────────────────────────────────────────────────────────────────────────

const el = {
  messages:   document.getElementById('messages'),
  typing:     document.getElementById('typing'),
  form:       document.getElementById('chatForm'),
  input:      document.getElementById('msgInput'),
  sendBtn:    document.getElementById('sendBtn'),
  audioBtn:   document.getElementById('audioBtn'),
  statusDot:  document.getElementById('statusDot'),
  statusText: document.getElementById('statusText'),
};

// ─────────────────────────────────────────────────────────────────────────────
// INICIALIZACIÓN
// ─────────────────────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  loadHistory();
  el.input.focus();
  initSpeechRecognition();
  startEventPolling();
});

// Pausar polling cuando la pestaña no está visible (ahorra tokens y peticiones)
let isTabVisible = !document.hidden;
document.addEventListener('visibilitychange', () => {
  isTabVisible = !document.hidden;
  if (isTabVisible) {
    // Al volver a la pestaña, reactivar polling rápido
    restartPolling(3000);
  } else {
    // Al cambiar de pestaña, polls más lentos (ahorra recursos)
    if (pollingInterval) {
      clearInterval(pollingInterval);
      pollingInterval = setInterval(pollEventStatus, 60000); // 60s cuando está oculta
    }
  }
});

// Pausar completamente el polling cuando la ventana pierde foco por mucho tiempo
let inactivityTimer = null;
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    // Después de 30s en pestaña oculta, pausar polling completamente
    inactivityTimer = setTimeout(() => {
      if (pollingInterval && document.hidden) {
        clearInterval(pollingInterval);
        pollingInterval = null;
      }
    }, 30000);
  } else {
    if (inactivityTimer) clearTimeout(inactivityTimer);
    if (!pollingInterval) {
      startEventPolling();
    }
  }
});

// ─────────────────────────────────────────────────────────────────────────────
// RECONOCIMIENTO DE VOZ — Web Speech API (Nativo, Gratis, Sin API Keys)
// ─────────────────────────────────────────────────────────────────────────────

function initSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  
  if (!SpeechRecognition) {
    console.warn('[Speech] Web Speech API no soportada en este navegador');
    if (el.audioBtn) {
      el.audioBtn.style.display = 'none';
    }
    return;
  }

  recognition = new SpeechRecognition();
  recognition.continuous = false;  // Una sola frase/finalización
  recognition.interimResults = true;
  recognition.lang = 'es-ES';
  recognition.maxAlternatives = 1;

  let finalTranscript = '';
  let interimTranscript = '';
  let userClickedStop = false;  // Para saber si el usuario detuvo manualmente

  recognition.onstart = () => {
    isRecognizing = true;
    userClickedStop = false;
    updateAudioButtonUI('recording');
    console.log('[Speech] Grabación iniciada');
  };

  recognition.onresult = (event) => {
    interimTranscript = '';
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const transcript = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTranscript += transcript + ' ';
      } else {
        interimTranscript += transcript;
      }
    }
    // Mostrar transcripción en tiempo real en el input
    el.input.value = (finalTranscript + interimTranscript).trim();
  };

  recognition.onerror = (event) => {
    console.error('[Speech] Error:', event.error);
    if (event.error === 'no-speech') {
      console.log('[Speech] No se detectó voz (silencio)');
      // No mostrar mensaje - solo limpiar
      isRecognizing = false;
      updateAudioButtonUI('idle');
      return;
    }
    if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
      addMessage('assistant', '🎙️ **Permiso de micrófono denegado**\n\nHabilita el micrófono en la configuración del navegador y recarga la página.');
    }
    if (event.error === 'audio-capture') {
      addMessage('assistant', '🎙️ **No se puede acceder al micrófono**\n\nVerifica que el micrófono esté conectado y habilitado.');
    }
    isRecognizing = false;
    updateAudioButtonUI('idle');
  };

  recognition.onend = () => {
    console.log('[Speech] Grabación finalizada');
    isRecognizing = false;
    updateAudioButtonUI('idle');
    
    const transcript = finalTranscript.trim();
    if (transcript) {
      // Enviar automáticamente cuando termina con transcripción exitosa
      addMessage('user', `🎙️ ${transcript}`);
      sendMessage(transcript);
    } else if (interimTranscript.trim()) {
      // Si solo hay transcript interim, usarlo
      const interim = interimTranscript.trim();
      addMessage('user', `🎙️ ${interim}`);
      sendMessage(interim);
    }
    // Si no hay nada, no mostrar error (silencio válido)
    finalTranscript = '';
    interimTranscript = '';
  };

  // CLICK para iniciar/detener (más confiable que hold)
  if (el.audioBtn) {
    el.audioBtn.addEventListener('click', toggleRecognition);
    el.audioBtn.addEventListener('click', (e) => e.preventDefault());
  }
}

function toggleRecognition(e) {
  if (e) e.preventDefault();
  
  if (isWaiting) return;
  
  if (!isRecognizing) {
    // Iniciar grabación
    finalTranscriptManual = '';
    try {
      recognition.start();
      console.log('[Speech] Iniciando grabación por click...');
    } catch (err) {
      if (err.name === 'InvalidStateError' && isRecognizing) {
        // Ya está grabando, detener
        userClickedStopManual = true;
        recognition.stop();
      } else {
        console.error('[Speech] Error al iniciar:', err);
        addMessage('assistant', '❌ **Error de micrófono**\n\nNo pude acceder al micrófono. Verifica los permisos del navegador.');
      }
    }
  } else {
    // Detener grabación
    userClickedStopManual = true;
    try {
      recognition.stop();
    } catch (err) {
      console.error('[Speech] Error al detener:', err);
    }
  }
}

// Mantener compatibilidad con start/stop para evitar errores
function startRecognition(e) {
  if (e) e.preventDefault();
  toggleRecognition();
}

function stopRecognition(e) {
  if (e) e.preventDefault();
  if (isRecognizing) {
    try {
      recognition.stop();
    } catch {}
  }
}

function updateAudioButtonUI(state) {
  const btn = el.audioBtn;
  if (!btn) return;
  
  btn.classList.remove('recording', 'processing');
  
  if (state === 'recording') {
    btn.classList.add('recording');
    btn.innerHTML = `
      <svg class="w-5 h-5 animate-pulse" fill="currentColor" viewBox="0 0 24 24">
        <rect x="6" y="4" width="4" height="16" rx="2"/>
        <rect x="14" y="4" width="4" height="16" rx="2"/>
      </svg>
    `;
    btn.title = 'Grabando... Click para detener';
  } else if (state === 'processing') {
    btn.classList.add('processing');
    btn.innerHTML = `
      <svg class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
        <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
        <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"/>
      </svg>
    `;
    btn.title = 'Procesando...';
  } else {
    btn.innerHTML = `
      <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5"
          d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z"/>
      </svg>
    `;
    btn.title = 'Click para grabar audio';
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// POLLING DE EVENTOS (Estado de procesamiento en background)
// ─────────────────────────────────────────────────────────────────────────────

function startEventPolling() {
  // Polling cada 3 segundos
  pollingInterval = setInterval(pollEventStatus, 3000);
}

function stopEventPolling() {
  if (pollingInterval) {
    clearInterval(pollingInterval);
    pollingInterval = null;
  }
}

async function pollEventStatus() {
  if (isWaiting) return; // No poll mientras esperamos respuesta de chat
  
  try {
    const response = await fetch(`/api/events/${sessionId}/status`);
    if (!response.ok) {
      // Si hay error 500 o similar, aumentar el intervalo
      if (response.status >= 500) {
        console.warn('[Polling] Error 500, aumentamos intervalo');
        restartPolling(10000); // 10s cuando hay errores
      }
      return;
    }
    
    const data = await response.json();
    const eventos = data.eventos || [];
    
    // Detectar cambios en eventos
    if (eventos.length !== lastEventCount) {
      lastEventCount = eventos.length;
      renderEventStatus(eventos);
    }
    
    // Si no hay eventos pendientes, polling más lento (5s)
    // Si hay eventos pendientes, polling rápido (3s) para el primer lote
    if (eventos.length === 0) {
      restartPolling(5000);
    } else {
      const hayPendientes = eventos.some(e => e.estado_procesamiento === 'pendiente' || e.estado_procesamiento === 'en_proceso');
      if (!hayPendientes && eventos.every(e => e.estado_procesamiento === 'completo' || e.estado_procesamiento === 'error')) {
        restartPolling(30000); // 30s si todo está resuelto
      } else {
        restartPolling(3000); // 3s si hay eventos pendientes
      }
    }
  } catch (err) {
    console.warn('[Polling] Error:', err);
    restartPolling(10000); // 10s después de error
  }
}

function restartPolling(intervalMs) {
  if (pollingInterval) {
    clearInterval(pollingInterval);
    pollingInterval = setInterval(pollEventStatus, intervalMs);
  }
}

function renderEventStatus(eventos) {
  // Mostrar estado del último evento en la UI (toast o indicador)
  const ultimo = eventos[0];
  if (!ultimo) return;
  
  const statusMap = {
    'pendiente': '📝 Registrado, esperando procesamiento...',
    'en_proceso': '⚙️ Procesando por trigger...',
    'completo': '✅ Completado y guardado en base de datos',
    'error': '❌ Error en el procesamiento',
  };
  
  const mensaje = statusMap[ultimo.estado_procesamiento] || `Estado: ${ultimo.estado_procesamiento}`;
  
  // Actualizar último mensaje del asistente si es de estado
  const burbujas = el.messages.querySelectorAll('.msg-content');
  const ultimaBurbuja = burbujas[burbujas.length - 1];
  if (ultimaBurbuja && ultimaBurbuja.textContent.includes('Procesando') || ultimaBurbuja.textContent.includes('Registrado')) {
    ultimaBurbuja.innerHTML = formatMarkdown(mensaje);
  }
}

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

  const col = document.createElement('div');
  col.className = `flex flex-col ${isUser ? 'items-end' : 'items-start'} max-w-[82%] gap-1`;

  const bubble = document.createElement('div');
  bubble.className = `msg-content rounded-2xl px-4 py-3 text-sm shadow-sm leading-relaxed ${
    isUser
      ? 'bg-gradient-to-br from-amber-600 to-orange-700 text-white rounded-br-sm'
      : 'bg-white border border-cafe-200 text-cafe-900 rounded-tl-sm'
  }`;
  bubble.innerHTML = formatMarkdown(text);

  col.appendChild(bubble);

  // Chip de intención (solo agente)
  if (!isUser && intentLabel && intentLabel !== 'DESCONOCIDO' && intentLabel !== 'PROCESANDO') {
    const chip = document.createElement('span');
    chip.className = 'intent-chip bg-cafe-100 text-cafe-600';
    chip.textContent = intentionLabel(intentLabel);
    col.appendChild(chip);
  }

  wrapper.appendChild(col);
  el.messages.appendChild(wrapper);
  scrollToBottom();
}

function formatMarkdown(text) {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/`([^`]+)`/g, '<code class="bg-black/10 px-1 rounded text-xs font-mono">$1</code>')
    .replace(/\n/g, '<br>');
}

function intentionLabel(intent) {
  const map = {
    VENTA: '💰 Venta', COMPRA: '📥 Compra', INVENTARIO: '📦 Inventario',
    CLIENTE: '👥 Cliente', GASTO: '💸 Gasto', REPORTE: '📊 Reporte',
    CIERRE: '🔒 Cierre', SALUDO: '👋 Saludo', PROCESANDO: '⚙️ Procesando',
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
    ? 'Conectado • NVIDIA Nemotron 3 Ultra'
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

    // Reiniciar polling para detectar completado
    lastEventCount = 0;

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
    '☕ **¡Hola! Soy CaféBot**, tu asistente administrativo inteligente v4.0.\n\n' +
    'Puedo ayudarte con todo lo de tu tostadora:\n\n' +
    '📦 **Inventario** — "¿Cuánto stock de café hay?"\n' +
    '💰 **Ventas** — "Vendí 50kg a Jesús a $18/kg"\n' +
    '📥 **Compras** — "Compré 100kg de café verde a $12"\n' +
    '💸 **Gastos** — "Gasté $80 en empaques"\n' +
    '👥 **Clientes** — "¿Cuánto me debe Carlos?"\n' +
    '� **Historial** — "¿Qué hice hoy?"\n' +
    '🎙️ **Audio**: Click en el botón 🎙️ para grabar.\n\n' +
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
  if (el.input.value.length > 3900) {
    el.input.style.borderColor = '#f59e0b';
  } else {
    el.input.style.borderColor = '';
  }
});

// Cleanup al cerrar página
window.addEventListener('beforeunload', () => {
  stopEventPolling();
  if (recognition) {
    try { recognition.stop(); } catch {}
  }
});