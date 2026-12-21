# Cómo contribuir

¡Gracias por querer ayudar! Esta guía explica cómo está organizado el repositorio.

## Preparar el entorno

Necesitas Python 3.10 o más nuevo y [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/victorbarrera1/altiro.git
cd altiro
uv sync
uv run pytest
uv run ruff check .
```

## Ramas (git flow)

- `main`: lo publicado. Cada versión tiene su tag `vX.Y.Z`.
- `develop`: la próxima versión. Los PR van contra esta rama.
- `feature/<tema>`: una rama por cambio, creada desde `develop`.
- `release/X.Y.Z`: prepara una versión (número y CHANGELOG); se une a `main` y de vuelta a `develop`.
- `hotfix/X.Y.Z`: corrige algo urgente desde `main`.

Las ramas se unen con `git merge --no-ff` para que el historial muestre cada funcionalidad completa.

## Commits

Formato `tipo(ámbito): descripción`, en español (`feat`, `fix`, `docs`, `test`, `chore`, `refactor`).
Un commit trata un solo tema: si el mensaje necesita «y» para describir dos cosas, son dos commits.

## Datos

Las pruebas usan RUT y respuestas simuladas. No subas certificados, claves de la CMF ni tickets de Mercado Público.
