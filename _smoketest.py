"""Script temporal para verificar imports del proyecto."""
import sys
sys.path.insert(0, '.')

print('=== Probando imports reales ===\n')

tests = []

def t(name, fn):
    try:
        result = fn()
        tests.append((name, True, result))
    except Exception as e:
        tests.append((name, False, f'{type(e).__name__}: {e}'))

def t1():
    from config.settings import settings
    return f'app_name={settings.app_name}, model={settings.groq_model}, secret_ok={len(settings.secret_key) > 10}'

def t2():
    from config.system_prompt import SYSTEM_PROMPT
    return f'prompt tiene {len(SYSTEM_PROMPT)} chars'

def t3():
    from agent.classifier import clasificar_intencion, Intencion
    return f'clasificar("hola")={clasificar_intencion("hola").value}, clasificar("cuánto inventario")={clasificar_intencion("cuánto inventario").value}'

def t4():
    from agent.parser import parsear_mensaje
    e = parsear_mensaje('vendí 50 kg a $18 en junio 2026')
    return f'cantidad={e.cantidad}, precio={e.precio}, mes={e.mes}, anio={e.anio}'

def t5():
    from agent.intent_helpers import es_intencion_registro, es_consulta_datos, extraer_nombre_propio, herramienta_lectura_forzada
    a = es_intencion_registro('quiero registrar un cliente')
    b = es_consulta_datos('cuánto clientes tengo')
    n = extraer_nombre_propio('cuánto le debe Jesús')
    from agent.classifier import Intencion
    tool = herramienta_lectura_forzada(Intencion.INVENTARIO, 'cuánto stock hay')
    return f'registro={a}, consulta={b}, nombre={n!r}, tool_forzada={tool!r}'

def t6():
    from utils.helpers import formato_usd, formato_fecha, nombre_mes, truncar
    return f'usd(1234.5)={formato_usd(1234.5)}, mes(6)={nombre_mes(6)}, fecha={formato_fecha("2026-07-13")}'

def t7():
    from database.models import (
        ClienteCreate, VentaCreate, CompraCreate,
        GastoCreate, PagoCreate, CierreMesCreate
    )
    return 'ClienteCreate, VentaCreate, CompraCreate, GastoCreate, PagoCreate, CierreMesCreate'

def t8():
    from database.supabase_client import init_supabase, get_client
    return 'init_supabase, get_client'

def t9():
    from database import queries
    funcs = [x for x in dir(queries) if not x.startswith('_')]
    return f'{len(funcs)} funciones públicas'

def t10():
    from agent import tools
    funcs = [x for x in dir(tools) if not x.startswith('_') and callable(getattr(tools, x))]
    return f'{len(funcs)} herramientas: {", ".join(funcs)}'

def t11():
    from agent.llm import _WRITE_TOOLS, _get_tool_definitions
    from agent.tools import (
        registrar_venta, registrar_compra, registrar_gasto,
        consultar_inventario, consultar_reporte, cerrar_mes,
        buscar_cliente, listar_clientes, editar_cliente,
        eliminar_cliente, consultar_deuda_cliente, registrar_pago,
        listar_ventas, listar_proveedores, registrar_cliente,
        consultar_esquema_tabla,
    )
    return f'{len(_WRITE_TOOLS)} write-tools, {len(_get_tool_definitions())} tool defs'

def t12():
    from agent.tools import consultar_esquema_tabla
    return f'consultar_esquema_tabla signature OK'

def t13():
    from agent.tools import registrar_venta, registrar_compra, registrar_gasto, registrar_cliente, registrar_pago
    return 'funciones de registro disponibles'

def t14():
    from database.schema_info import INTENCION_TABLA, TABLAS, formatear_esquema_tabla, listar_tablas_disponibles
    return f'{len(TABLAS)} tablas catalogadas, {len(INTENCION_TABLA)} intenciones, {len(listar_tablas_disponibles())} tablas disp.'

def t15():
    from actions import inventario, ventas, compras, contabilidad, clientes, cierre_mes
    return f'6 routers importados: {[r.router.prefix if hasattr(r, "router") else "?" for r in [inventario, ventas, compras, contabilidad, clientes, cierre_mes]]}'

t('1. config.settings', t1)
t('2. config.system_prompt', t2)
t('3. agent.classifier', t3)
t('4. agent.parser', t4)
t('5. agent.intent_helpers', t5)
t('6. utils.helpers', t6)
t('7. database.models', t7)
t('8. database.supabase_client', t8)
t('9. database.queries', t9)
t('10. agent.tools (module)', t10)
t('11. agent.llm internals', t11)
t('12. agent.tools.consultar_esquema_tabla', t12)
t('13. agent.tools (registros)', t13)
t('14. database.schema_info', t14)
t('15. actions routers', t15)

ok = sum(1 for _, s, _ in tests if s)
fail = sum(1 for _, s, _ in tests if not s)

print(f'Resultado: {ok}/{len(tests)} OK\n')
for name, success, msg in tests:
    icon = '[OK]  ' if success else '[FAIL]'
    print(f'{icon} {name}')
    if success:
        print(f'       {msg}')
    else:
        print(f'       {msg}')

sys.exit(0 if fail == 0 else 1)
