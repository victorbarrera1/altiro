"""Indicadores económicos de Chile: UF, UTM, dólar, euro, IPC y otros.

Fuentes, en orden:

1. **CMF** (Comisión para el Mercado Financiero), la fuente oficial. Necesita
   una clave gratuita que se pide en https://api.cmfchile.cl y se pasa en la
   variable de entorno ``CMF_API_KEY``.
2. **mindicador.cl**, una API abierta y sin clave que publica los mismos
   valores (toma los datos del Banco Central y el SII).

Si una fuente falla, se prueba la siguiente. Cada respuesta dice de qué
fuente salió el valor.
"""

from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Protocol

import httpx

from altiro import __version__

USER_AGENT = f"altiro/{__version__} (+https://github.com/victorbarrera1/altiro)"
TIMEOUT = 10.0


@dataclass(frozen=True)
class Indicador:
    codigo: str
    nombre: str
    unidad: str
    # Código en la API de la CMF y nombre de la lista en su JSON; None si la CMF no lo publica.
    cmf: tuple[str, str] | None


INDICADORES: dict[str, Indicador] = {
    "uf": Indicador("uf", "Unidad de Fomento", "CLP", ("uf", "UFs")),
    "utm": Indicador("utm", "Unidad Tributaria Mensual", "CLP", ("utm", "UTMs")),
    "dolar": Indicador("dolar", "Dólar observado", "CLP", ("dolar", "Dolares")),
    "euro": Indicador("euro", "Euro", "CLP", ("euro", "Euros")),
    "ipc": Indicador(
        "ipc", "Índice de Precios al Consumidor (variación mensual)", "%", ("ipc", "IPCs")
    ),
    "ivp": Indicador("ivp", "Índice de Valor Promedio", "CLP", None),
    "tpm": Indicador("tpm", "Tasa de Política Monetaria", "%", None),
    "imacec": Indicador("imacec", "Imacec", "%", None),
    "libra_cobre": Indicador("libra_cobre", "Libra de cobre", "USD", None),
    "tasa_desempleo": Indicador("tasa_desempleo", "Tasa de desempleo", "%", None),
}

_ALIAS = {"dólar": "dolar", "usd": "dolar", "eur": "euro", "cobre": "libra_cobre"}


class IndicadorNoDisponible(RuntimeError):
    """Ninguna fuente pudo entregar el valor pedido."""


@dataclass(frozen=True)
class Valor:
    indicador: str
    nombre: str
    fecha: date
    valor: float
    unidad: str
    fuente: str

    def como_dict(self) -> dict:
        d = asdict(self)
        d["fecha"] = self.fecha.isoformat()
        return d


class Fuente(Protocol):
    nombre: str

    def serie(self, ind: Indicador, anio: int, mes: int) -> list[tuple[date, float]]:
        """Valores del indicador en ese mes (o en el año, si la fuente no filtra por mes)."""
        ...


def normalizar_codigo(codigo: str) -> Indicador:
    c = codigo.strip().lower()
    c = _ALIAS.get(c, c)
    if c not in INDICADORES:
        raise ValueError(f"Indicador desconocido «{codigo}». Opciones: {', '.join(INDICADORES)}")
    return INDICADORES[c]


def _numero_cmf(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", "."))


class FuenteCMF:
    nombre = "CMF (api.cmfchile.cl)"
    base = "https://api.cmfchile.cl/api-sbifv3/recursos_api"

    def __init__(self, api_key: str, cliente: httpx.Client):
        self.api_key = api_key
        self.cliente = cliente

    def serie(self, ind: Indicador, anio: int, mes: int) -> list[tuple[date, float]]:
        if ind.cmf is None:
            return []
        recurso, lista = ind.cmf
        r = self.cliente.get(
            f"{self.base}/{recurso}/{anio}/{mes:02d}",
            params={"apikey": self.api_key, "formato": "json"},
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        datos = r.json().get(lista, [])
        return [(date.fromisoformat(d["Fecha"][:10]), _numero_cmf(d["Valor"])) for d in datos]


class FuenteMindicador:
    nombre = "mindicador.cl"
    base = "https://mindicador.cl/api"

    def __init__(self, cliente: httpx.Client):
        self.cliente = cliente

    def serie(self, ind: Indicador, anio: int, mes: int) -> list[tuple[date, float]]:
        r = self.cliente.get(f"{self.base}/{ind.codigo}/{anio}")
        if r.status_code == 404:
            return []
        r.raise_for_status()
        datos = r.json().get("serie", [])
        # mindicador entrega la medianoche de Chile en UTC (03:00Z o 04:00Z): la fecha calza.
        return [(date.fromisoformat(d["fecha"][:10]), float(d["valor"])) for d in datos]


def _nuevo_cliente() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


class Indicadores:
    """Consulta indicadores con caché en memoria y varias fuentes de respaldo."""

    def __init__(
        self,
        fuentes: list[Fuente] | None = None,
        cliente: httpx.Client | None = None,
        ttl: float = 3600,
    ):
        self.cliente = cliente or _nuevo_cliente()
        if fuentes is None:
            fuentes = []
            clave = os.environ.get("CMF_API_KEY")
            if clave:
                fuentes.append(FuenteCMF(clave, self.cliente))
            fuentes.append(FuenteMindicador(self.cliente))
        self.fuentes = fuentes
        self.ttl = ttl
        self._cache: dict[tuple[str, str, int, int], tuple[float, list[tuple[date, float]]]] = {}

    def _serie(self, fuente: Fuente, ind: Indicador, anio: int, mes: int):
        clave = (fuente.nombre, ind.codigo, anio, mes)
        guardado = self._cache.get(clave)
        if guardado and time.monotonic() - guardado[0] < self.ttl:
            return guardado[1]
        datos = fuente.serie(ind, anio, mes)
        self._cache[clave] = (time.monotonic(), datos)
        return datos

    def valor(self, codigo: str, fecha: date | None = None) -> Valor:
        """Valor vigente en `fecha` (hoy si no se indica).

        Si ese día no hay publicación (por ejemplo, el dólar en fin de semana),
        se entrega el último valor publicado antes de esa fecha.
        """
        ind = normalizar_codigo(codigo)
        fecha = fecha or hoy_en_chile()
        errores: list[str] = []
        for fuente in self.fuentes:
            try:
                encontrado = self._buscar(fuente, ind, fecha)
            except (httpx.HTTPError, ValueError, KeyError) as e:
                errores.append(f"{fuente.nombre}: {e.__class__.__name__}: {e}")
                continue
            if encontrado:
                f, v = encontrado
                return Valor(ind.codigo, ind.nombre, f, v, ind.unidad, fuente.nombre)
            errores.append(f"{fuente.nombre}: sin datos")
        raise IndicadorNoDisponible(
            f"No pude obtener {ind.nombre} para {fecha.isoformat()}. " + "; ".join(errores)
        )

    def _buscar(self, fuente: Fuente, ind: Indicador, fecha: date):
        anio, mes = fecha.year, fecha.month
        for _ in range(3):  # el mes pedido y hasta dos meses hacia atrás
            datos = [(f, v) for f, v in self._serie(fuente, ind, anio, mes) if f <= fecha]
            if datos:
                return max(datos)
            anio, mes = (anio - 1, 12) if mes == 1 else (anio, mes - 1)
        return None

    def convertir(self, monto: float, desde: str, hacia: str, fecha: date | None = None) -> dict:
        """Convierte entre pesos (clp) y uf, utm, dolar o euro."""
        desde_c = (
            "clp" if desde.lower() in ("clp", "pesos", "$") else normalizar_codigo(desde).codigo
        )
        hacia_c = (
            "clp" if hacia.lower() in ("clp", "pesos", "$") else normalizar_codigo(hacia).codigo
        )
        usados: list[Valor] = []

        def a_pesos(codigo: str) -> float:
            if codigo == "clp":
                return 1.0
            if INDICADORES[codigo].unidad != "CLP":
                raise ValueError(f"{codigo} no se puede convertir a pesos")
            v = self.valor(codigo, fecha)
            usados.append(v)
            return v.valor

        resultado = monto * a_pesos(desde_c) / a_pesos(hacia_c)
        return {
            "monto": monto,
            "desde": desde_c,
            "hacia": hacia_c,
            "resultado": round(resultado, 4 if hacia_c != "clp" else 0),
            "valores_usados": [v.como_dict() for v in usados],
        }


def _codigo_moneda(texto: str) -> str:
    if texto.strip().lower() in ("clp", "peso", "pesos", "$"):
        return "clp"
    return normalizar_codigo(texto).codigo


def hoy_en_chile() -> date:
    """Fecha actual en Chile continental."""
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Santiago")).date()
    except Exception:  # sin base de zonas horarias (algunos Windows)
        return date.today()
