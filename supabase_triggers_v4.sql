-- ============================================================
-- SUPABASE TRIGGERS v4.0 - AgenteCafe Event-Sourcing
-- Ejecutar en: Supabase > SQL Editor
-- ============================================================
-- ADVERTENCIA: Este script elimina tablas existentes y crea el schema v4.0 desde cero
-- ============================================================

-- Habilitar extensiones necesarias
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- Para búsquedas ilike eficientes

-- ============================================================
-- LIMPIEZA DE TABLAS VIEJAS (si existen)
-- ============================================================
-- Eliminar todas las tablas con CASCADE para romper dependencias
DROP TABLE IF EXISTS log_agente CASCADE;
DROP TABLE IF EXISTS finanzas_snapshot CASCADE;
DROP TABLE IF EXISTS inventario_snapshot CASCADE;
DROP TABLE IF EXISTS lotes_tostado CASCADE;
DROP TABLE IF EXISTS entidades CASCADE;
DROP TABLE IF EXISTS eventos_negocio CASCADE;
DROP TABLE IF EXISTS config_agente CASCADE;

-- ============================================================
-- TABLAS DEL ESQUEMA EVENT-SOURCING v4.0
-- ============================================================

-- Tabla 1: eventos_negocio (tabla central de eventos crudos)
CREATE TABLE eventos_negocio (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Identificación del evento
    tipo_evento VARCHAR(50) NOT NULL CHECK (tipo_evento IN (
        'cliente_nuevo', 'proveedor_nuevo', 'venta', 'compra', 
        'gasto', 'tostado', 'pago', 'merma', 'ajuste_inventario', 'consulta'
    )),
    
    -- Datos del evento (JSONB flexible)
    payload_json JSONB NOT NULL DEFAULT '{}',
    
    -- Contexto
    mensaje_original_usuario TEXT,
    session_id VARCHAR(100),
    
    -- Estado de procesamiento
    estado_procesamiento VARCHAR(20) DEFAULT 'pendiente' CHECK (estado_procesamiento IN (
        'pendiente', 'en_proceso', 'completo', 'error'
    )),
    error_procesamiento TEXT,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    procesado_at TIMESTAMPTZ
);

-- Índices para eventos_negocio
CREATE INDEX IF NOT EXISTS idx_eventos_session ON eventos_negocio(session_id);
CREATE INDEX IF NOT EXISTS idx_eventos_tipo ON eventos_negocio(tipo_evento);
CREATE INDEX IF NOT EXISTS idx_eventos_estado ON eventos_negocio(estado_procesamiento);
CREATE INDEX IF NOT EXISTS idx_eventos_fecha ON eventos_negocio(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_eventos_payload ON eventos_negocio USING GIN(payload_json);

-- Tabla 2: entidades (clientes y proveedores unificados)
CREATE TABLE IF NOT EXISTS entidades (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Identificación
    tipo VARCHAR(20) NOT NULL CHECK (tipo IN ('cliente', 'proveedor')),
    nombre VARCHAR(150) NOT NULL,
    
-- Contacto
    telefono VARCHAR(30),
    direccion TEXT,

    -- Específico de clientes
    tipo_tostado_preferido VARCHAR(30),
    acidez_preferida VARCHAR(30),
    notas_sabor TEXT,
    precio_habitual_kg NUMERIC(10,2),

    -- Estado
    activo BOOLEAN DEFAULT TRUE,
    
    -- Métricas agregadas
    total_vendido_kg NUMERIC(12,4) DEFAULT 0,
    total_comprado_kg NUMERIC(12,4) DEFAULT 0,
    saldo_pendiente NUMERIC(12,2) DEFAULT 0,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraint único por tipo+nombre
    CONSTRAINT uc_entidad_tipo_nombre UNIQUE (tipo, nombre)
);

-- Índices para entidades
CREATE INDEX IF NOT EXISTS idx_entidades_tipo ON entidades(tipo);
CREATE INDEX IF NOT EXISTS idx_entidades_nombre ON entidades USING GIN(nombre gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_entidades_activas ON entidades(tipo) WHERE activo = TRUE;

-- Tabla 3: lotes_tostado (registro de cada tueste) - MOVIDO ANTES DE inventario_snapshot
CREATE TABLE lotes_tostado (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Datos del tueste
    tipo_tostado VARCHAR(30) NOT NULL,  -- claro, medio, oscuro
    cantidad_usada_kg NUMERIC(12,4) NOT NULL,
    cantidad_resultante_kg NUMERIC(12,4) NOT NULL,
    tiempo_minutos INTEGER,
    temperatura_celsius INTEGER,
    
    -- Origen del café verde usado
    origen_cafe_verde VARCHAR(100),
    variedad_cafe_verde VARCHAR(100),
    
    -- Rendimiento
    rendimiento_porcentaje NUMERIC(5,2) GENERATED ALWAYS AS (
        (cantidad_resultante_kg / NULLIF(cantidad_usada_kg, 0)) * 100
    ) STORED,
    
    -- Timestamps
    fecha_tueste TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Índices para lotes_tostado
CREATE INDEX IF NOT EXISTS idx_lotes_fecha ON lotes_tostado(fecha_tueste DESC);

-- Tabla 4: inventario_snapshot (stock actual de café)
CREATE TABLE inventario_snapshot (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Identificación del producto
    tipo_producto VARCHAR(30) NOT NULL CHECK (tipo_producto IN ('verde', 'tostado')),
    nombre_producto VARCHAR(200) NOT NULL,
    
    -- Atributos del café
    tipo_tostado VARCHAR(30),  -- claro, medio, oscuro (solo para tostado)
    tamano_grano VARCHAR(30),
    origen VARCHAR(100),
    variedad VARCHAR(100),
    calidad VARCHAR(50),
    etapa VARCHAR(30),  -- pergamino, verde (solo para verde)
    
    -- LOTE: identifica cada compra de café verde.
    -- Es el identificador clave: si se vuelve a comprar el mismo lote, SE INCREMENTA.
    lote VARCHAR(100),
    
    -- Lote de referencia (tostado)
    lote_id UUID REFERENCES lotes_tostado(id) ON DELETE SET NULL,
    
    -- Cantidades
    cantidad_kg NUMERIC(12,4) NOT NULL DEFAULT 0,
    cantidad_disponible_kg NUMERIC(12,4) NOT NULL DEFAULT 0,
    
    -- Costos
    costo_kg NUMERIC(10,2) DEFAULT 0,
    costo_promedio_ponderado NUMERIC(10,2) DEFAULT 0,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Índices para inventario_snapshot
CREATE INDEX IF NOT EXISTS idx_inventario_tipo ON inventario_snapshot(tipo_producto);
CREATE INDEX IF NOT EXISTS idx_inventario_disponible ON inventario_snapshot(cantidad_disponible_kg);
CREATE INDEX IF NOT EXISTS idx_inventario_nombre ON inventario_snapshot USING GIN(nombre_producto gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_inventario_lote ON inventario_snapshot(lote);

-- Único por LOTE para café verde: comprar el mismo lote INCREMENTA (no duplica).
-- El predicado debe coincidir EXACTAMENTE con el ON CONFLICT de procesar_compra.
CREATE UNIQUE INDEX IF NOT EXISTS uq_inventario_verde_lote
    ON inventario_snapshot(lote)
    WHERE tipo_producto = 'verde';

-- Único por producto+lote para café tostado: se fusiona por atributos Y por
-- el lote de café verde del que proviene (permite saber qué tostado salió de
-- cada lote: "café medio del lote 1", "café oscuro del lote 2").
CREATE UNIQUE INDEX IF NOT EXISTS uq_inventario_tostado_prod
    ON inventario_snapshot(tipo_producto, nombre_producto, tipo_tostado, origen, variedad, lote)
    WHERE tipo_producto = 'tostado';

-- Tabla 5: finanzas_snapshot (resumen financiero por período)
CREATE TABLE IF NOT EXISTS finanzas_snapshot (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Período
    mes SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
    anio SMALLINT NOT NULL CHECK (anio >= 2020),
    
    -- Métricas
    total_ventas NUMERIC(14,2) DEFAULT 0,
    total_compras NUMERIC(14,2) DEFAULT 0,
    total_gastos NUMERIC(14,2) DEFAULT 0,
    ganancia_neta NUMERIC(14,2) DEFAULT 0,
    
    -- Detalle por categoría de gasto (JSONB)
    gastos_por_categoria JSONB DEFAULT '{}',
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraint único por período
    CONSTRAINT uc_finanzas_periodo UNIQUE (mes, anio)
);

-- Índices para finanzas_snapshot
CREATE INDEX IF NOT EXISTS idx_finanzas_periodo ON finanzas_snapshot(mes, anio);

-- Tabla 6: log_agente (auditoría de interacciones del agente)
CREATE TABLE IF NOT EXISTS log_agente (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id VARCHAR(100),
    mensaje_usuario TEXT,
    respuesta_agente TEXT,
    intencion_detectada VARCHAR(50),
    herramientas_invocadas JSONB DEFAULT '[]',
    duracion_ms INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Índices para log_agente
CREATE INDEX IF NOT EXISTS idx_log_session ON log_agente(session_id);
CREATE INDEX IF NOT EXISTS idx_log_fecha ON log_agente(created_at DESC);

-- Tabla 7: config_agente (configuración del agente)
CREATE TABLE IF NOT EXISTS config_agente (
    key VARCHAR(100) PRIMARY KEY,
    value JSONB NOT NULL,
    descripcion TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Datos iniciales de configuración
INSERT INTO config_agente (key, value, descripcion) VALUES
('version', '"4.0"', 'Versión del agente'),
('tipos_tostado', '["claro", "medio", "oscuro"]', 'Tipos de tueste disponibles'),
('tamanos_grano', '["fino", "medio", "grueso"]', 'Tamaños de grano disponibles')
ON CONFLICT (key) DO NOTHING;

-- ============================================================
-- TRIGGERS DE PROCESAMIENTO DE EVENTOS
-- ============================================================

-- Función auxiliar para actualizar timestamp
CREATE OR REPLACE FUNCTION actualizar_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Aplicar trigger de timestamp a tablas con updated_at
CREATE TRIGGER trg_entidades_timestamp
    BEFORE UPDATE ON entidades
    FOR EACH ROW EXECUTE FUNCTION actualizar_timestamp();

CREATE TRIGGER trg_inventario_timestamp
    BEFORE UPDATE ON inventario_snapshot
    FOR EACH ROW EXECUTE FUNCTION actualizar_timestamp();

CREATE TRIGGER trg_finanzas_timestamp
    BEFORE UPDATE ON finanzas_snapshot
    FOR EACH ROW EXECUTE FUNCTION actualizar_timestamp();

-- ============================================================
-- TRIGGER PRINCIPAL: Procesar evento después de INSERT
-- ============================================================

CREATE OR REPLACE FUNCTION procesar_evento_negocio()
RETURNS TRIGGER AS $$
DECLARE
    v_tipo_evento VARCHAR(50);
    v_payload JSONB;
    v_session_id VARCHAR(100);
    v_error TEXT;
BEGIN
    v_tipo_evento := NEW.tipo_evento;
    v_payload := NEW.payload_json;
    v_session_id := NEW.session_id;
    
    -- Enrutar según tipo de evento
    BEGIN
        CASE v_tipo_evento
            WHEN 'cliente_nuevo' THEN
                PERFORM procesar_cliente_nuevo(v_payload, NEW.id);
                
            WHEN 'proveedor_nuevo' THEN
                PERFORM procesar_proveedor_nuevo(v_payload, NEW.id);
                
            WHEN 'venta' THEN
                PERFORM procesar_venta(v_payload, NEW.id);
                
            WHEN 'compra' THEN
                PERFORM procesar_compra(v_payload, NEW.id);
                
            WHEN 'gasto' THEN
                PERFORM procesar_gasto(v_payload, NEW.id);
                
            WHEN 'tostado' THEN
                PERFORM procesar_tostado(v_payload, NEW.id);
                
            WHEN 'pago' THEN
                PERFORM procesar_pago(v_payload, NEW.id);
                
            WHEN 'merma' THEN
                PERFORM procesar_merma(v_payload, NEW.id);
                
            WHEN 'ajuste_inventario' THEN
                PERFORM procesar_ajuste_inventario(v_payload, NEW.id);
                
            WHEN 'consulta' THEN
                -- Las consultas no requieren procesamiento
                NULL;
                
            ELSE
                RAISE EXCEPTION 'Tipo de evento desconocido: %', v_tipo_evento;
        END CASE;
        
        -- Persistir el estado (en un AFTER INSERT trigger NO se puede modificar NEW,
        -- por eso se hace un UPDATE; ese UPDATE no re-dispara este trigger).
        UPDATE eventos_negocio
        SET estado_procesamiento = 'completo',
            procesado_at = NOW()
        WHERE id = NEW.id;
        
    EXCEPTION
        WHEN OTHERS THEN
            v_error := SQLERRM;
            UPDATE eventos_negocio
            SET estado_procesamiento = 'error',
                error_procesamiento = v_error,
                procesado_at = NOW()
            WHERE id = NEW.id;
            RAISE WARNING 'Error procesando evento %: %', NEW.id, v_error;
    END;
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_procesar_evento
    AFTER INSERT ON eventos_negocio
    FOR EACH ROW EXECUTE FUNCTION procesar_evento_negocio();

-- ============================================================
-- FUNCIONES DE PROCESAMIENTO POR TIPO DE EVENTO
-- ============================================================

-- cliente_nuevo: UPSERT en entidades
CREATE OR REPLACE FUNCTION procesar_cliente_nuevo(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_nombre VARCHAR(150);
    v_telefono VARCHAR(30);
    v_direccion TEXT;
    v_tipo_tostado VARCHAR(30);
    v_acidez VARCHAR(30);
    v_notas_sabor TEXT;
    v_precio_habitual NUMERIC(10,2);
BEGIN
    -- Extraer datos del payload
    v_nombre := p_payload->>'nombre';
    v_telefono := p_payload->>'telefono';
    v_direccion := p_payload->>'direccion';
    v_tipo_tostado := p_payload->>'tipo_tostado';
    v_acidez := p_payload->>'acidez';
    v_notas_sabor := p_payload->>'notas_sabor';
    v_precio_habitual := (p_payload->>'precio_habitual_kg')::NUMERIC;
    
    -- Validar datos requeridos
    IF v_nombre IS NULL OR v_nombre = '' THEN
        RAISE EXCEPTION 'Nombre de cliente es requerido';
    END IF;
    
    -- UPSERT en entidades
    INSERT INTO entidades (
        tipo, nombre, telefono, direccion,
        tipo_tostado_preferido,
        acidez_preferida, notas_sabor,
        precio_habitual_kg,
        activo
    ) VALUES (
        'cliente', v_nombre, v_telefono, v_direccion,
        v_tipo_tostado, v_acidez, v_notas_sabor,
        v_precio_habitual, TRUE
    )
    ON CONFLICT (tipo, nombre)
    DO UPDATE SET
        telefono = COALESCE(EXCLUDED.telefono, entidades.telefono),
        direccion = COALESCE(EXCLUDED.direccion, entidades.direccion),
        tipo_tostado_preferido = COALESCE(EXCLUDED.tipo_tostado_preferido, entidades.tipo_tostado_preferido),
        acidez_preferida = COALESCE(EXCLUDED.acidez_preferida, entidades.acidez_preferida),
        notas_sabor = COALESCE(EXCLUDED.notas_sabor, entidades.notas_sabor),
        precio_habitual_kg = COALESCE(EXCLUDED.precio_habitual_kg, entidades.precio_habitual_kg),
        activo = TRUE,
        updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- proveedor_nuevo: UPSERT en entidades
CREATE OR REPLACE FUNCTION procesar_proveedor_nuevo(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_nombre VARCHAR(150);
    v_telefono VARCHAR(30);
    v_direccion TEXT;
BEGIN
    v_nombre := p_payload->>'nombre';
    v_telefono := p_payload->>'telefono';
    v_direccion := p_payload->>'direccion';
    
    IF v_nombre IS NULL OR v_nombre = '' THEN
        RAISE EXCEPTION 'Nombre de proveedor es requerido';
    END IF;
    
    INSERT INTO entidades (
        tipo, nombre, telefono, direccion, activo
    ) VALUES (
        'proveedor', v_nombre, v_telefono, v_direccion, TRUE
    )
    ON CONFLICT (tipo, nombre)
    DO UPDATE SET
        telefono = COALESCE(EXCLUDED.telefono, entidades.telefono),
        direccion = COALESCE(EXCLUDED.direccion, entidades.direccion),
        activo = TRUE,
        updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- venta: Registrar venta, actualizar inventario y cliente
CREATE OR REPLACE FUNCTION procesar_venta(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_cliente_nombre VARCHAR(150);
    v_producto_nombre VARCHAR(200);
    v_tipo_tostado VARCHAR(30);
    v_cantidad_kg NUMERIC(12,4);
    v_precio_kg NUMERIC(10,2);
    v_metodo_pago VARCHAR(30);
    v_cliente_id UUID;
    v_inventario_id UUID;
    v_total NUMERIC(12,2);
BEGIN
    -- Extraer datos
    v_cliente_nombre := p_payload->>'cliente';
    v_producto_nombre := COALESCE(p_payload->>'producto', 'Café Tostado');
    v_tipo_tostado := p_payload->>'tipo_tostado';
    v_cantidad_kg := (p_payload->>'cantidad_kg')::NUMERIC;
    v_precio_kg := (p_payload->>'precio_kg')::NUMERIC;
    v_metodo_pago := COALESCE(p_payload->>'metodo_pago', 'efectivo');
    
    -- Validaciones
    IF v_cliente_nombre IS NULL OR v_cliente_nombre = '' THEN
        RAISE EXCEPTION 'Cliente es requerido para venta';
    END IF;
    IF v_cantidad_kg IS NULL OR v_cantidad_kg <= 0 THEN
        RAISE EXCEPTION 'Cantidad debe ser mayor a 0';
    END IF;
    IF v_precio_kg IS NULL OR v_precio_kg <= 0 THEN
        RAISE EXCEPTION 'Precio debe ser mayor a 0';
    END IF;
    
    -- Buscar o crear cliente
    SELECT id INTO v_cliente_id FROM entidades
    WHERE tipo = 'cliente' AND nombre ILIKE v_cliente_nombre AND activo = TRUE
    LIMIT 1;
    
    IF v_cliente_id IS NULL THEN
        -- Crear cliente automáticamente si no existe
        INSERT INTO entidades (tipo, nombre, activo)
        VALUES ('cliente', v_cliente_nombre, TRUE)
        RETURNING id INTO v_cliente_id;
    END IF;
    
    -- Buscar inventario del producto tostado
    SELECT id INTO v_inventario_id FROM inventario_snapshot
    WHERE tipo_producto = 'tostado'
      AND cantidad_disponible_kg >= v_cantidad_kg
      AND (v_tipo_tostado IS NULL OR tipo_tostado = v_tipo_tostado)
    ORDER BY cantidad_disponible_kg DESC
    LIMIT 1;
    
    IF v_inventario_id IS NULL THEN
        RAISE EXCEPTION 'No hay suficiente stock de café tostado % para vender %kg', 
            COALESCE(v_tipo_tostado, 'disponible'), v_cantidad_kg;
    END IF;
    
    -- Descontar inventario
    UPDATE inventario_snapshot
    SET cantidad_disponible_kg = cantidad_disponible_kg - v_cantidad_kg,
        updated_at = NOW()
    WHERE id = v_inventario_id;
    
    -- Actualizar métricas del cliente
    UPDATE entidades
    SET total_vendido_kg = total_vendido_kg + v_cantidad_kg,
        saldo_pendiente = CASE 
            WHEN v_metodo_pago = 'credito' THEN saldo_pendiente + (v_cantidad_kg * v_precio_kg)
            ELSE saldo_pendiente
        END,
        updated_at = NOW()
    WHERE id = v_cliente_id;
    
    -- Actualizar finanzas del mes actual
    v_total := v_cantidad_kg * v_precio_kg;
    INSERT INTO finanzas_snapshot (mes, anio, total_ventas)
    VALUES (EXTRACT(MONTH FROM NOW())::SMALLINT, EXTRACT(YEAR FROM NOW())::SMALLINT, v_total)
    ON CONFLICT (mes, anio)
    DO UPDATE SET total_ventas = finanzas_snapshot.total_ventas + v_total,
                   updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- compra: Registrar compra, actualizar inventario y proveedor
CREATE OR REPLACE FUNCTION procesar_compra(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_proveedor_nombre VARCHAR(150);
    v_producto_nombre VARCHAR(200);
    v_etapa VARCHAR(30);
    v_calidad VARCHAR(50);
    v_variedad VARCHAR(100);
    v_origen VARCHAR(100);
    v_lote VARCHAR(100);
    v_cantidad_kg NUMERIC(12,4);
    v_precio_kg NUMERIC(10,2);
    v_proveedor_id UUID;
    v_total NUMERIC(12,2);
    v_costo_promedio NUMERIC(10,2);
BEGIN
    v_proveedor_nombre := p_payload->>'proveedor';
    v_producto_nombre := COALESCE(p_payload->>'nombre', p_payload->>'producto', 'Café Verde');
    v_etapa := COALESCE(p_payload->>'etapa', 'verde');
    v_calidad := p_payload->>'calidad';
    v_variedad := p_payload->>'variedad';
    v_origen := p_payload->>'origen';
    v_lote := p_payload->>'lote';
    v_cantidad_kg := (p_payload->>'cantidad_kg')::NUMERIC;
    v_precio_kg := (p_payload->>'precio_kg')::NUMERIC;
    
    IF v_proveedor_nombre IS NULL OR v_proveedor_nombre = '' THEN
        RAISE EXCEPTION 'Proveedor es requerido para compra';
    END IF;
    IF v_cantidad_kg IS NULL OR v_cantidad_kg <= 0 THEN
        RAISE EXCEPTION 'Cantidad debe ser mayor a 0';
    END IF;
    IF v_precio_kg IS NULL OR v_precio_kg <= 0 THEN
        RAISE EXCEPTION 'Precio debe ser mayor a 0';
    END IF;
    -- CRÍTICO: el café verde se identifica SIEMPRE por lote.
    IF v_lote IS NULL OR v_lote = '' THEN
        RAISE EXCEPTION 'Lote requerido para compra de café verde. Pregunta al usuario en qué lote lo registra.';
    END IF;
    
    -- Buscar o crear proveedor
    SELECT id INTO v_proveedor_id FROM entidades
    WHERE tipo = 'proveedor' AND nombre ILIKE v_proveedor_nombre AND activo = TRUE
    LIMIT 1;
    
    IF v_proveedor_id IS NULL THEN
        INSERT INTO entidades (tipo, nombre, activo)
        VALUES ('proveedor', v_proveedor_nombre, TRUE)
        RETURNING id INTO v_proveedor_id;
    END IF;
    
    -- UPSERT en inventario (café verde) POR LOTE:
    -- si ya existe el lote, INCREMENTA cantidad en lugar de crear otra fila.
    v_total := v_cantidad_kg * v_precio_kg;
    
    INSERT INTO inventario_snapshot (
        tipo_producto, nombre_producto, etapa, calidad, variedad, origen, lote,
        cantidad_kg, cantidad_disponible_kg, costo_kg
    ) VALUES (
        'verde', v_producto_nombre, v_etapa, v_calidad, v_variedad, v_origen, v_lote,
        v_cantidad_kg, v_cantidad_kg, v_precio_kg
    )
    ON CONFLICT (lote) WHERE tipo_producto = 'verde'
    DO UPDATE SET
        cantidad_kg = inventario_snapshot.cantidad_kg + EXCLUDED.cantidad_kg,
        cantidad_disponible_kg = inventario_snapshot.cantidad_disponible_kg + EXCLUDED.cantidad_kg,
        nombre_producto = EXCLUDED.nombre_producto,
        variedad = COALESCE(EXCLUDED.variedad, inventario_snapshot.variedad),
        origen = COALESCE(EXCLUDED.origen, inventario_snapshot.origen),
        calidad = COALESCE(EXCLUDED.calidad, inventario_snapshot.calidad),
        -- Recalcular costo promedio ponderado
        costo_promedio_ponderado = (
            (inventario_snapshot.cantidad_kg * inventario_snapshot.costo_promedio_ponderado) +
            (EXCLUDED.cantidad_kg * EXCLUDED.costo_kg)
        ) / NULLIF(inventario_snapshot.cantidad_kg + EXCLUDED.cantidad_kg, 0),
        costo_kg = EXCLUDED.costo_kg,
        updated_at = NOW();
    
    -- Actualizar métricas del proveedor
    UPDATE entidades
    SET total_comprado_kg = total_comprado_kg + v_cantidad_kg,
        updated_at = NOW()
    WHERE id = v_proveedor_id;
    
    -- Actualizar finanzas del mes actual
    INSERT INTO finanzas_snapshot (mes, anio, total_compras)
    VALUES (EXTRACT(MONTH FROM NOW())::SMALLINT, EXTRACT(YEAR FROM NOW())::SMALLINT, v_total)
    ON CONFLICT (mes, anio)
    DO UPDATE SET total_compras = finanzas_snapshot.total_compras + v_total,
                   updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- gasto: Actualizar finanzas_snapshot
CREATE OR REPLACE FUNCTION procesar_gasto(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_monto NUMERIC(12,2);
    v_categoria VARCHAR(100);
    v_descripcion TEXT;
    v_mes SMALLINT;
    v_anio SMALLINT;
BEGIN
    v_monto := (p_payload->>'monto')::NUMERIC;
    v_categoria := COALESCE(p_payload->>'categoria', 'general');
    v_descripcion := p_payload->>'descripcion';
    
    IF v_monto IS NULL OR v_monto <= 0 THEN
        RAISE EXCEPTION 'Monto de gasto debe ser mayor a 0';
    END IF;
    
    v_mes := EXTRACT(MONTH FROM NOW())::SMALLINT;
    v_anio := EXTRACT(YEAR FROM NOW())::SMALLINT;
    
    INSERT INTO finanzas_snapshot (mes, anio, total_gastos, gastos_por_categoria)
    VALUES (v_mes, v_anio, v_monto, jsonb_build_object(v_categoria, v_monto))
    ON CONFLICT (mes, anio)
    DO UPDATE SET
        total_gastos = finanzas_snapshot.total_gastos + v_monto,
        gastos_por_categoria = finanzas_snapshot.gastos_por_categoria ||
            jsonb_build_object(v_categoria, 
                COALESCE((finanzas_snapshot.gastos_por_categoria->>v_categoria)::NUMERIC, 0) + v_monto
            ),
        updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- tostado: Crear lote, descontar verde, agregar tostado
CREATE OR REPLACE FUNCTION procesar_tostado(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_tipo_tostado VARCHAR(30);
    v_cantidad_usada NUMERIC(12,4);
    v_cantidad_resultante NUMERIC(12,4);
    v_tiempo_min INTEGER;
    v_origen VARCHAR(100);
    v_variedad VARCHAR(100);
    v_lote VARCHAR(100);
    v_lote_id UUID;
    v_inventario_verde_id UUID;
BEGIN
    v_tipo_tostado := p_payload->>'tipo_tostado';
    v_cantidad_usada := (p_payload->>'cantidad_usada_kg')::NUMERIC;
    v_cantidad_resultante := (p_payload->>'cantidad_resultante_kg')::NUMERIC;
    v_tiempo_min := (p_payload->>'tiempo_minutos')::INTEGER;
    v_origen := p_payload->>'origen';
    v_variedad := p_payload->>'variedad';
    v_lote := p_payload->>'lote';
    
    IF v_tipo_tostado IS NULL OR v_tipo_tostado = '' THEN
        RAISE EXCEPTION 'Tipo de tostado es requerido';
    END IF;
    IF v_cantidad_usada IS NULL OR v_cantidad_usada <= 0 THEN
        RAISE EXCEPTION 'Cantidad usada debe ser mayor a 0';
    END IF;
    IF v_cantidad_resultante IS NULL OR v_cantidad_resultante <= 0 THEN
        RAISE EXCEPTION 'Cantidad resultante debe ser mayor a 0';
    END IF;
    
    -- Descontar café verde del inventario. Si se indica lote, se descuenta de ESE lote.
    SELECT id INTO v_inventario_verde_id FROM inventario_snapshot
    WHERE tipo_producto = 'verde'
      AND cantidad_disponible_kg >= v_cantidad_usada
      AND (v_lote IS NULL OR lote = v_lote)
      AND (v_origen IS NULL OR origen = v_origen)
      AND (v_variedad IS NULL OR variedad = v_variedad)
    ORDER BY cantidad_disponible_kg DESC
    LIMIT 1;
    
    IF v_inventario_verde_id IS NULL THEN
        RAISE EXCEPTION 'No hay suficiente café verde % % % para tostar %kg',
            COALESCE(v_lote, ''), COALESCE(v_origen, ''), COALESCE(v_variedad, ''), v_cantidad_usada;
    END IF;
    
    UPDATE inventario_snapshot
    SET cantidad_disponible_kg = cantidad_disponible_kg - v_cantidad_usada,
        updated_at = NOW()
    WHERE id = v_inventario_verde_id;
    
    -- Crear registro de lote
    INSERT INTO lotes_tostado (
        tipo_tostado, cantidad_usada_kg, cantidad_resultante_kg,
        tiempo_minutos, origen_cafe_verde, variedad_cafe_verde
    ) VALUES (
        v_tipo_tostado, v_cantidad_usada, v_cantidad_resultante,
        v_tiempo_min, v_origen, v_variedad
    )
    RETURNING id INTO v_lote_id;
    
    -- Agregar café tostado al inventario, conservando el LOTE de café verde
    -- del que proviene (para saber "café medio del lote 2", "café oscuro del lote 1").
    INSERT INTO inventario_snapshot (
        tipo_producto, nombre_producto, tipo_tostado,
        origen, variedad, lote_id, lote,
        cantidad_kg, cantidad_disponible_kg
    ) VALUES (
        'tostado', 'Café Tostado ' || v_tipo_tostado, v_tipo_tostado,
        v_origen, v_variedad, v_lote_id, v_lote,
        v_cantidad_resultante, v_cantidad_resultante
    )
    ON CONFLICT (tipo_producto, nombre_producto, tipo_tostado, origen, variedad, lote) WHERE tipo_producto = 'tostado'
    DO UPDATE SET
        cantidad_kg = inventario_snapshot.cantidad_kg + EXCLUDED.cantidad_kg,
        cantidad_disponible_kg = inventario_snapshot.cantidad_disponible_kg + EXCLUDED.cantidad_kg,
        lote_id = EXCLUDED.lote_id,
        updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- pago: Actualizar saldo pendiente de cliente o proveedor
CREATE OR REPLACE FUNCTION procesar_pago(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_tipo VARCHAR(20);
    v_nombre VARCHAR(150);
    v_monto NUMERIC(12,2);
    v_metodo_pago VARCHAR(30);
    v_entidad_id UUID;
BEGIN
    v_tipo := p_payload->>'tipo';  -- 'entrada' (cobro) o 'salida' (pago)
    v_nombre := p_payload->>'nombre';
    v_monto := (p_payload->>'monto')::NUMERIC;
    v_metodo_pago := COALESCE(p_payload->>'metodo_pago', 'efectivo');
    
    IF v_tipo NOT IN ('entrada', 'salida') THEN
        RAISE EXCEPTION 'Tipo de pago debe ser "entrada" o "salida"';
    END IF;
    IF v_nombre IS NULL OR v_nombre = '' THEN
        RAISE EXCEPTION 'Nombre de cliente/proveedor es requerido';
    END IF;
    IF v_monto IS NULL OR v_monto <= 0 THEN
        RAISE EXCEPTION 'Monto debe ser mayor a 0';
    END IF;
    
    -- Buscar entidad (cliente para entrada, proveedor para salida)
    IF v_tipo = 'entrada' THEN
        SELECT id INTO v_entidad_id FROM entidades
        WHERE tipo = 'cliente' AND nombre ILIKE v_nombre AND activo = TRUE
        LIMIT 1;
        
        IF v_entidad_id IS NULL THEN
            RAISE EXCEPTION 'Cliente % no encontrado', v_nombre;
        END IF;
        
        -- Reducir saldo pendiente
        UPDATE entidades
        SET saldo_pendiente = GREATEST(saldo_pendiente - v_monto, 0),
            updated_at = NOW()
        WHERE id = v_entidad_id;
    ELSE
        SELECT id INTO v_entidad_id FROM entidades
        WHERE tipo = 'proveedor' AND nombre ILIKE v_nombre AND activo = TRUE
        LIMIT 1;
        
        IF v_entidad_id IS NULL THEN
            RAISE EXCEPTION 'Proveedor % no encontrado', v_nombre;
        END IF;
        
        -- Aumentar saldo pendiente (pago pendiente al proveedor)
        UPDATE entidades
        SET saldo_pendiente = saldo_pendiente + v_monto,
            updated_at = NOW()
        WHERE id = v_entidad_id;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- merma: Ajustar inventario por pérdida
CREATE OR REPLACE FUNCTION procesar_merma(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_producto VARCHAR(200);
    v_cantidad_kg NUMERIC(12,4);
    v_motivo TEXT;
    v_tipo_producto VARCHAR(30);
BEGIN
    v_producto := p_payload->>'producto';
    v_cantidad_kg := (p_payload->>'cantidad_kg')::NUMERIC;
    v_motivo := p_payload->>'motivo';
    
    IF v_producto IS NULL OR v_producto = '' THEN
        RAISE EXCEPTION 'Producto es requerido para merma';
    END IF;
    IF v_cantidad_kg IS NULL OR v_cantidad_kg <= 0 THEN
        RAISE EXCEPTION 'Cantidad debe ser mayor a 0';
    END IF;
    
    -- Determinar tipo de producto (verde o tostado)
    v_tipo_producto := CASE
        WHEN v_producto ILIKE '%verde%' THEN 'verde'
        ELSE 'tostado'
    END;
    
    UPDATE inventario_snapshot
    SET cantidad_disponible_kg = GREATEST(cantidad_disponible_kg - v_cantidad_kg, 0),
        updated_at = NOW()
    WHERE tipo_producto = v_tipo_producto
      AND nombre_producto ILIKE v_producto
      AND cantidad_disponible_kg >= v_cantidad_kg;
    
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No hay suficiente stock de % para registrar merma de %kg', v_producto, v_cantidad_kg;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- ajuste_inventario: Ajuste manual de stock
CREATE OR REPLACE FUNCTION procesar_ajuste_inventario(p_payload JSONB, p_evento_id UUID)
RETURNS VOID AS $$
DECLARE
    v_producto VARCHAR(200);
    v_cantidad_kg NUMERIC(12,4);
    v_motivo TEXT;
    v_tipo_producto VARCHAR(30);
BEGIN
    v_producto := p_payload->>'producto';
    v_cantidad_kg := (p_payload->>'cantidad_kg')::NUMERIC;
    v_motivo := p_payload->>'motivo';
    
    IF v_producto IS NULL OR v_producto = '' THEN
        RAISE EXCEPTION 'Producto es requerido para ajuste';
    END IF;
    IF v_cantidad_kg IS NULL THEN
        RAISE EXCEPTION 'Cantidad es requerida (puede ser negativa para reducir)';
    END IF;
    
    v_tipo_producto := CASE
        WHEN v_producto ILIKE '%verde%' THEN 'verde'
        ELSE 'tostado'
    END;
    
    UPDATE inventario_snapshot
    SET cantidad_kg = GREATEST(cantidad_kg + v_cantidad_kg, 0),
        cantidad_disponible_kg = GREATEST(cantidad_disponible_kg + v_cantidad_kg, 0),
        updated_at = NOW()
    WHERE tipo_producto = v_tipo_producto
      AND nombre_producto ILIKE v_producto;
    
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Producto % no encontrado en inventario', v_producto;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- ============================================================
-- VISTA ÚTIL: Resumen de eventos de hoy
-- ============================================================

DROP VIEW IF EXISTS vw_resumen_hoy;

CREATE VIEW vw_resumen_hoy AS
SELECT
    tipo_evento,
    estado_procesamiento,
    COUNT(*) as cantidad_eventos,
    SUM(
        CASE tipo_evento
            WHEN 'venta' THEN ((payload_json->>'cantidad_kg')::NUMERIC * (payload_json->>'precio_kg')::NUMERIC)
            WHEN 'compra' THEN ((payload_json->>'cantidad_kg')::NUMERIC * (payload_json->>'precio_kg')::NUMERIC)
            WHEN 'gasto' THEN (payload_json->>'monto')::NUMERIC
            ELSE 0
        END
    ) as total_monto
FROM eventos_negocio
WHERE DATE(created_at) = CURRENT_DATE
GROUP BY tipo_evento, estado_procesamiento
ORDER BY tipo_evento, estado_procesamiento;

-- ============================================================
-- FIN DEL SCRIPT
-- ============================================================

-- Verificación: Mostrar triggers creados
SELECT 
    tgname as trigger_name,
    tgrelid::regclass as table_name,
    tgtype as trigger_type
FROM pg_trigger
WHERE tgname LIKE 'trg_%'
ORDER BY tgname;
