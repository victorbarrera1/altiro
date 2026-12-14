"""Línea de comandos de altiro."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Annotated

import typer

from altiro import __version__
from altiro import feriados as fer
from altiro import rut as rut_mod
from altiro.indicadores import INDICADORES, Indicadores, IndicadorNoDisponible

app = typer.Typer(
    help="Datos de Chile al tiro: RUT, UF, UTM, dólar, feriados, Mercado Público y SII.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
)

_estado = {"json": False}
_PLURAL = {
    "administrativo": "hábiles administrativos",
    "judicial": "hábiles judiciales",
    "corrido": "corridos",
}

FechaOpt = Annotated[
    str | None, typer.Option("--fecha", "-f", help="Fecha AAAA-MM-DD (por defecto, hoy).")
]
RegionOpt = Annotated[
    str | None, typer.Option("--region", "-r", help="Código de región, ej. AP o NB.")
]


def _fecha(texto: str | None) -> date | None:
    if texto is None:
        return None
    for formato in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            pass
    raise typer.BadParameter(f"«{texto}» no es una fecha (usa AAAA-MM-DD)")


def _miles(numero: float, decimales: int = 2) -> str:
    texto = f"{numero:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _salida(datos, texto: str) -> None:
    if _estado["json"]:
        typer.echo(json.dumps(datos, ensure_ascii=False, indent=2, default=str))
    else:
        typer.echo(texto)


def _error(mensaje: str) -> None:
    typer.secho(f"✗ {mensaje}", fg="red", err=True)
    raise typer.Exit(1)


def _version(valor: bool):
    if valor:
        typer.echo(f"altiro {__version__}")
        raise typer.Exit()


@app.callback()
def principal(
    json_: Annotated[bool, typer.Option("--json", help="Salida en JSON, para scripts.")] = False,
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Versión.")
    ] = False,
):
    _estado["json"] = json_


# RUT -----------------------------------------------------------------------


@app.command()
def rut(valor: Annotated[str, typer.Argument(help="RUT con o sin puntos y guion.")]):
    """Valida un RUT y lo muestra bien formateado."""
    try:
        r = rut_mod.parsear(valor)
    except rut_mod.RutInvalido as e:
        if _estado["json"]:
            _salida({"rut": valor, "valido": False, "error": str(e)}, "")
            raise typer.Exit(1) from e
        _error(str(e))
    _salida(
        {"rut": str(r), "valido": True, "numero": r.numero, "dv": r.dv},
        f"✓ {r} es válido",
    )


@app.command()
def dv(numero: Annotated[str, typer.Argument(help="Número del RUT sin dígito verificador.")]):
    """Calcula el dígito verificador de un RUT."""
    limpio = rut_mod.limpiar(numero)
    if not limpio.isdigit():
        _error(f"«{numero}» no es un número")
    d = rut_mod.calcular_dv(limpio)
    r = rut_mod.formatear(limpio + d)
    _salida({"numero": int(limpio), "dv": d, "rut": r}, f"{r}  (dígito verificador: {d})")


# Indicadores -----------------------------------------------------------------


def _mostrar_indicador(codigo: str, fecha: str | None) -> None:
    try:
        v = Indicadores().valor(codigo, _fecha(fecha))
    except (IndicadorNoDisponible, ValueError) as e:
        _error(str(e))
    if v.unidad == "CLP":
        cifra = f"${_miles(v.valor)}"
    elif v.unidad == "USD":
        cifra = f"US${_miles(v.valor)}"
    else:
        cifra = f"{_miles(v.valor)}%"
    _salida(v.como_dict(), f"{v.nombre}: {cifra}  ({v.fecha:%d-%m-%Y}, fuente: {v.fuente})")


@app.command()
def uf(fecha: FechaOpt = None):
    """Valor de la UF."""
    _mostrar_indicador("uf", fecha)


@app.command()
def utm(fecha: FechaOpt = None):
    """Valor de la UTM del mes."""
    _mostrar_indicador("utm", fecha)


@app.command()
def dolar(fecha: FechaOpt = None):
    """Dólar observado."""
    _mostrar_indicador("dolar", fecha)


@app.command()
def euro(fecha: FechaOpt = None):
    """Valor del euro."""
    _mostrar_indicador("euro", fecha)


@app.command()
def indicador(
    codigo: Annotated[str, typer.Argument(help=f"Uno de: {', '.join(INDICADORES)}")],
    fecha: FechaOpt = None,
):
    """Cualquier indicador: ipc, tpm, imacec, libra_cobre, ivp, tasa_desempleo…"""
    _mostrar_indicador(codigo, fecha)


@app.command()
def convertir(
    monto: Annotated[float, typer.Argument(help="Cantidad a convertir.")],
    desde: Annotated[str, typer.Argument(help="clp, uf, utm, dolar o euro.")],
    hacia: Annotated[str, typer.Argument(help="clp, uf, utm, dolar o euro.")],
    fecha: FechaOpt = None,
):
    """Convierte entre pesos, UF, UTM, dólares y euros. Ej: altiro convertir 3 uf clp"""
    try:
        r = Indicadores().convertir(monto, desde, hacia, _fecha(fecha))
    except (IndicadorNoDisponible, ValueError) as e:
        _error(str(e))
    dec = 0 if r["hacia"] == "clp" else 2
    _salida(
        r,
        f"{_miles(monto, 2 if monto % 1 else 0)} {r['desde'].upper()} = "
        f"{_miles(r['resultado'], dec)} {r['hacia'].upper()}",
    )


# Feriados ----------------------------------------------------------------------


@app.command()
def feriados(
    anio: Annotated[int | None, typer.Argument(help="Año (por defecto, el actual).")] = None,
    region: RegionOpt = None,
):
    """Feriados del año. Marca con ● los irrenunciables."""
    try:
        lista = fer.feriados(anio or date.today().year, region)
    except ValueError as e:
        _error(str(e))
    lineas = [
        f"{'●' if f.irrenunciable else ' '} {f.fecha:%d-%m} {f.dia_semana:<9} {f.nombre}"
        for f in lista
    ]
    _salida([f.como_dict() for f in lista], "\n".join(lineas) + "\n\n● irrenunciable")


@app.command("proximo-feriado")
def proximo_feriado(
    cantidad: Annotated[int, typer.Option("--cantidad", "-n")] = 1,
    region: RegionOpt = None,
):
    """El próximo feriado (o los próximos N)."""
    hoy = date.today()
    lista = fer.proximos_feriados(hoy, cantidad, region)
    lineas = []
    for f in lista:
        dias = (f.fecha - hoy).days
        cuando = "hoy" if dias == 0 else ("mañana" if dias == 1 else f"en {dias} días")
        lineas.append(f"{f.nombre}: {f.dia_semana} {f.fecha:%d-%m-%Y} ({cuando})")
    _salida([f.como_dict() for f in lista], "\n".join(lineas))


TipoOpt = Annotated[
    str,
    typer.Option(
        "--tipo",
        "-t",
        help="administrativo (lun-vie, Ley 19.880), judicial (lun-sáb) o corrido.",
    ),
]


@app.command()
def habiles(
    desde: Annotated[str, typer.Argument(help="Fecha inicial AAAA-MM-DD.")],
    hasta: Annotated[str, typer.Argument(help="Fecha final AAAA-MM-DD.")],
    tipo: TipoOpt = "administrativo",
    region: RegionOpt = None,
):
    """Cuenta los días hábiles entre dos fechas (ambas incluidas)."""
    d, h = _fecha(desde), _fecha(hasta)
    n = fer.contar_dias_habiles(d, h, tipo, region)  # type: ignore[arg-type]
    _salida(
        {"desde": d, "hasta": h, "tipo": tipo, "dias_habiles": n},
        f"{n} días hábiles ({tipo}) entre el {d:%d-%m-%Y} y el {h:%d-%m-%Y}",
    )


@app.command()
def plazo(
    desde: Annotated[str, typer.Argument(help="Fecha de notificación AAAA-MM-DD.")],
    dias: Annotated[int, typer.Argument(help="Días hábiles del plazo.")],
    tipo: TipoOpt = "administrativo",
    region: RegionOpt = None,
):
    """Fecha en que vence un plazo de N días hábiles."""
    d = _fecha(desde)
    vence = fer.sumar_dias_habiles(d, dias, tipo, region)  # type: ignore[arg-type]
    dia = fer.nombre_dia(vence)
    _salida(
        {"desde": d, "dias": dias, "tipo": tipo, "vence": vence},
        f"Vence el {dia} {vence:%d-%m-%Y} ({dias} días {_PLURAL.get(tipo, tipo)} "
        f"desde el {d:%d-%m-%Y})",
    )


# Mercado Público -------------------------------------------------------------------


@app.command()
def licitaciones(
    texto: Annotated[str | None, typer.Argument(help="Palabra a buscar en el nombre.")] = None,
    estado: Annotated[str, typer.Option("--estado", "-e")] = "activas",
    fecha: FechaOpt = None,
    limite: Annotated[int, typer.Option("--limite", "-n")] = 15,
):
    """Busca licitaciones en Mercado Público. Necesita MERCADOPUBLICO_TICKET."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        r = MercadoPublico().buscar_licitaciones(texto, estado, _fecha(fecha), limite=limite)
    except (MercadoPublicoError, ValueError) as e:
        _error(str(e))
    lineas = [f"{r['total']} licitaciones ({estado}), mostrando {r['mostrando']}:"]
    for x in r["licitaciones"]:
        lineas.append(f"  {x['codigo']:<16} {x['estado']:<10} {x['nombre']}")
    lineas.append(f"Fuente: {r['fuente']}")
    _salida(r, "\n".join(lineas))


@app.command()
def licitacion(codigo: Annotated[str, typer.Argument(help="Código, ej. 1509-5-L114.")]):
    """Ficha de una licitación de Mercado Público."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        r = MercadoPublico().licitacion(codigo)
    except MercadoPublicoError as e:
        _error(str(e))
    texto = "\n".join(f"{k}: {v}" for k, v in r.items() if v not in (None, ""))
    _salida(r, texto)


@app.command("orden-compra")
def orden_compra(codigo: Annotated[str, typer.Argument(help="Código, ej. 2097-241-SE14.")]):
    """Detalle de una orden de compra de Mercado Público."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        r = MercadoPublico().orden_de_compra(codigo)
    except MercadoPublicoError as e:
        _error(str(e))
    texto = "\n".join(f"{k}: {v}" for k, v in r.items() if v not in (None, ""))
    _salida(r, texto)


# SII ---------------------------------------------------------------------------


@app.command()
def dte(
    emisor: Annotated[str, typer.Option(help="RUT del emisor.")],
    receptor: Annotated[str, typer.Option(help="RUT del receptor.")],
    folio: Annotated[int, typer.Option(help="Folio del documento.")],
    fecha: Annotated[str, typer.Option(help="Fecha de emisión AAAA-MM-DD.")],
    monto: Annotated[int, typer.Option(help="Monto total en pesos.")],
    consultante: Annotated[str, typer.Option(help="Tu RUT (dueño del certificado).")],
    tipo: Annotated[int, typer.Option(help="Tipo de DTE: 33 factura, 61 nota de crédito…")] = 33,
):
    """Estado de una factura u otro DTE en el SII (experimental, usa tu certificado)."""
    from altiro.sii import SII, SIIError

    try:
        r = SII().estado_dte(consultante, emisor, receptor, tipo, folio, _fecha(fecha), monto)
    except (SIIError, rut_mod.RutInvalido) as e:
        _error(str(e))
    _salida(r, f"{r['estado']}: {r['descripcion']}\n{r['tipo']} N° {r['folio']} de {r['emisor']}")


# MCP ---------------------------------------------------------------------------


@app.command()
def mcp(
    transporte: Annotated[
        str, typer.Option("--transporte", help="stdio (por defecto) o streamable-http.")
    ] = "stdio",
):
    """Inicia el servidor MCP para Claude, Codex, Cursor y otros agentes."""
    from altiro.server import servidor

    servidor.run(transport=transporte)  # type: ignore[arg-type]


if __name__ == "__main__":  # pragma: no cover
    app()
