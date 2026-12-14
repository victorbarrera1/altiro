"""Feriados de Chile y cálculo de días hábiles, sin conexión a internet.

Los feriados vienen de la librería `holidays`, que sigue las leyes chilenas
(incluidos los feriados que se mueven a lunes o viernes y los regionales de
Arica y Parinacota y de Ñuble). Encima de eso, `altiro` agrega:

- qué feriados son irrenunciables para el comercio (Ley 19.973),
- días hábiles administrativos (Ley 19.880: lunes a viernes) y judiciales
  (Código de Procedimiento Civil: lunes a sábado),
- contar y sumar días hábiles para plazos.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from functools import lru_cache
from typing import Literal

import holidays

TipoPlazo = Literal["administrativo", "judicial", "corrido"]

REGIONES = {
    "AP": "Arica y Parinacota",
    "TA": "Tarapacá",
    "AN": "Antofagasta",
    "AT": "Atacama",
    "CO": "Coquimbo",
    "VS": "Valparaíso",
    "RM": "Metropolitana de Santiago",
    "LI": "Libertador General Bernardo O'Higgins",
    "ML": "Maule",
    "NB": "Ñuble",
    "BI": "Biobío",
    "AR": "La Araucanía",
    "LR": "Los Ríos",
    "LL": "Los Lagos",
    "AI": "Aysén del General Carlos Ibáñez del Campo",
    "MA": "Magallanes y de la Antártica Chilena",
}

# Ley 19.973: feriados obligatorios e irrenunciables para trabajadores del comercio.
_IRRENUNCIABLES = {(1, 1), (5, 1), (9, 18), (9, 19), (12, 25)}

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


@dataclass(frozen=True)
class Feriado:
    fecha: date
    nombre: str
    dia_semana: str
    irrenunciable: bool

    def como_dict(self) -> dict:
        d = asdict(self)
        d["fecha"] = self.fecha.isoformat()
        return d


def nombre_dia(fecha: date) -> str:
    """Nombre del día de la semana en español: lunes, martes…"""
    return _DIAS[fecha.weekday()]


def _normalizar_region(region: str | None) -> str | None:
    if region is None or region == "":
        return None
    codigo = region.upper().removeprefix("CL-")
    if codigo not in REGIONES:
        validas = ", ".join(sorted(REGIONES))
        raise ValueError(f"Región desconocida «{region}». Usa un código ISO: {validas}")
    return codigo


@lru_cache(maxsize=64)
def _calendario_anio(anio: int, region: str | None) -> holidays.HolidayBase:
    return holidays.Chile(years=anio, subdiv=region, language="es")


def _calendario(anio: int, region: str | None) -> holidays.HolidayBase:
    return _calendario_anio(anio, _normalizar_region(region))


def feriados(anio: int, region: str | None = None) -> list[Feriado]:
    """Lista los feriados de un año, opcionalmente con los de una región."""
    cal = _calendario(anio, region)
    salida = []
    for fecha, nombre in sorted(cal.items()):
        salida.append(
            Feriado(
                fecha=fecha,
                nombre=nombre,
                dia_semana=nombre_dia(fecha),
                irrenunciable=(fecha.month, fecha.day) in _IRRENUNCIABLES,
            )
        )
    return salida


def es_feriado(fecha: date, region: str | None = None) -> Feriado | None:
    """Devuelve el feriado de esa fecha, o None si es un día normal."""
    for f in feriados(fecha.year, region):
        if f.fecha == fecha:
            return f
    return None


def proximos_feriados(
    desde: date | None = None, cantidad: int = 1, region: str | None = None
) -> list[Feriado]:
    """Los próximos feriados desde una fecha (incluida)."""
    desde = desde or date.today()
    salida: list[Feriado] = []
    anio = desde.year
    while len(salida) < cantidad and anio <= desde.year + 2:
        salida += [f for f in feriados(anio, region) if f.fecha >= desde]
        anio += 1
    return salida[:cantidad]


def es_dia_habil(
    fecha: date, tipo: TipoPlazo = "administrativo", region: str | None = None
) -> bool:
    """True si la fecha cuenta como día hábil para ese tipo de plazo."""
    if tipo == "corrido":
        return True
    if fecha.weekday() == 6:
        return False
    if fecha.weekday() == 5 and tipo == "administrativo":
        return False
    return fecha not in _calendario(fecha.year, region)


def sumar_dias_habiles(
    desde: date, dias: int, tipo: TipoPlazo = "administrativo", region: str | None = None
) -> date:
    """Fecha en que vence un plazo de `dias` días hábiles contado desde `desde`.

    El plazo empieza a correr el día siguiente a `desde`, como en la Ley 19.880.
    Si `dias` es negativo, cuenta hacia atrás.
    """
    paso = 1 if dias >= 0 else -1
    restantes = abs(dias)
    actual = desde
    while restantes > 0:
        actual += timedelta(days=paso)
        if es_dia_habil(actual, tipo, region):
            restantes -= 1
    return actual


def contar_dias_habiles(
    inicio: date, fin: date, tipo: TipoPlazo = "administrativo", region: str | None = None
) -> int:
    """Días hábiles entre dos fechas, contando ambos extremos."""
    if fin < inicio:
        inicio, fin = fin, inicio
    total = 0
    actual = inicio
    while actual <= fin:
        if es_dia_habil(actual, tipo, region):
            total += 1
        actual += timedelta(days=1)
    return total
