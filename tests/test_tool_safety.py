from agent import tools


def test_registrar_venta_pide_datos_si_el_cliente_no_existe(monkeypatch):
    monkeypatch.setattr(tools.queries, "buscar_clientes", lambda nombre: [])
    monkeypatch.setattr(
        tools.queries,
        "listar_productos",
        lambda: [
            {
                "id": "prod-1",
                "nombre": "Medio",
                "descripcion": "Café tostado medio",
                "stock": 10,
            }
        ],
    )

    resultado = tools.registrar_venta(
        cliente_nombre="Cliente Nuevo",
        descripcion_cafe="Medio",
        cantidad_kg=2,
        precio_kg=12.5,
    )

    assert "No encontré al cliente" in resultado
    assert "regístralo primero" in resultado.lower()


def test_registrar_cliente_rechaza_valor_de_catalogo_inventado(monkeypatch):
    monkeypatch.setattr(tools.queries, "buscar_clientes", lambda nombre: [])

    class FakeDB:
        def table(self, name):
            return self

        def select(self, *_args, **_kwargs):
            return self

        def ilike(self, *_args, **_kwargs):
            return self

        def execute(self):
            return type("Resp", (), {"data": []})()

    monkeypatch.setattr(tools, "get_client", lambda: FakeDB())

    resultado = tools.registrar_cliente(
        nombre="Carlos",
        tipo_tostado_preferido="No existe",
        confirmar=True,
    )

    assert "No encontré 'No existe'" in resultado
    assert "inventar un valor" in resultado.lower()
