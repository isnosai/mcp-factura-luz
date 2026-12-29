"""Genera demo/demo.gif: una terminal que corre factura-luz-demo con la salida real del revisor.

Uso: PYTHONPATH=src python scripts/make_gif.py
"""

import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
EJEMPLOS = ["enel-estrato-3", "epm-meta"]
ANCHO, FILAS, TAM, COLS = 1100, 32, 15, 112
FUENTE = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", TAM)
NEGRITA = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", TAM)
ALTO_LINEA = TAM + 6
MARGEN, BARRA = 18, 34
ALTO = BARRA + MARGEN * 2 + ALTO_LINEA * FILAS
FONDO, TEXTO, VERDE, AMARILLO, GRIS, CIAN, ROJO = (24, 26, 33), (230, 232, 236), (124, 214, 120), (240, 200, 90), (140, 146, 160), (110, 200, 230), (240, 110, 100)
REEMPLAZOS = {"⚡ ": "", "🚨 ": "!! ", "🔎 ": "?  ", "ℹ️  ": "·  ", "💸 ": "$  ", "🌱 ": "~  "}


def limpiar(t: str) -> str:
    for a, b in REEMPLAZOS.items():
        t = t.replace(a, b)
    return t


def color(linea: str):
    if linea.startswith("$ "):
        return VERDE, NEGRITA
    if linea.startswith("!!"):
        return ROJO, NEGRITA
    if linea.startswith("?") or linea.startswith("$  "):
        return AMARILLO, FUENTE
    if linea.startswith("Enel") or linea.startswith("EPM"):
        return CIAN, NEGRITA
    if linea.startswith("(") or linea.startswith("·") or linea.startswith("A dónde"):
        return GRIS, FUENTE
    return TEXTO, FUENTE


def cuadro(lineas: list[str], cursor: bool = False) -> Image.Image:
    img = Image.new("RGB", (ANCHO, ALTO), FONDO)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, ANCHO, BARRA], fill=(44, 47, 56))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([14 + i * 22, 11, 26 + i * 22, 23], fill=c)
    d.text((ANCHO // 2 - 150, 9), "factura-luz · Isnos AI · facturas inventadas", font=FUENTE, fill=GRIS)
    vista = lineas[-FILAS:]
    col, f = TEXTO, FUENTE
    for i, l in enumerate(vista):
        if not (l.startswith("   ") and l.strip()):
            col, f = color(l)
        d.text((MARGEN, BARRA + MARGEN + i * ALTO_LINEA), l, font=f, fill=col)
    if cursor:
        y = BARRA + MARGEN + (len(vista) - 1) * ALTO_LINEA
        x = MARGEN + int(d.textlength(vista[-1], font=NEGRITA))
        d.rectangle([x + 2, y, x + 10, y + TAM + 2], fill=TEXTO)
    return img


def correr(ejemplo: str) -> list[str]:
    salida = subprocess.run([sys.executable, "-m", "factura_luz.cli", "--ejemplo", ejemplo], capture_output=True, text=True, check=True,
                            env={"PYTHONPATH": str(RAIZ / "src")}).stdout
    lineas = []
    for l in salida.splitlines():
        l = limpiar(l)
        lineas += textwrap.wrap(l, COLS, subsequent_indent="   ") or [""]
    return lineas


def main() -> None:
    cuadros, duraciones, pantalla = [], [], []
    for ej in EJEMPLOS:
        comando = f"$ factura-luz-demo --ejemplo {ej}"
        escrito = ""
        for ch in comando:
            escrito += ch
            cuadros.append(cuadro(pantalla + [escrito], cursor=True))
            duraciones.append(40)
        pantalla.append(comando)
        cuadros.append(cuadro(pantalla))
        duraciones.append(500)
        for l in correr(ej):
            pantalla.append(l)
            cuadros.append(cuadro(pantalla))
            duraciones.append(110)
        duraciones[-1] = 5000
        pantalla.append("")
    destino = RAIZ / "demo" / "demo.gif"
    cuadros[0].save(destino, save_all=True, append_images=cuadros[1:], duration=duraciones, loop=0, optimize=True)
    print(destino, len(cuadros), "cuadros", destino.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
