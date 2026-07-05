-- ============================================================
-- SCHEMA DE SUPABASE PARA AGENTE CAFÉ
-- Ejecuta este script en: Supabase > SQL Editor
-- ============================================================

-- Habilitar extensión UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- TABLA: clientes
-- ============================================================
CREATE TABLE IF NOT EXISTS clientes (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nombre      VARCHAR(120) NOT NULL,
    telefono    VARCHAR(20),
    email       VARCHAR(120),
    direccion   VARCHAR(250),
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_clientes_nombre ON clientes (nombre);

-- ============================================================
-- TABLA: productos
-- ============================================================
CREATE TABLE IF NOT EXISTS productos (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nombre        VARCHAR(120) NOT NULL,
    descripcion   TEXT,
    precio_venta  NUMERIC(10,2) NOT NULL CHECK (precio_venta > 0),
    precio_costo  NUMERIC(10,2) NOT NULL CHECK (precio_costo > 0),
    stock         NUMERIC(12,4) NOT NULL DEFAULT 0 CHECK (stock >= 0),
    unidad        VARCHAR(20) DEFAULT 'kg'
);

CREATE INDEX IF NOT EXISTS idx_productos_nombre ON productos (nombre);

-- ============================================================
-- TABLA: ventas
-- ============================================================
CREATE TABLE IF NOT EXISTS ventas (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    cliente_id  UUID NOT NULL REFERENCES clientes(id),
    total       NUMERIC(12,2) NOT NULL CHECK (total >= 0),
    fecha       DATE NOT NULL DEFAULT CURRENT_DATE,
    notas       TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ventas_cliente ON ventas (cliente_id);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha   ON ventas (fecha);

-- ============================================================
-- TABLA: detalle_ventas
-- ============================================================
CREATE TABLE IF NOT EXISTS detalle_ventas (
    id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    venta_id         UUID NOT NULL REFERENCES ventas(id) ON DELETE CASCADE,
    producto_id      UUID NOT NULL REFERENCES productos(id),
    cantidad         NUMERIC(12,4) NOT NULL CHECK (cantidad > 0),
    precio_unitario  NUMERIC(10,2) NOT NULL CHECK (precio_unitario > 0),
    subtotal         NUMERIC(12,2) NOT NULL
);

-- ============================================================
-- TABLA: compras
-- ============================================================
CREATE TABLE IF NOT EXISTS compras (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    proveedor   VARCHAR(120) NOT NULL,
    total       NUMERIC(12,2) NOT NULL CHECK (total >= 0),
    fecha       DATE NOT NULL DEFAULT CURRENT_DATE,
    notas       TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_compras_fecha ON compras (fecha);

-- ============================================================
-- TABLA: detalle_compras
-- ============================================================
CREATE TABLE IF NOT EXISTS detalle_compras (
    id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    compra_id        UUID NOT NULL REFERENCES compras(id) ON DELETE CASCADE,
    producto_id      UUID NOT NULL REFERENCES productos(id),
    cantidad         NUMERIC(12,4) NOT NULL CHECK (cantidad > 0),
    precio_unitario  NUMERIC(10,2) NOT NULL CHECK (precio_unitario > 0),
    subtotal         NUMERIC(12,2) NOT NULL
);

-- ============================================================
-- TABLA: gastos
-- ============================================================
CREATE TABLE IF NOT EXISTS gastos (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    concepto    VARCHAR(200) NOT NULL,
    monto       NUMERIC(12,2) NOT NULL CHECK (monto > 0),
    categoria   VARCHAR(60) DEFAULT 'general',
    fecha       DATE NOT NULL DEFAULT CURRENT_DATE,
    notas       TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_gastos_fecha ON gastos (fecha);

-- ============================================================
-- TABLA: cierres_mes
-- ============================================================
CREATE TABLE IF NOT EXISTS cierres_mes (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    mes         SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
    anio        SMALLINT NOT NULL CHECK (anio >= 2020),
    ingresos    NUMERIC(14,2) NOT NULL DEFAULT 0,
    egresos     NUMERIC(14,2) NOT NULL DEFAULT 0,
    utilidad    NUMERIC(14,2) NOT NULL DEFAULT 0,
    cerrado_en  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (mes, anio)  -- Solo un cierre por período
);

-- ============================================================
-- DATOS DE EJEMPLO (opcional - comentar en producción)
-- ============================================================

-- INSERT INTO clientes (nombre, telefono) VALUES
--     ('Juan Pérez', '+58412XXXXXXX'),
--     ('María García', '+58414XXXXXXX');

-- INSERT INTO productos (nombre, descripcion, precio_venta, precio_costo, stock, unidad) VALUES
--     ('Café Arábica Tostado', 'Tueste medio, notas a chocolate', 15.00, 8.00, 50.0, 'kg'),
--     ('Café Robusta Natural', 'Tueste oscuro, alto cuerpo', 12.00, 6.50, 30.0, 'kg'),
--     ('Blend Especial Casa', 'Mezcla exclusiva de la tostadora', 18.00, 10.00, 20.0, 'kg');
