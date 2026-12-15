"""Servidor MCP de altiro: herramientas chilenas para agentes de IA."""

from __future__ import annotations

from datetime import date

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from altiro import __version__
from altiro import feriados as fer
from altiro import rut as rut_mod
from altiro.indicadores import INDICADORES, Indicadores, IndicadorNoDisponible

INSTRUCCIONES = """\
Herramientas con datos de Chile. Úsalas en vez de adivinar:
- RUT: valida y formatea antes de guardar o enviar un RUT.
- UF, UTM, dólar, euro: valores oficiales del día o de una fecha pasada, y conversiones.
- Feriados y días hábiles: para fechas de entrega y plazos legales (administrativo =
  lunes a viernes según Ley 19.880; judicial = lunes a sábado).
- Mercado Público: licitaciones y órdenes de compra del Estado (requiere ticket).
- SII: estado de una factura electrónica (requiere certificado digital del usuario).
Las fechas van en formato AAAA-MM-DD. Cita la fuente que entrega cada respuesta.
"""

servidor = MCPServer(
    name="altiro",
    title="altiro: datos de Chile",
    instructions=INSTRUCCIONES,
    version=__version__,
    website_url="https://github.com/victorbarrera1/altiro",
)

_LECTURA = ToolAnnotations(read_only_hint=True, open_world_hint=False, idempotent_hint=True)
_LECTURA_RED = ToolAnnotations(read_only_hint=True, open_world_hint=True, idempotent_hint=True)

_indicadores: Indicadores | None = None


def _ind() -> Indicadores:
    global _indicadores
    if _indicadores is None:
        _indicadores = Indicadores()
    return _indicadores


def _fecha(texto: str | None) -> date | None:
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError as e:
        raise ToolError(f"Fecha «{texto}» no válida: usa AAAA-MM-DD") from e


# RUT ---------------------------------------------------------------------------


@servidor.tool(annotations=_LECTURA)
def validar_rut(rut: str) -> dict:
    """Valida un RUT chileno (persona o empresa) y lo devuelve formateado.

    Acepta cualquier formato: 12.345.678-5, 12345678-5 o 123456785.
    Si no es válido, explica por qué (por ejemplo, cuál es el dígito verificador correcto).
    """
    try:
        r = rut_mod.parsear(rut)
    except rut_mod.RutInvalido as e:
        return {"rut": rut, "valido": False, "error": str(e)}
    return {"rut": str(r), "sin_puntos": r.sin_puntos, "valido": True}


@servidor.tool(annotations=_LECTURA)
def calcular_digito_verificador(numero: str) -> dict:
    """Calcula el dígito verificador de un número de RUT (sin el DV)."""
    limpio = rut_mod.limpiar(numero)
    if not limpio.isdigit():
        raise ToolError(f"«{numero}» no es un número de RUT")
    dv = rut_mod.calcular_dv(limpio)
    return {"dv": dv, "rut": rut_mod.formatear(limpio + dv)}


# Indicadores -------------------------------------------------------------------


@servidor.tool(annotations=_LECTURA_RED)
def indicador_economico(indicador: str = "uf", fecha: str | None = None) -> dict:
    """Valor de un indicador económico chileno en una fecha (hoy si no se indica).

    indicador: uf, utm, dolar (dólar observado), euro, ipc, tpm, imacec,
    libra_cobre, ivp o tasa_desempleo.
    Si ese día no hubo publicación (ej. dólar en fin de semana) entrega el último valor anterior
    y su fecha real. La respuesta incluye la fuente (CMF o mindicador.cl).
    """
    try:
        return _ind().valor(indicador, _fecha(fecha)).como_dict()
    except (IndicadorNoDisponible, ValueError) as e:
        raise ToolError(str(e)) from e


@servidor.tool(annotations=_LECTURA_RED)
def convertir_moneda(monto: float, desde: str, hacia: str, fecha: str | None = None) -> dict:
    """Convierte montos entre clp (pesos), uf, utm, dolar y euro con valores oficiales.

    Ej.: 3 UF a pesos → monto=3, desde="uf", hacia="clp".
    """
    try:
        return _ind().convertir(monto, desde, hacia, _fecha(fecha))
    except (IndicadorNoDisponible, ValueError) as e:
        raise ToolError(str(e)) from e


# Feriados ----------------------------------------------------------------------


@servidor.tool(annotations=_LECTURA)
def feriados_chile(anio: int | None = None, region: str | None = None) -> dict:
    """Feriados legales de Chile en un año, marcando los irrenunciables (Ley 19.973).

    region (opcional): código ISO de la región para sumar feriados regionales,
    ej. AP (Arica y Parinacota) o NB (Ñuble).
    """
    try:
        lista = fer.feriados(anio or date.today().year, region)
    except ValueError as e:
        raise ToolError(str(e)) from e
    return {"anio": anio or date.today().year, "feriados": [f.como_dict() for f in lista]}


@servidor.tool(annotations=_LECTURA)
def es_dia_habil(fecha: str, tipo: str = "administrativo", region: str | None = None) -> dict:
    """Indica si una fecha es día hábil en Chile y, si es feriado, cuál.

    tipo: administrativo (lunes a viernes, Ley 19.880), judicial (lunes a sábado) o corrido.
    """
    d = _fecha(fecha)
    _validar_tipo(tipo)
    feriado = fer.es_feriado(d, region)
    return {
        "fecha": d.isoformat(),
        "dia_semana": fer.nombre_dia(d),
        "habil": fer.es_dia_habil(d, tipo, region),  # type: ignore[arg-type]
        "feriado": feriado.como_dict() if feriado else None,
        "tipo": tipo,
    }


@servidor.tool(annotations=_LECTURA)
def calcular_plazo(
    desde: str, dias: int, tipo: str = "administrativo", region: str | None = None
) -> dict:
    """Fecha de vencimiento de un plazo de N días hábiles, contados desde el día siguiente.

    Útil para plazos legales y de entrega. tipo: administrativo (Ley 19.880, lunes a
    viernes), judicial (lunes a sábado) o corrido. Es un cálculo referencial.
    """
    d = _fecha(desde)
    _validar_tipo(tipo)
    vence = fer.sumar_dias_habiles(d, dias, tipo, region)  # type: ignore[arg-type]
    return {
        "desde": d.isoformat(),
        "dias": dias,
        "tipo": tipo,
        "vence": vence.isoformat(),
        "dia_semana": fer.nombre_dia(vence),
    }


@servidor.tool(annotations=_LECTURA)
def contar_dias_habiles(
    desde: str, hasta: str, tipo: str = "administrativo", region: str | None = None
) -> dict:
    """Cuenta los días hábiles entre dos fechas, ambas incluidas."""
    d, h = _fecha(desde), _fecha(hasta)
    _validar_tipo(tipo)
    n = fer.contar_dias_habiles(d, h, tipo, region)  # type: ignore[arg-type]
    return {"desde": d.isoformat(), "hasta": h.isoformat(), "tipo": tipo, "dias_habiles": n}


def _validar_tipo(tipo: str) -> None:
    if tipo not in ("administrativo", "judicial", "corrido"):
        raise ToolError("tipo debe ser administrativo, judicial o corrido")


# Mercado Público ---------------------------------------------------------------


@servidor.tool(annotations=_LECTURA_RED)
def buscar_licitaciones(
    texto: str | None = None,
    estado: str = "activas",
    fecha: str | None = None,
    codigo_organismo: str | None = None,
    limite: int = 20,
) -> dict:
    """Busca licitaciones del Estado en Mercado Público (ChileCompra).

    texto: palabra que debe aparecer en el nombre. estado: activas, publicada, cerrada,
    desierta, adjudicada, revocada, suspendida o todos. Requiere MERCADOPUBLICO_TICKET.
    """
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        return MercadoPublico().buscar_licitaciones(
            texto, estado, _fecha(fecha), codigo_organismo=codigo_organismo, limite=limite
        )
    except (MercadoPublicoError, ValueError) as e:
        raise ToolError(str(e)) from e


@servidor.tool(annotations=_LECTURA_RED)
def ficha_licitacion(codigo: str) -> dict:
    """Detalle de una licitación de Mercado Público por su código (ej. 1509-5-L114)."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        return MercadoPublico().licitacion(codigo)
    except MercadoPublicoError as e:
        raise ToolError(str(e)) from e


@servidor.tool(annotations=_LECTURA_RED)
def orden_de_compra(codigo: str) -> dict:
    """Detalle de una orden de compra de Mercado Público por su código."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        return MercadoPublico().orden_de_compra(codigo)
    except MercadoPublicoError as e:
        raise ToolError(str(e)) from e


@servidor.tool(annotations=_LECTURA_RED)
def proveedor_mercado_publico(rut: str) -> dict:
    """Busca una empresa como proveedor del Estado por su RUT y entrega su código."""
    from altiro.mercadopublico import MercadoPublico, MercadoPublicoError

    try:
        return MercadoPublico().buscar_proveedor(rut)
    except (MercadoPublicoError, rut_mod.RutInvalido) as e:
        raise ToolError(str(e)) from e


# SII ---------------------------------------------------------------------------


@servidor.tool(annotations=_LECTURA_RED)
def estado_dte_sii(
    rut_emisor: str,
    rut_receptor: str,
    tipo: int,
    folio: int,
    fecha_emision: str,
    monto_total: int,
    rut_consultante: str,
) -> dict:
    """Consulta en el SII si una factura u otro DTE fue recibido y si sus datos calzan.

    tipo: 33 factura, 34 factura exenta, 39 boleta, 52 guía de despacho, 56 nota de débito,
    61 nota de crédito. rut_consultante es el RUT del dueño del certificado digital
    configurado en SII_CERT_PATH. Experimental: usa el servicio oficial QueryEstDte.
    """
    try:
        from altiro.sii import SII, SIIError
    except ImportError as e:  # pragma: no cover
        raise ToolError('Instala el extra: pip install "altiro[sii]"') from e
    try:
        return SII().estado_dte(
            rut_consultante,
            rut_emisor,
            rut_receptor,
            tipo,
            folio,
            _fecha(fecha_emision),
            monto_total,
        )
    except (SIIError, rut_mod.RutInvalido) as e:
        raise ToolError(str(e)) from e


@servidor.resource("altiro://indicadores", mime_type="application/json")
def lista_indicadores() -> dict:
    """Indicadores disponibles y su unidad."""
    return {c: {"nombre": i.nombre, "unidad": i.unidad} for c, i in INDICADORES.items()}


def main() -> None:
    servidor.run()


if __name__ == "__main__":  # pragma: no cover
    main()
