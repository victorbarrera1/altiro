import asyncio
import json
import sys

from mcp import Client, StdioServerParameters

from altiro import server
from altiro.indicadores import Valor


def correr(coro):
    return asyncio.run(coro)


async def llamar(nombre, args):
    async with Client(server.servidor) as c:
        return await c.call_tool(nombre, args)


def datos(resultado):
    if resultado.structured_content is not None:
        s = resultado.structured_content
        return s.get("result", s) if isinstance(s, dict) and set(s) == {"result"} else s
    return json.loads(resultado.content[0].text)


def test_lista_las_herramientas_esperadas():
    async def nombres():
        async with Client(server.servidor) as c:
            return {t.name for t in (await c.list_tools()).tools}

    esperadas = {
        "validar_rut",
        "calcular_digito_verificador",
        "indicador_economico",
        "convertir_moneda",
        "feriados_chile",
        "es_dia_habil",
        "calcular_plazo",
        "contar_dias_habiles",
        "buscar_licitaciones",
        "ficha_licitacion",
        "orden_de_compra",
        "proveedor_mercado_publico",
        "estado_dte_sii",
    }
    assert esperadas <= correr(nombres())


def test_validar_rut():
    r = correr(llamar("validar_rut", {"rut": "123456785"}))
    assert not r.is_error
    assert datos(r)["rut"] == "12.345.678-5"
    r = correr(llamar("validar_rut", {"rut": "12345678-4"}))
    assert datos(r)["valido"] is False


def test_calcular_plazo():
    r = correr(llamar("calcular_plazo", {"desde": "2026-09-17", "dias": 1}))
    assert datos(r)["vence"] == "2026-09-21"


def test_es_dia_habil_informa_el_feriado():
    d = datos(correr(llamar("es_dia_habil", {"fecha": "2026-12-08"})))
    assert d["habil"] is False
    assert d["feriado"]["nombre"] == "La Inmaculada Concepción"


def test_fecha_mal_escrita_es_error_de_herramienta():
    r = correr(llamar("es_dia_habil", {"fecha": "8 de diciembre"}))
    assert r.is_error


def test_indicador_usa_la_capa_de_indicadores(monkeypatch):
    class Falso:
        def valor(self, codigo, fecha=None):
            from datetime import date

            return Valor(codigo, "Unidad de Fomento", date(2026, 12, 14), 40100.5, "CLP", "x")

    monkeypatch.setattr(server, "_indicadores", Falso())
    d = datos(correr(llamar("indicador_economico", {"indicador": "uf"})))
    assert d["valor"] == 40100.5


def test_mercado_publico_sin_ticket_es_error_claro(monkeypatch):
    monkeypatch.delenv("MERCADOPUBLICO_TICKET", raising=False)
    r = correr(llamar("buscar_licitaciones", {"texto": "software"}))
    assert r.is_error
    assert "MERCADOPUBLICO_TICKET" in r.content[0].text


def test_servidor_por_stdio_como_lo_usa_un_agente():
    params = StdioServerParameters(command=sys.executable, args=["-m", "altiro", "mcp"])

    async def flujo():
        async with Client(params) as c:
            r = await c.call_tool("validar_rut", {"rut": "60803000k"})
            return datos(r)

    assert correr(flujo())["rut"] == "60.803.000-K"
