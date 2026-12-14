"""Validación y formato del RUT chileno (Rol Único Tributario).

El dígito verificador se calcula con el algoritmo de módulo 11 que usa el
Servicio de Registro Civil e Identificación y el SII.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_LIMPIAR = re.compile(r"[\s.\-‐‑–—]")
_PATRON = re.compile(r"^(\d{1,9})([0-9K])$")


class RutInvalido(ValueError):
    """El texto no tiene forma de RUT o su dígito verificador no calza."""


@dataclass(frozen=True)
class Rut:
    """Un RUT ya validado."""

    numero: int
    dv: str

    def __str__(self) -> str:
        return formatear(f"{self.numero}{self.dv}")

    @property
    def sin_puntos(self) -> str:
        return f"{self.numero}-{self.dv}"


def limpiar(rut: str) -> str:
    """Quita puntos, guiones y espacios, y pasa la K a mayúscula."""
    return _LIMPIAR.sub("", str(rut)).upper()


def calcular_dv(numero: int | str) -> str:
    """Calcula el dígito verificador de un número de RUT (sin DV)."""
    digitos = str(int(numero))
    suma = 0
    factor = 2
    for d in reversed(digitos):
        suma += int(d) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - (suma % 11)
    if resto == 11:
        return "0"
    if resto == 10:
        return "K"
    return str(resto)


def es_valido(rut: str) -> bool:
    """True si el RUT tiene forma correcta y su dígito verificador calza."""
    try:
        parsear(rut)
    except RutInvalido:
        return False
    return True


def parsear(rut: str) -> Rut:
    """Convierte un texto en un Rut validado, o lanza RutInvalido."""
    limpio = limpiar(rut)
    m = _PATRON.match(limpio)
    if not m:
        raise RutInvalido(f"«{rut}» no tiene forma de RUT (ej. 12.345.678-5)")
    numero, dv = int(m.group(1)), m.group(2)
    if numero == 0:
        raise RutInvalido("El número del RUT no puede ser 0")
    esperado = calcular_dv(numero)
    if dv != esperado:
        raise RutInvalido(f"Dígito verificador incorrecto: es {esperado}, no {dv}")
    return Rut(numero=numero, dv=dv)


def formatear(rut: str, puntos: bool = True) -> str:
    """Devuelve el RUT con puntos y guion (12.345.678-5), o solo con guion."""
    limpio = limpiar(rut)
    if len(limpio) < 2 or not limpio[:-1].isdigit():
        raise RutInvalido(f"«{rut}» no tiene forma de RUT")
    cuerpo, dv = str(int(limpio[:-1])), limpio[-1]
    if puntos:
        cuerpo = f"{int(cuerpo):,}".replace(",", ".")
    return f"{cuerpo}-{dv}"
