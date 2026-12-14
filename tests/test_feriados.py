from datetime import date

import pytest

from altiro import feriados as fer


def test_feriados_2026_incluye_fiestas_patrias_irrenunciables():
    lista = fer.feriados(2026)
    por_fecha = {f.fecha: f for f in lista}
    assert por_fecha[date(2026, 9, 18)].irrenunciable
    assert por_fecha[date(2026, 9, 19)].irrenunciable
    assert not por_fecha[date(2026, 5, 21)].irrenunciable
    assert por_fecha[date(2026, 9, 18)].dia_semana == "viernes"


def test_san_pedro_y_san_pablo_se_mueve_a_lunes():
    # El 29 de junio de 2027 es martes: el feriado pasa al lunes 28 (Ley 19.668).
    assert fer.es_feriado(date(2027, 6, 28)) is not None
    assert fer.es_feriado(date(2027, 6, 29)) is None


def test_feriado_regional_arica():
    assert fer.es_feriado(date(2026, 6, 7), region="AP") is not None
    assert fer.es_feriado(date(2026, 6, 7)) is None
    assert fer.es_feriado(date(2026, 6, 7), region="cl-ap") is not None


def test_region_desconocida():
    with pytest.raises(ValueError, match="Región desconocida"):
        fer.feriados(2026, region="XX")


def test_proximos_feriados_cruza_el_anio():
    prox = fer.proximos_feriados(date(2026, 12, 26), cantidad=2)
    assert [f.fecha for f in prox] == [date(2027, 1, 1), date(2027, 3, 26)]


def test_dia_habil_administrativo_y_judicial():
    sabado = date(2026, 12, 12)
    assert not fer.es_dia_habil(sabado, "administrativo")
    assert fer.es_dia_habil(sabado, "judicial")
    assert not fer.es_dia_habil(date(2026, 12, 8), "judicial")  # Inmaculada Concepción
    assert not fer.es_dia_habil(date(2026, 12, 13), "judicial")  # domingo


def test_sumar_dias_habiles_salta_feriados_y_fin_de_semana():
    # Desde el jueves 17 de septiembre de 2026, 1 día hábil administrativo:
    # 18 y 19 son feriados, 20 es domingo → lunes 21.
    assert fer.sumar_dias_habiles(date(2026, 9, 17), 1) == date(2026, 9, 21)
    # Plazo de 5 días hábiles desde el lunes 7 de diciembre de 2026 (8 es feriado).
    assert fer.sumar_dias_habiles(date(2026, 12, 7), 5) == date(2026, 12, 15)
    assert fer.sumar_dias_habiles(date(2026, 12, 15), -5) == date(2026, 12, 7)
    assert fer.sumar_dias_habiles(date(2026, 12, 7), 0) == date(2026, 12, 7)


def test_contar_dias_habiles_diciembre_2026():
    # Diciembre 2026: 23 días de lunes a viernes, menos el 8 y el 25.
    assert fer.contar_dias_habiles(date(2026, 12, 1), date(2026, 12, 31)) == 21
    assert fer.contar_dias_habiles(date(2026, 12, 31), date(2026, 12, 1)) == 21
    assert fer.contar_dias_habiles(date(2026, 12, 1), date(2026, 12, 31), "corrido") == 31
