import pytest

from altiro import rut


@pytest.mark.parametrize(
    "numero,dv",
    [
        (12345678, "5"),
        (11111111, "1"),
        (76086428, "5"),
        (6, "K"),
        (1, "9"),
        (60803000, "K"),  # SII
        (61002000, "3"),  # Registro Civil
    ],
)
def test_calcular_dv(numero, dv):
    assert rut.calcular_dv(numero) == dv


@pytest.mark.parametrize(
    "texto",
    ["12.345.678-5", "12345678-5", "123456785", " 12.345.678 - 5 ", "6-k", "60.803.000-K"],
)
def test_validos(texto):
    assert rut.es_valido(texto)


@pytest.mark.parametrize(
    "texto", ["12.345.678-4", "abc", "", "0-0", "1234567890-1", "12.345.678-X"]
)
def test_invalidos(texto):
    assert not rut.es_valido(texto)


def test_parsear_explica_el_dv_correcto():
    with pytest.raises(rut.RutInvalido, match="es 5, no 4"):
        rut.parsear("12.345.678-4")


def test_formatear():
    assert rut.formatear("123456785") == "12.345.678-5"
    assert rut.formatear("12.345.678-5", puntos=False) == "12345678-5"
    assert rut.formatear("6k") == "6-K"


def test_rut_str_y_sin_puntos():
    r = rut.parsear("60803000k")
    assert str(r) == "60.803.000-K"
    assert r.sin_puntos == "60803000-K"
