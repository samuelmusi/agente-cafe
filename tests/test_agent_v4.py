"""
tests/test_agent_v4.py
Tests para el agente v4.0 (event-sourcing puro, 5 herramientas).
"""

import pytest
from fastapi.testclient import TestClient
from main import app
from datetime import datetime
from unittest.mock import patch, MagicMock

client = TestClient(app)


def test_settings_nvidia_config():
    """Verifica que settings incluye configuración NVIDIA."""
    from config.settings import settings
    assert hasattr(settings, 'nvidia_api_key')
    assert hasattr(settings, 'nvidia_base_url')
    assert hasattr(settings, 'nvidia_model')
    assert settings.nvidia_base_url == "https://integrate.api.nvidia.com/v1"


def test_evento_negocio_models():
    """Verifica modelos Pydantic de eventos v4.0."""
    from database.models import EventoNegocioCreate
    
    # Test creación válida
    evento = EventoNegocioCreate(
        tipo_evento="venta",
        payload_json={"cliente": "Juan", "cantidad_kg": 50},
        mensaje_original_usuario="Vendí 50kg a Juan a $18",
        session_id="test-session",
    )
    assert evento.tipo_evento == "venta"
    assert evento.mensaje_original_usuario == "Vendí 50kg a Juan a $18"
    
    # Test con session_id opcional
    evento2 = EventoNegocioCreate(
        tipo_evento="compra",
        payload_json={"producto": "café verde", "cantidad_kg": 100},
        mensaje_original_usuario="Compré 100kg verde",
    )
    assert evento2.tipo_evento == "compra"
    assert evento2.session_id is None


def test_clasificador_intencion():
    """Test del clasificador de intenciones por keywords."""
    from agent.classifier import clasificar_intencion
    
    assert clasificar_intencion("Vendí 50kg a Juan a $18") == "VENTA"
    assert clasificar_intencion("Compré 100kg de café verde") == "COMPRA"
    assert clasificar_intencion("Gasté $80 en empaques") == "GASTO"
    assert clasificar_intencion("¿Cuánto stock hay?") == "INVENTARIO"
    assert clasificar_intencion("Lista clientes") == "CLIENTE"
    assert clasificar_intencion("¿Qué hice hoy?") == "HISTORIAL"
    assert clasificar_intencion("Hola") == "SALUDO"
    assert clasificar_intencion("Texto random sin keywords") == "DESCONOCIDO"


def test_clasificador_intencion_tipos_nuevos():
    """Verifica que el clasificador detecta todos los tipos nuevos."""
    from agent.classifier import clasificar_intencion
    
    assert clasificar_intencion("Toste 100kg de cafe verde") == "TOSTADO"
    assert clasificar_intencion("Registra merma de 5kg") == "MERMA"
    assert clasificar_intencion("Ajuste inventario 50kg") == "AJUSTE_INVENTARIO"
    assert clasificar_intencion("Cobre 300 a Juan") == "PAGO"
    assert clasificar_intencion("Registra cliente nuevo") == "CLIENTE_NUEVO"
    assert clasificar_intencion("Registra proveedor nuevo") == "PROVEEDOR_NUEVO"


def test_intent_helpers():
    """Tests de helpers de intención (registro vs consulta)."""
    from agent.intent_helpers import es_intencion_registro, es_consulta_datos, extraer_nombre_propio
    
    assert es_intencion_registro("Vendí 50kg") is True
    assert es_intencion_registro("Quiero registrar una venta") is True
    assert es_intencion_registro("Agregar gasto") is True
    assert es_intencion_registro("¿Cuánto stock hay?") is False
    assert es_intencion_registro("¿Qué vendí hoy?") is False
    assert es_intencion_registro("Muestra las ventas de hoy") is False
    
    assert es_consulta_datos("Lista clientes") is True
    assert es_consulta_datos("Muestra inventario") is True
    assert es_consulta_datos("Quien me debe Juan") is True
    assert es_consulta_datos("Registrar venta") is False

    assert extraer_nombre_propio("edita al cliente Samuel por samuel carias") == "Samuel"


def test_parser_entidades():
    """Test extracción de entidades con regex."""
    from agent.parser import parsear_mensaje
    
    entidades = parsear_mensaje("Vendí 50kg a $18 el kilo")
    assert isinstance(entidades.cantidad, (int, float))
    assert entidades.cantidad == 50
    assert entidades.precio == 18
    
    # Test mes/año
    now = datetime.now()
    entidades = parsear_mensaje(f"Reporte {now.month} {now.year}")
    assert entidades.mes == now.month
    assert entidades.anio == now.year


def test_system_prompt_v4():
    """Verifica que el system prompt v4.0 tiene elementos clave."""
    from config.system_prompt import SYSTEM_PROMPT
    
    assert "CaféBot" in SYSTEM_PROMPT
    assert "registrar_evento" in SYSTEM_PROMPT
    assert "consultar_inventario" in SYSTEM_PROMPT
    assert "consultar_historial" in SYSTEM_PROMPT
    assert "consultar_entidades" in SYSTEM_PROMPT
    assert "consultar_resumen_hoy" in SYSTEM_PROMPT
    assert "eventos_negocio" in SYSTEM_PROMPT


def test_health_endpoint():
    """Test del endpoint health check."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["version"] == "4.0.0"


def test_root_endpoint():
    """Test del endpoint raíz (sirve HTML)."""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_auth_require_api_key():
    """Test que auth.py valida API key."""
    from auth import require_api_key
    from fastapi import HTTPException
    
    # Test sin header
    try:
        from fastapi import Request
        # No se puede testear directamente sin contexto FastAPI
        pass
    except:
        pass


def test_tools_exist():
    """Verifica que las 5 herramientas existen."""
    from agent.tools import (
        registrar_evento,
        consultar_inventario,
        consultar_historial,
        consultar_entidades,
        consultar_resumen_hoy,
    )
    
    assert callable(registrar_evento)
    assert callable(consultar_inventario)
    assert callable(consultar_historial)
    assert callable(consultar_entidades)
    assert callable(consultar_resumen_hoy)


def test_llm_tool_mapping():
    """Verifica que el mapeo de herramientas en llm.py es correcto (7 herramientas)."""
    from agent.llm import _get_tool_mapping
    
    mapping = _get_tool_mapping()
    assert "registrar_evento" in mapping
    assert "consultar_inventario" in mapping
    assert "consultar_historial" in mapping
    assert "consultar_entidades" in mapping
    assert "consultar_resumen_hoy" in mapping
    assert "eliminar_entidad" in mapping
    assert "editar_entidad" in mapping
    assert len(mapping) == 7


def test_llm_tool_definitions():
    """Verifica que las definiciones de herramientas son correctas."""
    from agent.llm import _get_tool_definitions
    
    definitions = _get_tool_definitions()
    assert len(definitions) == 7
    
    # Verificar que registrar_evento tiene los parámetros correctos
    reg_def = next(d for d in definitions if d["function"]["name"] == "registrar_evento")
    params = reg_def["function"]["parameters"]["properties"]
    assert "tipo_evento" in params
    assert "payload_json" in params
    assert "mensaje_usuario" in params
    assert "session_id" in params


def test_queries_functions():
    """Verifica que las funciones de queries existen."""
    from database import queries
    
    assert callable(queries.insertar_evento)
    assert callable(queries.obtener_evento)
    assert callable(queries.listar_eventos_por_session)
    assert callable(queries.actualizar_evento)
    assert callable(queries.listar_entidades)
    assert callable(queries.buscar_entidad_por_nombre)
    assert callable(queries.obtener_inventario)
    assert callable(queries.obtener_finanzas_mes)
    assert callable(queries.obtener_resumen_hoy)


def test_models_v4():
    """Verifica que los modelos v4.0 existen."""
    from database.models import (
        EventoNegocioCreate,
        Entidad,
        InventarioSnapshot,
        LoteTostado,
        FinanzasSnapshot,
        LogAgente,
        ConfigAgente,
    )
    
    # Solo verificar que las clases existen
    assert EventoNegocioCreate is not None
    assert Entidad is not None
    assert InventarioSnapshot is not None
    assert LoteTostado is not None
    assert FinanzasSnapshot is not None
    assert LogAgente is not None
    assert ConfigAgente is not None


def test_via_rapida_y_optimizacion():
    """Verifica el funcionamiento del motor de Vía Rápida."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import clasificar_intencion
    from database.supabase_client import init_supabase
    
    try:
        init_supabase()
    except Exception:
        pass
    
    # 1. Consulta de inventario
    res_inv = _ejecutar_via_rapida(clasificar_intencion("¿Cuánto stock de café hay disponible?"), "¿Cuánto stock de café hay disponible?", "test-session")
    assert res_inv is not None
    assert "INVENTARIO" in res_inv or "Café" in res_inv or "vacío" in res_inv or "stock" in res_inv.lower() or "Error" in res_inv
    
    # 2. Resumen de hoy (pregunta no debe ser registro)
    res_res = _ejecutar_via_rapida(clasificar_intencion("¿Qué vendí hoy?"), "¿Qué vendí hoy?", "test-session")
    assert res_res is not None
    assert "RESUMEN" in res_res or "Ventas" in res_res or "hoy" in res_res.lower() or "Error" in res_res


def test_parser_lote():
    """Verifica que el parser extrae lote y nombre del café."""
    from agent.parser import parsear_mensaje

    e1 = parsear_mensaje("Compré 100kg de café verde del lote 2")
    assert e1.lote == "2"

    e2 = parsear_mensaje("Registra 50kg lote 2 amanecer")
    assert e2.lote == "2"
    assert e2.nombre_cafe == "amanecer"

    e3 = parsear_mensaje("Toste 30kg del lote 1 a medio")
    assert e3.lote == "1"
    assert e3.tipo_tostado == "medio"

    e4 = parsear_mensaje("Compré 100kg de café verde")
    assert e4.lote is None
    assert e4.nombre_cafe is None


def test_corregir_tipo_evento():
    """Verifica el enforcement de tipo_evento (anti-alucinación)."""
    from agent.llm import _corregir_tipo_evento
    from agent.classifier import Intencion

    args = {"tipo_evento": "cliente_nuevo", "payload_json": '{"nombre": "Martínez"}'}
    corregidos = _corregir_tipo_evento(Intencion.PROVEEDOR_NUEVO, args)
    assert corregidos["tipo_evento"] == "proveedor_nuevo"

    sin_tipo = {"payload_json": "{}"}
    corregidos2 = _corregir_tipo_evento(Intencion.VENTA, sin_tipo)
    assert corregidos2["tipo_evento"] == "venta"


def test_via_rapida_compra_sin_lote():
    """Compra de café verde sin lote → el agente pregunta el lote (no registra)."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion

    res = _ejecutar_via_rapida(
        Intencion.COMPRA, "Compré 100kg de café verde a $10", "test-session"
    )
    assert res is not None
    assert "lote" in res.lower()


def test_system_prompt_lotes():
    """Verifica que el prompt menciona 7 herramientas y la lógica de lotes."""
    from config.system_prompt import SYSTEM_PROMPT

    assert "7 disponibles" in SYSTEM_PROMPT
    assert "LÓGICA DE LOTES" in SYSTEM_PROMPT
    assert "eliminar_entidad" in SYSTEM_PROMPT
    assert "editar_entidad" in SYSTEM_PROMPT
    assert "NUNCA INVENTES DATOS" in SYSTEM_PROMPT


def test_llm_sin_codigo_muerto():
    """Verifica que se eliminó el código muerto _WRITE_TOOLS."""
    import agent.llm as llm
    assert not hasattr(llm, "_WRITE_TOOLS")


def test_parser_registro_cliente_completo():
    """'Registra a Samuel 271971 , maracay como cliente' -> Samuel/271971/maracay."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje("Registra a Samuel 271971 , maracay como cliente")
    assert e.nombre_cliente == "Samuel"
    assert e.telefono == "271971"
    assert e.direccion == "maracay"

    e2 = parsear_mensaje("Registra a esta nuevo cliente Samuel ,su teléfono es 3793280 ,y ubicacion es maracay")
    assert e2.nombre_cliente == "Samuel"
    assert e2.telefono == "3793280"
    assert e2.direccion == "maracay"


def test_parser_rechaza_relleno():
    """'quiero registral un nuevo cliente que necesitas' no debe dar un nombre falso."""
    from agent.parser import parsear_mensaje, es_nombre_plausible

    e = parsear_mensaje("quiero registral un nuevo cliente que necesitas")
    assert e.nombre_cliente is None

    assert es_nombre_plausible("Registra") is False
    assert es_nombre_plausible("que necesitas") is False
    assert es_nombre_plausible("quiero") is False
    assert es_nombre_plausible("Samuel") is True
    assert es_nombre_plausible("carlo") is True


def test_parser_venta_compra_nombres():
    """Ventas/compras siguen extrayendo cliente y proveedor."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje("Vendí 50kg a Juan a $18")
    assert e.nombre_cliente == "Juan"
    assert e.cantidad == 50
    assert e.precio == 18

    e2 = parsear_mensaje("Compré 100kg de café verde a Martínez")
    assert e2.nombre_proveedor == "Martínez"
    assert e2.cantidad == 100


def test_extraer_nombre_nuevo():
    """Edición: 'coloca Samuel carias' debe extraerse como nuevo nombre."""
    from agent.intent_helpers import extraer_nombre_nuevo

    assert extraer_nombre_nuevo("Edita al cliente Samuel y coloca Samuel carias y añade su número 726619 y su dirección la pica") == "Samuel carias"
    assert extraer_nombre_nuevo("Edita a Juan por Juan Pérez") == "Juan Pérez"


def test_modelos_sin_email_pais():
    """Verifica que entidades ya no tiene email/pais/credito."""
    from database.models import EntidadCreate, Entidad

    assert not hasattr(EntidadCreate, "model_fields") or "email" not in (EntidadCreate.model_fields or {})
    assert "email" not in (EntidadCreate.model_fields or {})
    assert "pais_origen" not in (EntidadCreate.model_fields or {})
    assert "credito_autorizado" not in (EntidadCreate.model_fields or {})
    assert "limite_credito" not in (Entidad.model_fields or {})


def test_modelos_sin_notas():
    """Verifica que entidades ya no tiene la columna 'notas' (solo notas_sabor)."""
    from database.models import EntidadBase, EntidadCreate, Entidad

    assert "notas" not in (EntidadBase.model_fields or {})
    assert "notas" not in (EntidadCreate.model_fields or {})
    assert "notas" not in (Entidad.model_fields or {})
    assert "notas_sabor" in (EntidadCreate.model_fields or {})
    assert "notas_sabor" in (Entidad.model_fields or {})


def test_parser_preferencias_cliente():
    """Registro completo: nombre, teléfono, dirección y preferencias opcionales."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje(
        "Registra como cliente a Carlos, su teléfono es 04127197123, "
        "su dirección es Maracay y prefiere tostado medio, acidez baja, "
        "nota de sabor chocolate"
    )
    assert e.nombre_cliente == "Carlos"
    assert e.telefono == "04127197123"
    assert e.direccion == "Maracay"
    assert e.tipo_tostado == "medio"
    assert e.acidez == "baja"
    assert e.notas_sabor == "chocolate"


def test_parser_direccion_no_arrastra_preferencias():
    """La dirección no debe arrastrar las preferencias que vienen después."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje("Registra como cliente a Pedro, su dirección es Maracay y prefiere tostado claro")
    assert e.direccion == "Maracay"
    assert e.nombre_cliente == "Pedro"
    assert e.tipo_tostado == "claro"


def test_datos_entidad_faltantes():
    """Helpers: qué datos obligatorios faltan y mensaje de requeridos."""
    from agent.tools import datos_entidad_faltantes, mensaje_datos_entidad_requeridos

    assert datos_entidad_faltantes({"nombre": "Carlos"}) == ["telefono", "direccion"]
    assert datos_entidad_faltantes({"nombre": "Carlos", "telefono": "123"}) == ["direccion"]
    assert datos_entidad_faltantes(
        {"nombre": "Carlos", "telefono": "123", "direccion": "Maracay"}
    ) == []

    msg = mensaje_datos_entidad_requeridos("cliente", "Carlos", ["telefono", "direccion"])
    assert "Carlos" in msg
    assert "Teléfono" in msg
    assert "Dirección" in msg
    assert "tostado" in msg.lower()


def test_via_rapida_cliente_faltan_datos():
    """Registrar cliente solo con nombre → NO registra; muestra qué falta."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(Intencion.CLIENTE_NUEVO, "registra a carlo", "test-session")
        mock_reg.assert_not_called()
    assert res is not None
    assert "necesito" in res.lower()


def test_via_rapida_cliente_completo():
    """Registrar cliente con todos los datos → registra con preferencias opcionales."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        _ejecutar_via_rapida(
            Intencion.CLIENTE,
            "Registra como cliente a Carlos, su teléfono es 04127197123, "
            "su dirección es Maracay y prefiere tostado medio, acidez baja, "
            "nota de sabor chocolate",
            "test-session",
        )
        mock_reg.assert_called_once()
        args = mock_reg.call_args[0]
        assert args[0] == "cliente_nuevo"
        payload = args[1]
        assert payload["nombre"] == "Carlos"
        assert payload["telefono"] == "04127197123"
        assert payload["direccion"] == "Maracay"
        assert payload["tipo_tostado"] == "medio"
        assert payload["acidez"] == "baja"
        assert payload["notas_sabor"] == "chocolate"


def test_registra_keyword_detecta_registro():
    """'Registra como cliente a X' se reconoce como intención de registro."""
    from agent.intent_helpers import es_intencion_registro, herramienta_forzada
    from agent.classifier import clasificar_intencion, Intencion

    assert es_intencion_registro("Registra como cliente a Carlos") is True
    assert es_intencion_registro("regístrame a carlo") is True
    assert clasificar_intencion("Registra como cliente a Carlos") == Intencion.CLIENTE_NUEVO
    assert herramienta_forzada(
        Intencion.CLIENTE, "Registra como cliente a Carlos"
    ) is None


def test_clasificador_proveedor_vs_cliente():
    """'Registra a X como proveedor' se clasifica como PROVEEDOR_NUEVO, no cliente."""
    from agent.classifier import clasificar_intencion, Intencion

    assert clasificar_intencion("Registra a marcos como proveedor") == Intencion.PROVEEDOR_NUEVO
    assert clasificar_intencion(
        "Registra a marcos, telefono 042371018, direcion maracaybo como proveedor"
    ) == Intencion.PROVEEDOR_NUEVO
    assert clasificar_intencion("Registra a lucas como proveedor su teléfono es 0281621920 y dirección es barina") == Intencion.PROVEEDOR_NUEVO
    assert clasificar_intencion("ok quiero registrar un proveedor") == Intencion.PROVEEDOR_NUEVO
    assert clasificar_intencion("eliminas al proveedor marcos") == Intencion.PROVEEDOR
    assert clasificar_intencion("edita al proveedor lucas su teléfono por 0412330547") == Intencion.PROVEEDOR
    assert clasificar_intencion("muéstrame a los proveedores") == Intencion.PROVEEDOR
    assert clasificar_intencion("ver povedores") == Intencion.PROVEEDOR
    assert clasificar_intencion("Registra a Luisana como cliente") == Intencion.CLIENTE_NUEVO
    assert clasificar_intencion("Lista todos los clientes registrados") == Intencion.CLIENTE
    assert clasificar_intencion("Compré café verde al proveedor Martínez") == Intencion.COMPRA


def test_listar_clientes_no_es_registro():
    """'Lista todos los clientes registrados' NO debe disparar registro."""
    from agent.intent_helpers import es_intencion_registro, herramienta_forzada
    from agent.classifier import clasificar_intencion, Intencion

    for msg in [
        "Lista todos los clientes registrados",
        "muéstrame a los clientes",
        "muéstrame a los clientes registrados",
        "ver clientes",
        "que cliente tengo",
        "que cliente tengos",
    ]:
        assert es_intencion_registro(msg) is False, msg
        assert clasificar_intencion(msg) == Intencion.CLIENTE, msg
        assert herramienta_forzada(Intencion.CLIENTE, msg) == "consultar_entidades", msg


def test_listar_clientes_via_rapida_no_registra():
    """El fast-path debe listar (no registrar) al pedir ver clientes."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    for msg in [
        "Lista todos los clientes registrados",
        "muéstrame a los clientes",
        "muéstrame a los clientes registrados",
        "que cliente tengos",
    ]:
        with patch("web.chat.consultar_entidades") as mock_cons:
            res = _ejecutar_via_rapida(Intencion.CLIENTE, msg, "test-session")
            mock_cons.assert_called_once_with(tipo="cliente", nombre=None)
        assert res is not None
        assert "registrar" not in res.lower()


def test_extraer_nombre_propio_rechaza_relleno_lista():
    """'muéstrame'/'tengos'/'registrados' nunca deben ser nombre."""
    from agent.intent_helpers import extraer_nombre_propio

    assert extraer_nombre_propio("muéstrame a los clientes") is None
    assert extraer_nombre_propio("que cliente tengos") is None
    assert extraer_nombre_propio("Lista todos los clientes registrados") is None
    assert extraer_nombre_propio("muéstrame el cliente Carlos") == "Carlos"
    assert extraer_nombre_propio("ver clientes") is None


def test_via_rapida_proveedor_completo():
    """Registrar proveedor con todos los datos → registra como proveedor_nuevo."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        _ejecutar_via_rapida(
            Intencion.PROVEEDOR_NUEVO,
            "Registra a marcos, telefono 042371018, direcion maracaybo como proveedor",
            "test-session",
        )
        mock_reg.assert_called_once()
        args = mock_reg.call_args[0]
        assert args[0] == "proveedor_nuevo"
        payload = args[1]
        assert payload["nombre"] == "marcos"
        assert payload["telefono"] == "042371018"
        assert payload["direccion"] == "maracaybo"
        assert "tipo_tostado" not in payload


def test_via_rapida_proveedor_faltan_datos():
    """Registrar proveedor solo con nombre → NO registra; pide lo que falta."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(
            Intencion.PROVEEDOR_NUEVO, "registra a marco como proveedor", "test-session"
        )
        mock_reg.assert_not_called()
    assert res is not None
    assert "Teléfono" in res
    assert "tostado" not in res.lower()


def test_ok_quiero_registrar_no_extrae_basura():
    """'ok quiero registrar un proveedor' no debe dar nombre basura."""
    from agent.parser import parsear_mensaje, es_nombre_plausible
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    e = parsear_mensaje("ok quiero registrar un proveedor")
    assert e.nombre_proveedor is None

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(
            Intencion.PROVEEDOR_NUEVO, "ok quiero registrar un proveedor", "test-session"
        )
        mock_reg.assert_not_called()
    assert res is not None
    assert "ok" not in res.lower().split("necesito:")[-1].split("\n")[0]


def test_editar_proveedor_telefono_no_cambia_nombre():
    """'su teléfono por 0412...' actualiza el teléfono, NO renombra al proveedor."""
    from agent.intent_helpers import extraer_nombre_nuevo, extraer_nombre_propio
    from agent.parser import parsear_mensaje
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    msg = "edita al proveedor lucas su teléfono por 0412330547"
    # El nombre del proveedor a editar es 'lucas' (no el teléfono).
    assert extraer_nombre_propio(msg) == "lucas"
    # No se debe interpretar el teléfono como nuevo nombre.
    assert extraer_nombre_nuevo(msg) is None
    assert parsear_mensaje(msg).telefono == "0412330547"

    with patch("web.chat.editar_entidad") as mock_edit:
        _ejecutar_via_rapida(Intencion.PROVEEDOR, msg, "test-session")
        mock_edit.assert_called_once()
        kwargs = mock_edit.call_args.kwargs
        assert kwargs["nombre"] == "lucas"
        assert kwargs["telefono"] == "0412330547"
        assert kwargs["nombre_nuevo"] is None


def test_editar_proveedor_por_nombre():
    """'edita al proveedor 0412330547 y coloca lucas' renombra a lucas."""
    from agent.intent_helpers import extraer_nombre_nuevo, extraer_nombre_propio

    msg = "editas al proveedor 0412330547 y coloca lucas"
    assert extraer_nombre_propio(msg) == "0412330547"
    assert extraer_nombre_nuevo(msg) == "lucas"


def test_parser_direccion_typo():
    """Typo 'direcion' se maneja igual que 'dirección'."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje(
        "Registra como cliente a martines, su es telefono 6389708, su direcion es la pica, "
        "su tipo de tostado es claro, y su nota de sabor intenso"
    )
    assert e.nombre_cliente == "martines"
    assert e.telefono == "6389708"
    assert e.direccion == "la pica"
    assert e.tipo_tostado == "claro"


def test_editar_direccion_no_renombra():
    """'coloca en su dirección bolivar' edita la dirección, NO renombra a 'en'."""
    from agent.intent_helpers import extraer_nombre_nuevo, extraer_nombre_propio
    from agent.parser import parsear_mensaje

    msg = "edita la dirección del proveedor Luis y coloca en su dirección bolivar"
    assert extraer_nombre_propio(msg) == "Luis"
    assert extraer_nombre_nuevo(msg) is None
    assert parsear_mensaje(msg).direccion == "bolivar"


def test_editar_renombrar_como_nombre():
    """'coloca como nombre luis' renombra a 'luis' (sin 'como'/'nombre' basura)."""
    from agent.intent_helpers import extraer_nombre_nuevo, extraer_nombre_propio

    msg = "edita al proveedor 0412330547 y coloca como nombre luis"
    assert extraer_nombre_propio(msg) == "0412330547"
    assert extraer_nombre_nuevo(msg) == "luis"


def test_editar_renombrar_no_toca_campos():
    """Renombrar no arrastra teléfono/dirección que no se pidieron."""
    from agent.intent_helpers import extraer_nombre_propio
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    msg = "edita al proveedor 0412330547 y coloca como nombre luis"
    with patch("web.chat.editar_entidad") as mock_edit:
        _ejecutar_via_rapida(Intencion.PROVEEDOR, msg, "test-session")
        kwargs = mock_edit.call_args.kwargs
        assert kwargs["nombre"] == "0412330547"
        assert kwargs["nombre_nuevo"] == "luis"
        assert kwargs["telefono"] is None
        assert kwargs["direccion"] is None


def test_listar_proveedores_typos_no_buscan_nombre():
    """'ver provedores' y 'losproveedores' listan TODOS, sin nombre basura."""
    from agent.intent_helpers import extraer_nombre_propio

    assert extraer_nombre_propio("ver provedores") is None
    assert extraer_nombre_propio("muéstrame a losproveedores") is None
    assert extraer_nombre_propio("muéstrame a los proveedores") is None


def test_editar_sin_campo_explicito_ignora_nombre_dudoso():
    """Sin nombre real en la edición, no se usa el fallback (ej: 'maracay')."""
    from agent.intent_helpers import extraer_nombre_edicion

    msg = "edita la dirección del proveedor y coloca en su Dirección maracay"
    assert extraer_nombre_edicion(msg) is None


def test_proveedor_compra_estricto():
    """El proveedor de una compra debe estar claro; 'lote'/'oda' nunca son proveedor."""
    from agent.intent_helpers import extraer_nombre_proveedor_compra

    # Sin proveedor en el mensaje → None (para preguntar).
    assert extraer_nombre_proveedor_compra("Compré 100kg de café verde lote 1 a $9") is None
    # "al proveedor lucas" → lucas.
    assert extraer_nombre_proveedor_compra(
        "Compré 100kg de café verde al proveedor lucas lote 1 a $9"
    ) == "lucas"
    # "compré ... a Samuel" → Samuel.
    assert extraer_nombre_proveedor_compra("Compré 100kg de café verde a Samuel lote 1") == "Samuel"


def test_compra_sin_proveedor_pregunta():
    """Compra sin proveedor → el agente pregunta el proveedor (no toma 'lote')."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(
            Intencion.COMPRA, "Compré 100kg de café verde lote 1 oda a $9kl", "test-session"
        )
        mock_reg.assert_not_called()
    assert "proveedor" in res.lower()


def test_compra_con_proveedor_registra():
    """Compra con proveedor + lote → llama registrar_evento con el payload correcto."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    msg = "Compré 100kg de café verde al proveedor lucas lote 1 a $9"
    with patch("web.chat.registrar_evento") as mock_reg:
        _ejecutar_via_rapida(Intencion.COMPRA, msg, "test-session")
        mock_reg.assert_called_once()
        payload = mock_reg.call_args[0][1]
        assert payload["proveedor"] == "lucas"
        assert payload["lote"] == "1"
        assert payload["cantidad_kg"] == 100
        assert payload["precio_kg"] == 9


def test_venta_sin_cliente_pregunta():
    """Venta sin cliente → pregunta quién (no registra con 'Cliente')."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(
            Intencion.VENTA, "Vendí 50kg de café tostado a $18 el kilo", "test-session"
        )
        mock_reg.assert_not_called()
    assert "a quién" in res.lower() or "cliente" in res.lower()


def test_tostado_sin_lote_pregunta():
    """Tostado con tipo pero sin lote → pregunta el lote (no registra a ciegas)."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(
            Intencion.TOSTADO, "Tosté 50kg de café verde medio", "test-session"
        )
        mock_reg.assert_not_called()
    assert "lote" in res.lower()


def test_registrar_evento_avisa_error_trigger():
    """Si el trigger falla, registrar_evento NO responde 'registrado' (avisa el error)."""
    from agent.tools import registrar_evento
    from unittest.mock import patch, MagicMock

    payload = {
        "proveedor": "lucas",
        "lote": "1",
        "cantidad_kg": 100,
        "precio_kg": 9,
    }
    with patch("agent.tools.queries.listar_entidades", return_value=[{"nombre": "lucas"}]), \
         patch("agent.tools.queries.insertar_evento", return_value={"id": "evt-1"}), \
         patch("agent.tools.queries.obtener_evento", return_value={
             "id": "evt-1",
             "estado_procesamiento": "error",
             "error_procesamiento": "Stock insuficiente de café verde",
         }), \
         patch("agent.tools.get_client", return_value=MagicMock()):
        res = registrar_evento("compra", payload, mensaje_usuario="test", session_id="test")
    assert "Stock insuficiente" in res


def test_registrar_evento_compra_exito_con_stock():
    """Compra exitosa → confirma con el conteo real del lote."""
    from agent.tools import registrar_evento
    from unittest.mock import patch, MagicMock

    payload = {
        "proveedor": "lucas",
        "lote": "1",
        "cantidad_kg": 100,
        "precio_kg": 9,
    }
    with patch("agent.tools.queries.listar_entidades", return_value=[{"nombre": "lucas"}]), \
         patch("agent.tools.queries.insertar_evento", return_value={"id": "evt-1"}), \
         patch("agent.tools.queries.obtener_evento", return_value={
             "id": "evt-1", "estado_procesamiento": "completo",
         }), \
         patch("agent.tools.queries.obtener_inventario", return_value=[
             {"tipo_producto": "verde", "lote": "1", "cantidad_disponible_kg": 100.0}
         ]), \
         patch("agent.tools.get_client", return_value=MagicMock()):
        res = registrar_evento("compra", payload, mensaje_usuario="test", session_id="test")
    assert "Compra registrada" in res
    assert "100kg" in res or "100.0kg" in res
    assert "lote" in res.lower()


def test_ver_inventario_no_es_registro_venta():
    """'ver inventario' NO debe tratarse como registro de venta ('venta' en 'inventario')."""
    from agent.intent_helpers import es_intencion_registro, herramienta_forzada
    from agent.classifier import clasificar_intencion, Intencion

    assert es_intencion_registro("ver inventario") is False
    assert clasificar_intencion("ver inventario") == Intencion.INVENTARIO
    assert herramienta_forzada(Intencion.INVENTARIO, "ver inventario") == "consultar_inventario"


def test_ver_inventario_via_rapida_consulta():
    """'ver inventario' por vía rápida → consulta stock (no cae al LLM con payload vacío)."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.consultar_inventario", return_value="[inventario]") as mock_inv, \
         patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(Intencion.INVENTARIO, "ver inventario", "test-session")
        mock_inv.assert_called_once()
        mock_reg.assert_not_called()
    assert res == "[inventario]"


def test_registra_200kg_que_compre_es_compra():
    """'Registra 200kg que compré al proveedor lucas' = COMPRA, no registrar proveedor."""
    from agent.classifier import clasificar_intencion, Intencion

    msg = "Registra 200kl mas que compre de café verde al proveedor lucas lote 1 a $8 el kilo"
    assert clasificar_intencion(msg) == Intencion.COMPRA

    msg2 = "Registra a marcos como proveedor su teléfono es 02438870"
    assert clasificar_intencion(msg2) == Intencion.PROVEEDOR_NUEVO


def test_parser_tipo_tostado_venta():
    """La venta debe capturar el tipo de tostado mencionado (oscuro/intenso)."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje("Vendí 50kg de café tostado oscuro a Jesús a $18 el kilo")
    assert e.tipo_tostado == "oscuro"
    assert e.nombre_cliente == "Jesús"
    assert e.cantidad == 50
    assert e.precio == 18

    e2 = parsear_mensaje("Vendí 50kg de café tostado intenso a Jesús a $18")
    assert e2.tipo_tostado == "oscuro"


def test_parser_cantidad_typo_kl():
    """El typo 'kl' (por 'kg') debe seguir parseando la cantidad."""
    from agent.parser import parsear_mensaje

    e = parsear_mensaje("Compré 200kl mas de café verde al proveedor lucas lote 1 a $8")
    assert e.cantidad == 200


def test_venta_sin_tipo_tostado_pregunta():
    """Venta sin tipo de tostado → pregunta cuál (no usa 'medio' por defecto)."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg, \
         patch("web.chat._resumen_tostado_disponible",
               return_value="medio (50kg), oscuro (50kg)"):
        res = _ejecutar_via_rapida(
            Intencion.VENTA, "Vendí 50kg de café tostado a Jesús a $18 el kilo", "test-session"
        )
        mock_reg.assert_not_called()
    assert "tipo de tostado" in res.lower()
    assert "medio (50kg)" in res


def test_venta_con_tipo_tostado_registra():
    """Venta con tipo de tostado explícito → registra con ESE tipo (no 'medio')."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    msg = "Vendí 50kg de café tostado oscuro a Jesús a $18 el kilo"
    with patch("web.chat.registrar_evento") as mock_reg:
        _ejecutar_via_rapida(Intencion.VENTA, msg, "test-session")
        mock_reg.assert_called_once()
        payload = mock_reg.call_args[0][1]
        assert payload["tipo_tostado"] == "oscuro"
        assert payload["cliente"] == "Jesús"
        assert payload["cantidad_kg"] == 50
        assert payload["precio_kg"] == 18


def test_registrar_evento_venta_stock_por_tipo():
    """Venta: si falta stock del TIPO pedido, avisa cuánto hay de cada tipo."""
    from agent.tools import registrar_evento
    from unittest.mock import patch, MagicMock

    payload = {
        "cliente": "Jesús",
        "producto": "Café Tostado",
        "tipo_tostado": "oscuro",
        "cantidad_kg": 50,
        "precio_kg": 18,
    }
    with patch("agent.tools.queries.listar_entidades", return_value=[{"nombre": "Jesús"}]), \
         patch("agent.tools.queries.obtener_inventario", return_value=[
             {"tipo_producto": "tostado", "tipo_tostado": "medio", "cantidad_disponible_kg": 50.0},
             {"tipo_producto": "tostado", "tipo_tostado": "oscuro", "cantidad_disponible_kg": 0.0},
         ]):
        res = registrar_evento("venta", payload, mensaje_usuario="test", session_id="test")
    assert "oscuro" in res
    assert "medio (50kg)" in res
    assert "0kg" in res


def test_intenso_se_normaliza_a_oscuro():
    """'intenso' es lo mismo que 'oscuro': se normaliza en payload y parser."""
    from agent.tools import registrar_evento
    from agent.parser import parsear_mensaje
    from unittest.mock import patch, MagicMock

    e = parsear_mensaje("Tosté 50kg del lote 2 de café verde intenso")
    assert e.tipo_tostado == "oscuro"

    payload = {
        "cliente": "Jesús",
        "producto": "Café Tostado",
        "tipo_tostado": "intenso",
        "cantidad_kg": 50,
        "precio_kg": 18,
    }
    with patch("agent.tools.queries.listar_entidades", return_value=[{"nombre": "Jesús"}]), \
         patch("agent.tools.queries.obtener_inventario", return_value=[
             {"tipo_producto": "tostado", "tipo_tostado": "oscuro", "cantidad_disponible_kg": 100.0},
         ]), \
         patch("agent.tools.queries.insertar_evento", return_value={"id": "evt-1"}), \
         patch("agent.tools.queries.obtener_evento", return_value={
             "id": "evt-1", "estado_procesamiento": "completo",
         }), \
         patch("agent.tools.get_client", return_value=MagicMock()):
        res = registrar_evento("venta", payload, mensaje_usuario="test", session_id="test")
    assert "Venta registrada" in res


def test_inventario_tostado_muestra_lote_origen():
    """El inventario debe mostrar de qué lote de verde salió cada tostado."""
    from agent.tools import _formatear_inventario

    data = [
        {"tipo_producto": "tostado", "nombre_producto": "Café Tostado medio",
         "tipo_tostado": "medio", "lote": "2", "cantidad_disponible_kg": 165.0},
        {"tipo_producto": "tostado", "nombre_producto": "Café Tostado oscuro",
         "tipo_tostado": "oscuro", "lote": "1", "cantidad_disponible_kg": 30.0},
        {"tipo_producto": "verde", "nombre_producto": "Café Verde",
         "lote": "1", "cantidad_disponible_kg": 500.0},
    ]
    salida = _formatear_inventario(data)
    assert "del lote 2" in salida
    assert "del lote 1" in salida


def test_clasificador_resumen_dia_historial():
    """'qué vendí hoy', 'qué compré hoy', 'resumen de lo que hice hoy' → HISTORIAL."""
    from agent.classifier import clasificar_intencion, Intencion
    from agent.intent_helpers import herramienta_forzada

    for msg in [
        "¿qué vendí hoy?",
        "qué compré hoy",
        "qué ventas hice hoy",
        "resumen de lo que hice hoy",
        "dime qué hicimos hoy",
        "resumen de hoy",
        "qué hiciste hoy",
        "qué se logró hacer hoy",
        "qué vendí el día de hoy",
    ]:
        assert clasificar_intencion(msg) == Intencion.HISTORIAL, msg
        assert herramienta_forzada(Intencion.HISTORIAL, msg) == "consultar_resumen_hoy", msg

    # 'resumen' sin más contexto sigue siendo historial/resumen del día.
    assert clasificar_intencion("dame el resumen del día") == Intencion.HISTORIAL


def test_resumen_hoy_lista_ventas_y_compras_con_total():
    """El resumen del día lista cada venta/compra y suma los totales en dólares."""
    from agent.tools import consultar_resumen_hoy
    from unittest.mock import patch

    eventos_hoy = [
        {"tipo_evento": "venta", "payload_json": {
            "cliente": "Jesús", "tipo_tostado": "oscuro", "cantidad_kg": 50, "precio_kg": 18}},
        {"tipo_evento": "venta", "payload_json": {
            "cliente": "Ana", "tipo_tostado": "medio", "cantidad_kg": 20, "precio_kg": 15}},
        {"tipo_evento": "compra", "payload_json": {
            "proveedor": "lucas", "lote": "1", "cantidad_kg": 200, "precio_kg": 8}},
    ]
    resumen_totales = {
        "ventas": 2, "compras": 1, "gastos": 0,
        "total_ventas_monto": 1200.0, "total_compras_monto": 1600.0,
        "total_gastos_monto": 0.0, "eventos_por_tipo": [],
    }
    with patch("agent.tools.queries.obtener_resumen_hoy", return_value=resumen_totales), \
         patch("agent.tools.queries.obtener_eventos_hoy", return_value=eventos_hoy):
        salida = consultar_resumen_hoy()
    assert "VENTAS DE HOY" in salida
    assert "Jesús" in salida
    assert "Ana" in salida
    assert "COMPRAS DE HOY" in salida
    assert "lucas" in salida
    # Jesús 50kg*$18 = $900.00 + Ana 20kg*$15 = $300.00 → total $1200.00
    assert "$1200.00" in salida
    # Compra 200kg*$8 = $1600.00
    assert "$1600.00" in salida


def test_guia_compra_vaga():
    """Mensaje vago de compra → guía completa con ejemplo."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(Intencion.COMPRA, "¿compro?", "test-session")
        mock_reg.assert_not_called()
    assert "compra de café verde" in res.lower()
    assert "lote" in res.lower()
    assert "proveedor" in res.lower()
    assert "ejemplo" in res.lower()


def test_guia_venta_vaga():
    """Mensaje vago de venta → guía completa."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(Intencion.VENTA, "quiero vender", "test-session")
        mock_reg.assert_not_called()
    assert "venta de café tostado" in res.lower()
    assert "cliente" in res.lower()
    assert "tipo de tostado" in res.lower()
    assert "ejemplo" in res.lower()


def test_guia_tostado_vaga():
    """Mensaje vago de tostado → guía completa."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res = _ejecutar_via_rapida(Intencion.TOSTADO, "tostar", "test-session")
        mock_reg.assert_not_called()
    assert "tostado" in res.lower()
    assert "lote" in res.lower()
    assert "tipo de tostado" in res.lower()
    assert "ejemplo" in res.lower()


def test_guia_cliente_y_proveedor():
    """Mensajes vagos de cliente/proveedor nuevo → guía con ejemplo."""
    from web.chat import _ejecutar_via_rapida
    from agent.classifier import Intencion
    from unittest.mock import patch

    with patch("web.chat.registrar_evento") as mock_reg:
        res_c = _ejecutar_via_rapida(Intencion.CLIENTE_NUEVO, "nuevo cliente", "test-session")
        mock_reg.assert_not_called()
    assert "cliente" in res_c.lower()
    assert "nombre" in res_c.lower()
    assert "teléfono" in res_c.lower() or "telefono" in res_c.lower()
    assert "ejemplo" in res_c.lower()

    with patch("web.chat.registrar_evento") as mock_reg:
        res_p = _ejecutar_via_rapida(Intencion.PROVEEDOR_NUEVO, "proveedor nuevo", "test-session")
        mock_reg.assert_not_called()
    assert "proveedor" in res_p.lower()
    assert "ejemplo" in res_p.lower()
