from datetime import date

import httpx
import pytest
import respx

from altiro.mercadopublico import BASE, MercadoPublico, MercadoPublicoError

LISTADO_ACTIVAS = {
    "Cantidad": 3,
    "Version": "v1",
    "Listado": [
        {
            "CodigoExterno": "1-1-LE26",
            "Nombre": "Desarrollo de software",
            "CodigoEstado": 5,
            "FechaCierre": "2026-12-20T15:00:00",
        },
        {"CodigoExterno": "2-2-L126", "Nombre": "Compra de resmas", "CodigoEstado": 5},
        {"CodigoExterno": "3-3-LP26", "Nombre": "Licencias de SOFTWARE", "CodigoEstado": 5},
    ],
}


@pytest.fixture
def mp():
    with httpx.Client() as c:
        yield MercadoPublico(ticket="TICKET-PRUEBA", cliente=c)


def test_sin_ticket_explica_como_conseguirlo(monkeypatch):
    monkeypatch.delenv("MERCADOPUBLICO_TICKET", raising=False)
    with pytest.raises(MercadoPublicoError, match="MERCADOPUBLICO_TICKET"):
        MercadoPublico().licitacion("1-1-LE26")


@respx.mock
def test_buscar_filtra_por_texto_y_manda_ticket(mp):
    ruta = respx.get(f"{BASE}/licitaciones.json").respond(json=LISTADO_ACTIVAS)
    r = mp.buscar_licitaciones(texto="software")
    assert r["total"] == 2
    assert [x["codigo"] for x in r["licitaciones"]] == ["1-1-LE26", "3-3-LP26"]
    assert r["licitaciones"][0]["estado"] == "Publicada"
    assert "idlicitacion=1-1-LE26" in r["licitaciones"][0]["url"]
    params = ruta.calls.last.request.url.params
    assert params["ticket"] == "TICKET-PRUEBA"
    assert params["estado"] == "activas"


@respx.mock
def test_buscar_por_fecha_usa_formato_ddmmaaaa(mp):
    ruta = respx.get(f"{BASE}/licitaciones.json").respond(json={"Listado": []})
    mp.buscar_licitaciones(estado="adjudicada", fecha=date(2026, 12, 7))
    assert ruta.calls.last.request.url.params["fecha"] == "07122026"


def test_estado_invalido(mp):
    with pytest.raises(ValueError, match="Estado no válido"):
        mp.buscar_licitaciones(estado="abierta")


@respx.mock
def test_ficha_de_licitacion(mp):
    respx.get(f"{BASE}/licitaciones.json").respond(
        json={
            "Listado": [
                {
                    "CodigoExterno": "1-1-LE26",
                    "Nombre": "Desarrollo de software",
                    "CodigoEstado": 8,
                    "Descripcion": "Plataforma web",
                    "Comprador": {"NombreOrganismo": "Municipalidad X", "RegionUnidad": "Ñuble"},
                    "Fechas": {"FechaCierre": "2026-12-20T15:00:00"},
                    "MontoEstimado": 30000000,
                    "Moneda": "CLP",
                    "Items": {"Cantidad": 2},
                }
            ]
        }
    )
    f = mp.licitacion("1-1-LE26")
    assert f["estado"] == "Adjudicada"
    assert f["organismo"] == "Municipalidad X"
    assert f["fecha_cierre"] == "2026-12-20T15:00:00"
    assert f["fuente"].startswith("ChileCompra")


@respx.mock
def test_error_de_la_api_se_explica(mp):
    respx.get(f"{BASE}/licitaciones.json").respond(
        status_code=500, json={"Codigo": 203, "Mensaje": "Ticket no válido."}
    )
    with pytest.raises(MercadoPublicoError, match="Ticket no válido"):
        mp.licitacion("1-1-LE26")


@respx.mock
def test_licitacion_inexistente(mp):
    respx.get(f"{BASE}/licitaciones.json").respond(json={"Cantidad": 0, "Listado": []})
    with pytest.raises(MercadoPublicoError, match="No encontré"):
        mp.licitacion("9-9-XX")


@respx.mock
def test_orden_de_compra(mp):
    respx.get(f"{BASE}/ordenesdecompra.json").respond(
        json={
            "Listado": [
                {
                    "Codigo": "2097-241-SE14",
                    "Nombre": "Insumos",
                    "Estado": "Aceptada",
                    "Total": 119000,
                    "TipoMoneda": "CLP",
                    "Comprador": {"NombreOrganismo": "Hospital Y"},
                    "Proveedor": {"Nombre": "Proveedor SpA", "RutSucursal": "76.086.428-5"},
                }
            ]
        }
    )
    oc = mp.orden_de_compra("2097-241-SE14")
    assert oc["estado"] == "Aceptada"
    assert oc["proveedor"] == "Proveedor SpA"


@respx.mock
def test_buscar_proveedor_valida_el_rut_y_lo_envia_formateado(mp):
    ruta = respx.get(f"{BASE}/Empresas/BuscarProveedor").respond(
        json={"Cantidad": 1, "listaEmpresas": [{"CodigoEmpresa": "17793", "NombreEmpresa": "X"}]}
    )
    r = mp.buscar_proveedor("760864285")
    assert r["codigo_proveedor"] == "17793"
    assert ruta.calls.last.request.url.params["rutempresaproveedor"] == "76.086.428-5"
    with pytest.raises(ValueError):
        mp.buscar_proveedor("76.086.428-4")
