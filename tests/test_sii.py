import base64
import hashlib
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

import httpx
import pytest
import respx

pytest.importorskip("cryptography")
etree = pytest.importorskip("lxml.etree")

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from altiro.sii import SII, Certificado, SIIError, firmar_semilla  # noqa: E402

DSIG = "{http://www.w3.org/2000/09/xmldsig#}"
SERV = "https://maullin.sii.cl/DTEWS"


@pytest.fixture(scope="module")
def cert():
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Prueba Altiro")])
    ahora = datetime.now(timezone.utc)
    c = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(clave.public_key())
        .serial_number(1)
        .not_valid_before(ahora)
        .not_valid_after(ahora + timedelta(days=1))
        .sign(clave, hashes.SHA256())
    )
    return Certificado(clave, c)


def soap(etiqueta, interno):
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<soapenv:Body><ns1:R xmlns:ns1='x'><{etiqueta}>{escape(interno)}</{etiqueta}></ns1:R>"
        "</soapenv:Body></soapenv:Envelope>"
    )


def resp_sii(hdr, body=""):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<SII:RESPUESTA xmlns:SII="http://www.sii.cl/XMLSchema">'
        f"<SII:RESP_HDR>{hdr}</SII:RESP_HDR><SII:RESP_BODY>{body}</SII:RESP_BODY>"
        "</SII:RESPUESTA>"
    )


def test_firma_de_la_semilla_es_verificable(cert):
    firmado = firmar_semilla("000000000078", cert)
    doc = etree.fromstring(firmado)
    assert doc.findtext("item/Semilla") == "000000000078"
    firma = doc.find(f"{DSIG}Signature")

    # Digest: documento sin la firma (transformación enveloped), C14N, SHA-1.
    sin_firma = etree.fromstring(firmado)
    sin_firma.remove(sin_firma.find(f"{DSIG}Signature"))
    esperado = base64.b64encode(
        hashlib.sha1(etree.tostring(sin_firma, method="c14n")).digest()
    ).decode()
    assert firma.findtext(f".//{DSIG}DigestValue") == esperado

    # La firma de SignedInfo canonicalizado se verifica con la clave pública.
    info = firma.find(f"{DSIG}SignedInfo")
    valor = base64.b64decode(firma.findtext(f"{DSIG}SignatureValue"))
    cert.clave_privada.public_key().verify(
        valor, etree.tostring(info, method="c14n"), padding.PKCS1v15(), hashes.SHA1()
    )
    assert firma.find(f".//{DSIG}RSAKeyValue/{DSIG}Modulus") is not None
    assert firma.find(f".//{DSIG}X509Certificate") is not None


@respx.mock
def test_flujo_completo_semilla_token_y_estado(cert):
    respx.post(f"{SERV}/CrSeed.jws").respond(
        text=soap(
            "getSeedReturn", resp_sii("<ESTADO>00</ESTADO>", "<SEMILLA>000000000078</SEMILLA>")
        )
    )
    token = respx.post(f"{SERV}/GetTokenFromSeed.jws").respond(
        text=soap(
            "getTokenReturn",
            resp_sii("<ESTADO>00</ESTADO><GLOSA>Token Creado</GLOSA>", "<TOKEN>ABC123</TOKEN>"),
        )
    )
    consulta = respx.post(f"{SERV}/QueryEstDte.jws").respond(
        text=soap(
            "getEstDteReturn",
            resp_sii(
                "<ESTADO>DOK</ESTADO><GLOSA_ESTADO>Documento Recibido</GLOSA_ESTADO>"
                "<ERR_CODE>0</ERR_CODE><NUM_ATENCION>1 ( 2026/12/14 )</NUM_ATENCION>"
            ),
        )
    )
    with httpx.Client() as c:
        sii = SII(certificado=cert, ambiente="certificacion", cliente=c)
        r = sii.estado_dte(
            rut_consultante="11.111.111-1",
            rut_emisor="76.086.428-5",
            rut_receptor="60.803.000-K",
            tipo=33,
            folio=1234,
            fecha_emision=date(2026, 12, 1),
            monto_total=119000,
        )
    assert r["estado"] == "DOK"
    assert r["tipo"] == "Factura electrónica"
    assert "coinciden" in r["descripcion"]
    # La firma viaja escapada dentro de pszXml.
    assert b"&lt;getToken&gt;" in token.calls.last.request.content
    cuerpo = consulta.calls.last.request.content.decode()
    for fragmento in [
        "<RutCompania>76086428</RutCompania>",
        "<DvCompania>5</DvCompania>",
        "<DvReceptor>K</DvReceptor>",
        "<FechaEmisionDte>01122026</FechaEmisionDte>",
        "<MontoDte>119000</MontoDte>",
        "<Token>ABC123</Token>",
    ]:
        assert fragmento in cuerpo


@respx.mock
def test_firma_rechazada(cert):
    respx.post(f"{SERV}/CrSeed.jws").respond(
        text=soap("getSeedReturn", resp_sii("<ESTADO>00</ESTADO>", "<SEMILLA>1</SEMILLA>"))
    )
    respx.post(f"{SERV}/GetTokenFromSeed.jws").respond(
        text=soap("getTokenReturn", resp_sii("<ESTADO>21</ESTADO><GLOSA>Firma no valida</GLOSA>"))
    )
    with httpx.Client() as c:
        sii = SII(certificado=cert, ambiente="certificacion", cliente=c)
        with pytest.raises(SIIError, match="rechazó la firma"):
            sii.token()


def test_sin_certificado_explica_que_falta(monkeypatch):
    monkeypatch.delenv("SII_CERT_PATH", raising=False)
    with pytest.raises(SIIError, match="SII_CERT_PATH"):
        Certificado.desde_entorno()


def test_ambiente_invalido(cert):
    with pytest.raises(SIIError, match="SII_AMBIENTE"):
        SII(certificado=cert, ambiente="pruebas")
