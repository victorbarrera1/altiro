from datetime import date

import httpx
import pytest
import respx

from altiro.indicadores import (
    FuenteCMF,
    FuenteMindicador,
    Indicadores,
    IndicadorNoDisponible,
    normalizar_codigo,
)

MIN = "https://mindicador.cl/api"
CMF = "https://api.cmfchile.cl/api-sbifv3/recursos_api"


def serie_mindicador(codigo, pares):
    return {
        "version": "1.7.0",
        "autor": "mindicador.cl",
        "codigo": codigo,
        "serie": [{"fecha": f"{f}T03:00:00.000Z", "valor": v} for f, v in pares],
    }


@pytest.fixture
def cliente():
    with httpx.Client() as c:
        yield c


@respx.mock
def test_valor_del_dia_desde_mindicador(cliente):
    respx.get(f"{MIN}/uf/2026").respond(
        json=serie_mindicador("uf", [("2026-12-14", 40100.5), ("2026-12-13", 40090.1)])
    )
    ind = Indicadores(fuentes=[FuenteMindicador(cliente)], cliente=cliente)
    v = ind.valor("UF", date(2026, 12, 14))
    assert v.valor == 40100.5
    assert v.fecha == date(2026, 12, 14)
    assert v.fuente == "mindicador.cl"


@respx.mock
def test_dolar_en_fin_de_semana_usa_el_ultimo_publicado(cliente):
    respx.get(f"{MIN}/dolar/2026").respond(
        json=serie_mindicador("dolar", [("2026-12-11", 950.2), ("2026-12-10", 948.0)])
    )
    ind = Indicadores(fuentes=[FuenteMindicador(cliente)], cliente=cliente)
    v = ind.valor("usd", date(2026, 12, 13))
    assert (v.fecha, v.valor) == (date(2026, 12, 11), 950.2)


@respx.mock
def test_cmf_parsea_numeros_chilenos_y_es_la_primera_fuente(cliente):
    respx.get(f"{CMF}/uf/2026/12").respond(
        json={"UFs": [{"Valor": "40.100,50", "Fecha": "2026-12-14"}]}
    )
    ruta_min = respx.get(f"{MIN}/uf/2026")
    ind = Indicadores(
        fuentes=[FuenteCMF("clave", cliente), FuenteMindicador(cliente)], cliente=cliente
    )
    v = ind.valor("uf", date(2026, 12, 14))
    assert v.valor == 40100.50
    assert v.fuente.startswith("CMF")
    assert not ruta_min.called


@respx.mock
def test_si_la_cmf_falla_usa_mindicador(cliente):
    respx.get(f"{CMF}/utm/2026/12").respond(status_code=500)
    respx.get(f"{MIN}/utm/2026").respond(json=serie_mindicador("utm", [("2026-12-01", 70000)]))
    ind = Indicadores(
        fuentes=[FuenteCMF("clave", cliente), FuenteMindicador(cliente)], cliente=cliente
    )
    v = ind.valor("utm", date(2026, 12, 14))
    assert v.valor == 70000
    assert v.fuente == "mindicador.cl"


@respx.mock
def test_busca_en_meses_anteriores(cliente):
    respx.get(f"{CMF}/dolar/2027/01").respond(json={"Dolares": []})
    respx.get(f"{CMF}/dolar/2026/12").respond(
        json={"Dolares": [{"Valor": "951,30", "Fecha": "2026-12-31"}]}
    )
    ind = Indicadores(fuentes=[FuenteCMF("clave", cliente)], cliente=cliente)
    v = ind.valor("dolar", date(2027, 1, 1))
    assert (v.fecha, v.valor) == (date(2026, 12, 31), 951.30)


@respx.mock
def test_sin_datos_en_ninguna_fuente(cliente):
    respx.get(f"{MIN}/uf/2026").mock(side_effect=httpx.ConnectError("sin red"))
    ind = Indicadores(fuentes=[FuenteMindicador(cliente)], cliente=cliente)
    with pytest.raises(IndicadorNoDisponible, match="mindicador.cl: ConnectError"):
        ind.valor("uf", date(2026, 12, 14))


@respx.mock
def test_cache_evita_consultas_repetidas(cliente):
    ruta = respx.get(f"{MIN}/uf/2026").respond(
        json=serie_mindicador("uf", [("2026-12-14", 40100.5)])
    )
    ind = Indicadores(fuentes=[FuenteMindicador(cliente)], cliente=cliente)
    ind.valor("uf", date(2026, 12, 14))
    ind.valor("uf", date(2026, 12, 14))
    assert ruta.call_count == 1


@respx.mock
def test_convertir_uf_a_dolares(cliente):
    respx.get(f"{MIN}/uf/2026").respond(json=serie_mindicador("uf", [("2026-12-14", 40000)]))
    respx.get(f"{MIN}/dolar/2026").respond(json=serie_mindicador("dolar", [("2026-12-14", 1000)]))
    ind = Indicadores(fuentes=[FuenteMindicador(cliente)], cliente=cliente)
    r = ind.convertir(2, "uf", "usd", date(2026, 12, 14))
    assert r["resultado"] == 80.0
    assert len(r["valores_usados"]) == 2
    r = ind.convertir(80000, "clp", "uf", date(2026, 12, 14))
    assert r["resultado"] == 2.0


def test_indicador_desconocido():
    with pytest.raises(ValueError, match="Indicador desconocido"):
        normalizar_codigo("bitcoinx")


def test_convertir_rechaza_indicadores_que_no_son_pesos():
    ind = Indicadores(fuentes=[])
    with pytest.raises(ValueError, match="no se puede convertir"):
        ind.convertir(1, "ipc", "clp")
