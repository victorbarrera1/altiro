"""Genera docs/demo.gif ejecutando comandos reales de altiro.

Uso:  uv run --with pillow python scripts/demo_gif.py [comando ...]

Cada comando se ejecuta de verdad y su salida se dibuja en una terminal
animada. Sin argumentos usa la lista DEMO de abajo.
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEMO = [
    "altiro rut 12.345.678-4",
    "altiro uf",
    "altiro convertir 3 uf clp",
    "altiro proximo-feriado -n 2",
    "altiro plazo 2026-12-07 10 --tipo judicial",
]

ANCHO, ALTO = 980, 460
MARGEN, LINEA, TAM = 22, 24, 17
FONDO, TEXTO, PROMPT, GRIS = (24, 26, 33), (230, 232, 238), (126, 211, 133), (150, 156, 170)
ROJO, VERDE = (240, 113, 120), (126, 211, 133)
FUENTES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]


def fuente() -> ImageFont.FreeTypeFont:
    for ruta in FUENTES:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, TAM)
    return ImageFont.load_default()


def ejecutar(comando: str) -> list[str]:
    args = shlex.split(comando)
    if args[0] == "altiro":
        args = [sys.executable, "-m", "altiro", *args[1:]]
    r = subprocess.run(args, capture_output=True, text=True, env={"COLUMNS": "100", **_env()})
    return (r.stdout + r.stderr).rstrip("\n").splitlines()


def _env() -> dict:
    import os

    return {k: v for k, v in os.environ.items() if k != "COLUMNS"}


def color(linea: str):
    if linea.startswith("✗"):
        return ROJO
    if linea.startswith("✓"):
        return VERDE
    return TEXTO


def cuadro(lineas: list[tuple[str, tuple]], fnt, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (ANCHO, ALTO), FONDO)
    d = ImageDraw.Draw(img)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse((MARGEN + i * 22, 12, MARGEN + i * 22 + 12, 24), fill=c)
    visibles = lineas[-((ALTO - 50) // LINEA) :]
    y = 44
    for texto, col in visibles:
        if texto.startswith("$ "):
            d.text((MARGEN, y), "$", font=fnt, fill=PROMPT)
            d.text((MARGEN + 20, y), texto[2:], font=fnt, fill=TEXTO)
        else:
            d.text((MARGEN, y), texto, font=fnt, fill=col)
        y += LINEA
    if cursor and visibles:
        ultimo = visibles[-1][0]
        x = MARGEN + (fnt.getlength(ultimo[2:]) + 20 if ultimo.startswith("$ ") else 0)
        d.rectangle((x + 2, y - LINEA + 3, x + 11, y - 3), fill=GRIS)
    return img


def main(comandos: list[str]) -> None:
    fnt = fuente()
    cuadros: list[Image.Image] = []
    tiempos: list[int] = []
    pantalla: list[tuple[str, tuple]] = []

    def agregar(cursor: bool, ms: int):
        cuadros.append(cuadro(pantalla, fnt, cursor))
        tiempos.append(ms)

    for comando in comandos:
        salida = ejecutar(comando)
        mostrado = "uvx " + comando
        pantalla.append(("$ ", TEXTO))
        agregar(True, 500)
        for i in range(2, len(mostrado) + 1, 2):
            pantalla[-1] = ("$ " + mostrado[:i], TEXTO)
            agregar(True, 45)
        pantalla[-1] = ("$ " + mostrado, TEXTO)
        agregar(True, 350)
        pantalla.extend((s, color(s)) for s in salida)
        pantalla.append(("", TEXTO))
        agregar(False, 1900)
    pantalla.append(("$ ", TEXTO))
    agregar(True, 2500)

    destino = Path(__file__).resolve().parent.parent / "docs" / "demo.gif"
    destino.parent.mkdir(exist_ok=True)
    paleta = [c.quantize(colors=32, method=Image.Quantize.MEDIANCUT) for c in cuadros]
    paleta[0].save(
        destino, save_all=True, append_images=paleta[1:], duration=tiempos, loop=0, optimize=True
    )
    print(f"{destino} ({destino.stat().st_size // 1024} KB, {len(cuadros)} cuadros)")


if __name__ == "__main__":
    main(sys.argv[1:] or DEMO)
