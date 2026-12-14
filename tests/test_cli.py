import json
from datetime import date

import pytest
from typer.testing import CliRunner

from altiro import cli
from altiro.indicadores import Valor

runner = CliRunner()


@pytest.fixture(autouse=True)
def sin_json():
    cli._estado["json"] = False
    yield


def test_rut_valido_e_invalido():
    r = runner.invoke(cli.app, ["rut", "123456785"])
    assert r.exit_code == 0
    assert "12.345.678-5 es válido" in r.output
    r = runner.invoke(cli.app, ["rut", "12.345.678-4"])
    assert r.exit_code == 1
    assert "es 5, no 4" in r.output


def test_rut_en_json():
    r = runner.invoke(cli.app, ["--json", "rut", "6-k"])
    assert json.loads(r.output) == {"rut": "6-K", "valido": True, "numero": 6, "dv": "K"}


def test_dv():
    r = runner.invoke(cli.app, ["dv", "60.803.000"])
    assert "60.803.000-K" in r.output


def test_feriados_marca_irrenunciables():
    r = runner.invoke(cli.app, ["feriados", "2026"])
    assert r.exit_code == 0
    assert "● 18-09 viernes" in r.output
    assert "  21-05 jueves" in r.output


def test_plazo_judicial():
    r = runner.invoke(cli.app, ["plazo", "2026-12-07", "5", "--tipo", "judicial"])
    assert "lunes 14-12-2026" in r.output
    assert "hábiles judiciales" in r.output


def test_habiles_en_json():
    r = runner.invoke(cli.app, ["--json", "habiles", "2026-12-01", "2026-12-31"])
    assert json.loads(r.output)["dias_habiles"] == 21


def test_fecha_invalida():
    r = runner.invoke(cli.app, ["habiles", "ayer", "2026-12-31"])
    assert r.exit_code != 0


def test_uf_formatea_en_pesos_chilenos(monkeypatch):
    def valor_falso(self, codigo, fecha=None):
        return Valor("uf", "Unidad de Fomento", date(2026, 12, 14), 40100.5, "CLP", "prueba")

    monkeypatch.setattr(cli.Indicadores, "valor", valor_falso)
    r = runner.invoke(cli.app, ["uf"])
    assert "Unidad de Fomento: $40.100,50  (14-12-2026, fuente: prueba)" in r.output


def test_licitaciones_sin_ticket(monkeypatch):
    monkeypatch.delenv("MERCADOPUBLICO_TICKET", raising=False)
    r = runner.invoke(cli.app, ["licitaciones", "software"])
    assert r.exit_code == 1
    assert "MERCADOPUBLICO_TICKET" in r.output
