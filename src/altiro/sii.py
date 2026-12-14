"""Estado de un documento tributario electrónico (DTE) en el SII. **Experimental.**

Usa los servicios web oficiales del SII, no el portal: primero pide una
*semilla*, la firma con tu certificado digital y la cambia por un *token*
(Autenticación Automática), y luego consulta ``QueryEstDte``, que responde si
el SII recibió la factura y si sus datos calzan.

Necesita:

- tu certificado digital (.pfx o .p12) y su clave, en las variables de entorno
  ``SII_CERT_PATH`` y ``SII_CERT_PASSWORD``. Nunca salen de tu computador;
  solo viaja la firma.
- el extra opcional: ``pip install "altiro[sii]"``.

Por defecto consulta el ambiente de producción (palena.sii.cl). Con
``SII_AMBIENTE=certificacion`` usa el de pruebas (maullin.sii.cl).
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass
from datetime import date
from xml.sax.saxutils import escape

import httpx

from altiro import rut as rut_mod
from altiro.indicadores import TIMEOUT, USER_AGENT

SERVIDORES = {"produccion": "https://palena.sii.cl", "certificacion": "https://maullin.sii.cl"}

ESTADOS_DTE = {
    "DOK": "Documento recibido por el SII. Datos coinciden con los registrados.",
    "DNK": "Documento recibido por el SII, pero los datos NO coinciden con los registrados.",
    "FAU": "Documento no recibido por el SII.",
    "FNA": "Documento no autorizado.",
    "FAN": "Documento anulado.",
    "EMP": "Empresa no autorizada a emitir documentos tributarios electrónicos.",
    "TMD": "Existe nota de débito que modifica el texto del documento.",
    "TMC": "Existe nota de crédito que modifica el texto del documento.",
    "MMD": "Existe nota de débito que modifica los montos del documento.",
    "MMC": "Existe nota de crédito que modifica los montos del documento.",
    "AND": "Existe nota de débito que anula el documento.",
    "ANC": "Existe nota de crédito que anula el documento.",
}

TIPOS_DTE = {
    33: "Factura electrónica",
    34: "Factura no afecta o exenta electrónica",
    39: "Boleta electrónica",
    41: "Boleta exenta electrónica",
    43: "Liquidación factura electrónica",
    46: "Factura de compra electrónica",
    52: "Guía de despacho electrónica",
    56: "Nota de débito electrónica",
    61: "Nota de crédito electrónica",
    110: "Factura de exportación electrónica",
    111: "Nota de débito de exportación electrónica",
    112: "Nota de crédito de exportación electrónica",
}

_DSIG = "http://www.w3.org/2000/09/xmldsig#"
_SOAP = (
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
    'xmlns:def="http://DefaultNamespace"><soapenv:Header/><soapenv:Body>{cuerpo}'
    "</soapenv:Body></soapenv:Envelope>"
)
_ENC = ' soapenv:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"'


class SIIError(RuntimeError):
    """El SII respondió con un error, o falta configuración."""


def _requiere_extra():
    try:
        from cryptography.hazmat.primitives.serialization import pkcs12  # noqa: F401
        from lxml import etree  # noqa: F401
    except ImportError as e:  # pragma: no cover
        raise SIIError('Esta función necesita el extra opcional: pip install "altiro[sii]"') from e


@dataclass
class Certificado:
    clave_privada: object
    certificado: object

    @classmethod
    def desde_pfx(cls, ruta: str, clave: str) -> Certificado:
        _requiere_extra()
        from cryptography.hazmat.primitives.serialization import pkcs12

        with open(ruta, "rb") as f:
            privada, cert, _ = pkcs12.load_key_and_certificates(f.read(), clave.encode())
        if privada is None or cert is None:
            raise SIIError("El archivo no tiene clave privada y certificado")
        return cls(privada, cert)

    @classmethod
    def desde_entorno(cls) -> Certificado:
        ruta = os.environ.get("SII_CERT_PATH")
        clave = os.environ.get("SII_CERT_PASSWORD")
        if not ruta or clave is None:
            raise SIIError(
                "Falta tu certificado digital: define SII_CERT_PATH (archivo .pfx) "
                "y SII_CERT_PASSWORD."
            )
        return cls.desde_pfx(ruta, clave)


def _b64_entero(n: int) -> str:
    return base64.b64encode(n.to_bytes((n.bit_length() + 7) // 8, "big")).decode()


def firmar_semilla(semilla: str, cert: Certificado) -> str:
    """Arma y firma el XML ``getToken`` como pide el SII (XMLDSig, RSA-SHA1, C14N)."""
    _requiere_extra()
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from lxml import etree

    doc = etree.fromstring(
        f"<getToken><item><Semilla>{escape(semilla)}</Semilla></item></getToken>"
    )
    # Firma envuelta (enveloped): el digest se calcula sobre el documento sin la firma.
    digest = base64.b64encode(hashlib.sha1(etree.tostring(doc, method="c14n")).digest()).decode()

    firma = etree.SubElement(doc, f"{{{_DSIG}}}Signature", nsmap={None: _DSIG})
    info = etree.SubElement(firma, f"{{{_DSIG}}}SignedInfo")
    etree.SubElement(
        info,
        f"{{{_DSIG}}}CanonicalizationMethod",
        Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
    )
    etree.SubElement(info, f"{{{_DSIG}}}SignatureMethod", Algorithm=f"{_DSIG}rsa-sha1")
    ref = etree.SubElement(info, f"{{{_DSIG}}}Reference", URI="")
    trans = etree.SubElement(ref, f"{{{_DSIG}}}Transforms")
    etree.SubElement(trans, f"{{{_DSIG}}}Transform", Algorithm=f"{_DSIG}enveloped-signature")
    etree.SubElement(ref, f"{{{_DSIG}}}DigestMethod", Algorithm=f"{_DSIG}sha1")
    etree.SubElement(ref, f"{{{_DSIG}}}DigestValue").text = digest

    info_c14n = etree.tostring(info, method="c14n")
    valor = cert.clave_privada.sign(info_c14n, padding.PKCS1v15(), hashes.SHA1())
    etree.SubElement(firma, f"{{{_DSIG}}}SignatureValue").text = base64.b64encode(valor).decode()

    numeros = cert.clave_privada.public_key().public_numbers()
    key_info = etree.SubElement(firma, f"{{{_DSIG}}}KeyInfo")
    rsa = etree.SubElement(
        etree.SubElement(key_info, f"{{{_DSIG}}}KeyValue"), f"{{{_DSIG}}}RSAKeyValue"
    )
    etree.SubElement(rsa, f"{{{_DSIG}}}Modulus").text = _b64_entero(numeros.n)
    etree.SubElement(rsa, f"{{{_DSIG}}}Exponent").text = _b64_entero(numeros.e)
    x509 = etree.SubElement(key_info, f"{{{_DSIG}}}X509Data")
    der = cert.certificado.public_bytes(serialization.Encoding.DER)
    etree.SubElement(x509, f"{{{_DSIG}}}X509Certificate").text = base64.b64encode(der).decode()
    return etree.tostring(doc, encoding="unicode")


def _respuesta_interna(xml_soap: bytes, etiqueta: str) -> dict[str, str]:
    """Saca el XML del SII que viene como texto dentro de la respuesta SOAP."""
    from lxml import etree

    try:
        sobre = etree.fromstring(xml_soap)
    except etree.XMLSyntaxError as e:
        raise SIIError("El SII respondió algo que no es XML") from e
    nodos = sobre.xpath(f"//*[local-name()='{etiqueta}']")
    if not nodos or not (nodos[0].text or "").strip():
        falla = sobre.xpath("//*[local-name()='faultstring']")
        detalle = falla[0].text if falla else "respuesta vacía"
        raise SIIError(f"El SII no respondió lo esperado: {detalle}")
    interno = etree.fromstring(nodos[0].text.strip().encode())
    return {etree.QName(e).localname: (e.text or "").strip() for e in interno.iter() if len(e) == 0}


class SII:
    def __init__(
        self,
        certificado: Certificado | None = None,
        ambiente: str | None = None,
        cliente: httpx.Client | None = None,
    ):
        _requiere_extra()
        ambiente = (ambiente or os.environ.get("SII_AMBIENTE") or "produccion").lower()
        if ambiente not in SERVIDORES:
            raise SIIError("SII_AMBIENTE debe ser 'produccion' o 'certificacion'")
        self.servidor = SERVIDORES[ambiente]
        self._certificado = certificado
        self.cliente = cliente or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        self._token: str | None = None

    @property
    def certificado(self) -> Certificado:
        if self._certificado is None:
            self._certificado = Certificado.desde_entorno()
        return self._certificado

    def _soap(self, servicio: str, cuerpo: str, etiqueta: str) -> dict[str, str]:
        try:
            r = self.cliente.post(
                f"{self.servidor}/DTEWS/{servicio}",
                content=_SOAP.format(cuerpo=cuerpo).encode(),
                headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'},
            )
        except httpx.HTTPError as e:
            raise SIIError(f"No pude conectar con el SII: {e}") from e
        return _respuesta_interna(r.content, etiqueta)

    def token(self) -> str:
        if self._token:
            return self._token
        semilla = self._soap("CrSeed.jws", f"<def:getSeed{_ENC}/>", "getSeedReturn")
        if semilla.get("ESTADO") != "00" or not semilla.get("SEMILLA"):
            raise SIIError(f"El SII no entregó semilla (estado {semilla.get('ESTADO')})")
        firmado = firmar_semilla(semilla["SEMILLA"], self.certificado)
        resp = self._soap(
            "GetTokenFromSeed.jws",
            f"<def:getToken{_ENC}><pszXml>{escape(firmado)}</pszXml></def:getToken>",
            "getTokenReturn",
        )
        if resp.get("ESTADO") != "00" or not resp.get("TOKEN"):
            raise SIIError(
                f"El SII rechazó la firma (estado {resp.get('ESTADO')}: {resp.get('GLOSA', '')})"
            )
        self._token = resp["TOKEN"]
        return self._token

    def estado_dte(
        self,
        rut_consultante: str,
        rut_emisor: str,
        rut_receptor: str,
        tipo: int,
        folio: int,
        fecha_emision: date,
        monto_total: int,
    ) -> dict:
        """Consulta si el SII recibió un DTE y si sus datos calzan."""
        cons, emi, rec = (rut_mod.parsear(x) for x in (rut_consultante, rut_emisor, rut_receptor))
        params = [
            ("RutConsultante", cons.numero),
            ("DvConsultante", cons.dv),
            ("RutCompania", emi.numero),
            ("DvCompania", emi.dv),
            ("RutReceptor", rec.numero),
            ("DvReceptor", rec.dv),
            ("TipoDte", int(tipo)),
            ("FolioDte", int(folio)),
            ("FechaEmisionDte", fecha_emision.strftime("%d%m%Y")),
            ("MontoDte", int(monto_total)),
            ("Token", self.token()),
        ]
        campos = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in params)
        resp = self._soap(
            "QueryEstDte.jws", f"<def:getEstDte{_ENC}>{campos}</def:getEstDte>", "getEstDteReturn"
        )
        estado = resp.get("ESTADO", "")
        if estado in ("001", "002", "003"):
            self._token = None
            raise SIIError(f"Token del SII no válido (estado {estado}); vuelve a intentar")
        return {
            "estado": estado,
            "descripcion": ESTADOS_DTE.get(estado)
            or resp.get("GLOSA_ESTADO")
            or resp.get("GLOSA")
            or "Estado desconocido",
            "tipo": TIPOS_DTE.get(int(tipo), f"Tipo {tipo}"),
            "folio": int(folio),
            "emisor": str(emi),
            "receptor": str(rec),
            "error": resp.get("GLOSA_ERR") or None,
            "numero_atencion": resp.get("NUM_ATENCION") or None,
            "fuente": f"SII ({self.servidor.removeprefix('https://')}, QueryEstDte)",
        }
