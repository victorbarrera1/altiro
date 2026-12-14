"""Licitaciones y órdenes de compra del Estado en Mercado Público (ChileCompra).

Usa la API oficial https://api.mercadopublico.cl. Necesita un *ticket*
gratuito y personal que se pide en ese sitio con ClaveÚnica; se pasa en la
variable de entorno ``MERCADOPUBLICO_TICKET``. Cada ticket permite 10.000
consultas al día. Los datos son de ChileCompra y así se indica en cada
respuesta, como piden sus condiciones de uso.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any

import httpx

from altiro import rut as rut_mod
from altiro.indicadores import TIMEOUT, USER_AGENT

BASE = "https://api.mercadopublico.cl/servicios/v1/publico"
FUENTE = "ChileCompra (api.mercadopublico.cl)"

ESTADOS_LICITACION = {
    5: "Publicada",
    6: "Cerrada",
    7: "Desierta",
    8: "Adjudicada",
    18: "Revocada",
    19: "Suspendida",
}
FILTROS_LICITACION = [
    "activas",
    "publicada",
    "cerrada",
    "desierta",
    "adjudicada",
    "revocada",
    "suspendida",
    "todos",
]
FILTROS_ORDEN = ["aceptada", "cancelada", "recepcionconforme", "pendienterecepcion", "todos"]


class MercadoPublicoError(RuntimeError):
    """La API respondió con un error o no hay ticket configurado."""


def url_ficha_licitacion(codigo: str) -> str:
    return (
        "https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx"
        f"?idlicitacion={codigo}"
    )


def _fecha(d: date) -> str:
    return d.strftime("%d%m%Y")


def _g(d: Any, *ruta: str) -> Any:
    for clave in ruta:
        if not isinstance(d, dict):
            return None
        d = d.get(clave)
    return d


class MercadoPublico:
    def __init__(self, ticket: str | None = None, cliente: httpx.Client | None = None):
        self.ticket = ticket or os.environ.get("MERCADOPUBLICO_TICKET")
        self.cliente = cliente or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})

    def _get(self, recurso: str, **params: Any) -> dict:
        if not self.ticket:
            raise MercadoPublicoError(
                "Falta el ticket de Mercado Público. Pídelo gratis en "
                "https://api.mercadopublico.cl y guárdalo en la variable de entorno "
                "MERCADOPUBLICO_TICKET."
            )
        params = {k: v for k, v in params.items() if v is not None}
        params["ticket"] = self.ticket
        try:
            r = self.cliente.get(f"{BASE}/{recurso}", params=params)
        except httpx.HTTPError as e:
            raise MercadoPublicoError(f"No pude conectar con Mercado Público: {e}") from e
        try:
            datos = r.json()
        except ValueError as e:
            raise MercadoPublicoError(f"Respuesta inesperada (HTTP {r.status_code})") from e
        if isinstance(datos, dict) and "Mensaje" in datos and "Listado" not in datos:
            raise MercadoPublicoError(f"Mercado Público: {datos['Mensaje']}")
        if r.status_code >= 400:
            raise MercadoPublicoError(f"Mercado Público respondió HTTP {r.status_code}")
        return datos

    # Licitaciones ---------------------------------------------------------

    def licitacion(self, codigo: str) -> dict:
        """Ficha de una licitación por su código (ej. 1509-5-L114)."""
        datos = self._get("licitaciones.json", codigo=codigo)
        listado = datos.get("Listado") or []
        if not listado:
            raise MercadoPublicoError(f"No encontré la licitación {codigo}")
        return _resumen_licitacion(listado[0], completo=True)

    def buscar_licitaciones(
        self,
        texto: str | None = None,
        estado: str = "activas",
        fecha: date | None = None,
        codigo_organismo: str | None = None,
        codigo_proveedor: str | None = None,
        limite: int = 20,
    ) -> dict:
        """Busca licitaciones por estado, fecha u organismo y filtra por texto en el nombre.

        La API no busca por palabras, así que el filtro de texto se aplica aquí,
        sobre los resultados que entrega.
        """
        estado = estado.lower()
        if estado not in FILTROS_LICITACION:
            raise ValueError(f"Estado no válido. Opciones: {', '.join(FILTROS_LICITACION)}")
        datos = self._get(
            "licitaciones.json",
            estado=estado,
            fecha=_fecha(fecha) if fecha else None,
            CodigoOrganismo=codigo_organismo,
            CodigoProveedor=codigo_proveedor,
        )
        listado = datos.get("Listado") or []
        if texto:
            buscado = texto.lower()
            listado = [x for x in listado if buscado in (x.get("Nombre") or "").lower()]
        return {
            "total": len(listado),
            "mostrando": min(len(listado), limite),
            "licitaciones": [_resumen_licitacion(x) for x in listado[:limite]],
            "fuente": FUENTE,
        }

    # Órdenes de compra -----------------------------------------------------

    def orden_de_compra(self, codigo: str) -> dict:
        """Detalle de una orden de compra por su código (ej. 2097-241-SE14)."""
        datos = self._get("ordenesdecompra.json", codigo=codigo)
        listado = datos.get("Listado") or []
        if not listado:
            raise MercadoPublicoError(f"No encontré la orden de compra {codigo}")
        oc = listado[0]
        return {
            "codigo": oc.get("Codigo"),
            "nombre": oc.get("Nombre"),
            "estado": oc.get("Estado") or oc.get("CodigoEstado"),
            "total": oc.get("Total"),
            "moneda": oc.get("TipoMoneda"),
            "fecha_envio": _g(oc, "Fechas", "FechaEnvio"),
            "comprador": _g(oc, "Comprador", "NombreOrganismo"),
            "proveedor": _g(oc, "Proveedor", "Nombre"),
            "rut_proveedor": _g(oc, "Proveedor", "RutSucursal"),
            "licitacion": oc.get("CodigoLicitacion"),
            "fuente": FUENTE,
        }

    def buscar_ordenes(
        self,
        estado: str = "todos",
        fecha: date | None = None,
        codigo_organismo: str | None = None,
        codigo_proveedor: str | None = None,
        limite: int = 20,
    ) -> dict:
        estado = estado.lower()
        if estado not in FILTROS_ORDEN:
            raise ValueError(f"Estado no válido. Opciones: {', '.join(FILTROS_ORDEN)}")
        datos = self._get(
            "ordenesdecompra.json",
            estado=estado,
            fecha=_fecha(fecha or date.today()),
            CodigoOrganismo=codigo_organismo,
            CodigoProveedor=codigo_proveedor,
        )
        listado = datos.get("Listado") or []
        return {
            "total": len(listado),
            "mostrando": min(len(listado), limite),
            "ordenes": [
                {
                    "codigo": x.get("Codigo"),
                    "nombre": x.get("Nombre"),
                    "estado": x.get("CodigoEstado"),
                }
                for x in listado[:limite]
            ],
            "fuente": FUENTE,
        }

    # Empresas --------------------------------------------------------------

    def buscar_proveedor(self, rut: str) -> dict:
        """Código de proveedor en Mercado Público a partir del RUT de la empresa."""
        r = rut_mod.parsear(rut)
        datos = self._get("Empresas/BuscarProveedor", rutempresaproveedor=str(r))
        empresas = datos.get("listaEmpresas") or []
        if not empresas:
            raise MercadoPublicoError(f"{r} no aparece como proveedor en Mercado Público")
        e = empresas[0]
        return {
            "rut": str(r),
            "codigo_proveedor": e.get("CodigoEmpresa"),
            "nombre": e.get("NombreEmpresa"),
            "fuente": FUENTE,
        }


def _resumen_licitacion(x: dict, completo: bool = False) -> dict:
    estado = x.get("CodigoEstado")
    codigo = x.get("CodigoExterno")
    salida = {
        "codigo": codigo,
        "nombre": x.get("Nombre"),
        "estado": ESTADOS_LICITACION.get(estado, x.get("Estado") or estado),
        "fecha_cierre": x.get("FechaCierre") or _g(x, "Fechas", "FechaCierre"),
        "url": url_ficha_licitacion(codigo) if codigo else None,
    }
    if completo:
        salida.update(
            {
                "descripcion": x.get("Descripcion"),
                "organismo": _g(x, "Comprador", "NombreOrganismo"),
                "region": _g(x, "Comprador", "RegionUnidad"),
                "fecha_publicacion": _g(x, "Fechas", "FechaPublicacion"),
                "monto_estimado": x.get("MontoEstimado"),
                "moneda": x.get("Moneda"),
                "tipo": x.get("Tipo"),
                "cantidad_items": _g(x, "Items", "Cantidad"),
                "fuente": FUENTE,
            }
        )
    return salida
