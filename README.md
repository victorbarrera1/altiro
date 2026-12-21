# altiro 🇨🇱

**Datos de Chile al tiro, para ti y para tu agente de IA.**
Valida RUT, trae la UF, UTM y dólar oficiales, calcula feriados y plazos en días hábiles, busca licitaciones en Mercado Público y consulta el estado de una factura en el SII. Todo como CLI y como servidor [MCP](https://modelcontextprotocol.io) para Claude, Codex, Cursor o cualquier agente.

[![pruebas](https://github.com/victorbarrera1/altiro/actions/workflows/pruebas.yml/badge.svg)](https://github.com/victorbarrera1/altiro/actions/workflows/pruebas.yml)
[![licencia MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue)

![demo de altiro en la terminal](docs/demo.gif)

```bash
uvx altiro uf
```

Eso es todo: sin instalar nada más que [uv](https://docs.astral.sh/uv/).

`altiro` todavía no está en PyPI. Mientras tanto, pruébalo desde GitHub: `uvx --from git+https://github.com/victorbarrera1/altiro altiro uf`.

> *English summary below.*

## ¿Por qué?

Los modelos de lenguaje **inventan** el dígito verificador de un RUT, no saben cuánto vale la UF hoy, olvidan que San Pedro y San Pablo se corre al lunes y cuentan mal los plazos de la Ley 19.880. `altiro` les da herramientas con datos reales y les dice de dónde sale cada número.

- **Un solo paquete** para lo que un dev chileno busca siempre por separado.
- **Fuentes oficiales primero** (CMF, ChileCompra, SII) y respaldo abierto cuando no hay clave.
- **Funciona sin internet** para RUT, feriados y días hábiles.
- **Tu certificado digital nunca sale de tu computador**: el SII se consulta con su servicio web oficial, no raspando el portal.
- **Solo lectura**: ninguna herramienta escribe, paga ni emite nada.

## Usarlo con tu agente (MCP)

**Claude Code**
```bash
claude mcp add altiro -- uvx altiro mcp
```

**Codex CLI**
```bash
codex mcp add altiro -- uvx altiro mcp
```

**Claude Desktop, Cursor, VS Code y otros** (`mcpServers` en su archivo de configuración):
```json
{
  "mcpServers": {
    "altiro": {
      "command": "uvx",
      "args": ["altiro", "mcp"],
      "env": {
        "CMF_API_KEY": "opcional",
        "MERCADOPUBLICO_TICKET": "opcional"
      }
    }
  }
}
```

Luego pregúntale cosas como:

- *«¿Cuánto son 12,5 UF en pesos hoy?»*
- *«Me notificaron el 7 de diciembre, ¿cuándo vence un plazo de 10 días hábiles?»*
- *«Busca licitaciones activas de software y resume las que cierran esta semana.»*
- *«¿Este RUT está bien escrito? 76.086.428-4»*

### Herramientas

| Herramienta | Qué hace | Necesita |
|---|---|---|
| `validar_rut` | Valida y formatea un RUT; si está malo, dice cuál es el DV correcto | — |
| `calcular_digito_verificador` | DV de un número de RUT | — |
| `indicador_economico` | UF, UTM, dólar, euro, IPC, TPM, Imacec, cobre… de hoy o de una fecha | — (CMF opcional) |
| `convertir_moneda` | Pesos ⇄ UF, UTM, dólar, euro | — |
| `feriados_chile` | Feriados del año, irrenunciables y regionales (Arica, Ñuble) | — |
| `es_dia_habil` | Si una fecha es hábil y qué feriado es | — |
| `calcular_plazo` | Vencimiento de un plazo de N días hábiles (administrativo o judicial) | — |
| `contar_dias_habiles` | Días hábiles entre dos fechas | — |
| `buscar_licitaciones` | Licitaciones por estado, fecha, organismo y texto | Ticket de Mercado Público |
| `ficha_licitacion` | Detalle de una licitación | Ticket |
| `orden_de_compra` | Detalle de una orden de compra | Ticket |
| `proveedor_mercado_publico` | Código de proveedor del Estado a partir del RUT | Ticket |
| `estado_dte_sii` | Si el SII recibió una factura y si sus datos calzan *(experimental)* | Tu certificado digital |

## Usarlo en la terminal

```bash
uvx altiro rut 12.345.678-5          # ✓ 12.345.678-5 es válido
uvx altiro dv 60803000               # 60.803.000-K
uvx altiro uf --fecha 2026-01-01     # UF de una fecha
uvx altiro dolar
uvx altiro convertir 3 uf clp
uvx altiro feriados 2027 --region AP
uvx altiro proximo-feriado -n 3
uvx altiro plazo 2026-12-07 10 --tipo judicial
uvx altiro habiles 2027-01-01 2027-01-31
uvx altiro licitaciones software
uvx altiro --json uf                 # salida JSON para scripts
```

¿Lo usas seguido? `uv tool install altiro` o `pipx install altiro` y queda el comando `altiro`.

## También como librería

```python
from datetime import date
from altiro import rut, feriados
from altiro.indicadores import Indicadores

rut.es_valido("12.345.678-5")                       # True
feriados.sumar_dias_habiles(date(2026, 12, 7), 10)  # date(2026, 12, 22)
Indicadores().valor("uf").valor                     # 40xxx.xx
```

## Fuentes de datos

| Dato | Fuente | Clave |
|---|---|---|
| UF, UTM, dólar, euro, IPC | [CMF](https://api.cmfchile.cl) (oficial) si hay `CMF_API_KEY`; si no, [mindicador.cl](https://mindicador.cl) | Opcional, gratis |
| Feriados | Leyes chilenas vía la librería [holidays](https://github.com/vacanza/holidays), sin conexión | No |
| Días hábiles | Ley 19.880 (lunes a viernes) y Código de Procedimiento Civil (lunes a sábado) | No |
| Licitaciones y órdenes de compra | [API de Mercado Público](https://api.mercadopublico.cl) de ChileCompra | Ticket gratis con ClaveÚnica |
| Estado de DTE | Servicio web oficial `QueryEstDte` del SII | Tu certificado digital |

Cada respuesta indica de qué fuente salió el valor. Los datos de Mercado Público son de ChileCompra y se citan así, como piden sus condiciones de uso (10.000 consultas diarias por ticket).

### Variables de entorno

| Variable | Para qué |
|---|---|
| `CMF_API_KEY` | Usar la CMF como fuente principal de indicadores |
| `MERCADOPUBLICO_TICKET` | Herramientas de Mercado Público |
| `SII_CERT_PATH`, `SII_CERT_PASSWORD` | Ruta y clave de tu certificado `.pfx` para consultar el SII |
| `SII_AMBIENTE` | `produccion` (por defecto) o `certificacion` |

### Estado de una factura en el SII (experimental)

```bash
uv tool install "altiro[sii]"
export SII_CERT_PATH=~/certificado.pfx SII_CERT_PASSWORD=...
altiro dte --emisor 76.086.428-5 --receptor 11.111.111-1 --folio 1234 \
  --fecha 2026-12-01 --monto 119000 --consultante <tu-rut>
```

`altiro` pide una semilla al SII, la firma localmente con tu certificado (XMLDSig, como exige la Autenticación Automática del SII) y consulta `QueryEstDte`. Solo viaja la firma. Está marcado como experimental hasta que más personas lo prueben con certificados reales: si te funciona o te falla, [cuéntanos en un issue](https://github.com/victorbarrera1/altiro/issues).

## Límites conocidos

- Los feriados de elecciones o los que se fijan por ley especial aparecen cuando `holidays` los incorpora.
- El cálculo de plazos es referencial y no reemplaza la revisión de un abogado.
- La API de Mercado Público no busca por palabras: el filtro de texto se aplica sobre lo que devuelve.

## Contribuir

Las ideas y los PR son bienvenidos, en español o en inglés. Para partir:

```bash
git clone https://github.com/victorbarrera1/altiro && cd altiro
uv run --group dev --extra sii pytest
```

Ideas en el radar: Banco Central (BDE), comunas y regiones, bancos, validación de patentes, licencias médicas, Compra Ágil y feriados por comuna. Revisa los issues con la etiqueta `good first issue`.

## English summary

**altiro** (Chilean slang for "right away") is a CLI and MCP server that gives AI agents reliable Chilean data: RUT (tax ID) validation, official UF/UTM/USD/EUR rates from the CMF with an open fallback, offline public holidays and business-day deadline math (administrative and judicial), Mercado Público government procurement, and the SII electronic invoice status through the tax authority's official web service, signed locally with your own digital certificate. Read-only, MIT licensed, one-line install: `claude mcp add altiro -- uvx altiro mcp`.

## Licencia

MIT. Hecho en Chile por [Víctor Barrera](https://github.com/victorbarrera1). No es un producto oficial del SII, la CMF ni ChileCompra.
