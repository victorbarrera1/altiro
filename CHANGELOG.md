# Cambios

Este archivo sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa [versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

## [0.1.0] - 2026-12-15

### Novedades

- RUT: validar, formatear y calcular el dígito verificador, sin internet.
- Feriados de Chile (móviles, regionales e irrenunciables), días hábiles y plazos de la Ley 19.880.
- Indicadores UF, UTM, dólar y otros desde la CMF, con respaldo en mindicador.cl y caché.
- Mercado Público: licitaciones, órdenes de compra y proveedores con la API de ChileCompra.
- SII: estado de un DTE con el servicio oficial QueryEstDte (experimental); el certificado no sale del computador.
- CLI `altiro` con salida en texto y JSON.
- Servidor MCP de solo lectura con 13 herramientas (`altiro mcp`).
- CI con pruebas y lint en Python 3.10 a 3.13 sobre Linux, Windows y macOS.

[Sin publicar]: https://github.com/victorbarrera1/altiro/compare/v0.1.0...develop
[0.1.0]: https://github.com/victorbarrera1/altiro/releases/tag/v0.1.0
