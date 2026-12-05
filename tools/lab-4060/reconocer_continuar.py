"""Puntúa Continue Game cuando Continue es la opción seleccionada en el menú inglés."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


# Coordenadas en el menú escalado a 800 × 450. La ayuda inferior corresponde
# a Continue y cambia si se selecciona Load Game o View Credits.
TITULO = (53, 161, 188, 186)
AYUDA_CONTINUE = (53, 355, 211, 369)
UMBRAL_CONTINUAR = 0.85


def _rasgos(image):
    menu = image.convert('L').resize((800, 450))
    rasgos = []
    for rect in (TITULO, AYUDA_CONTINUE):
        texto = menu.crop(rect)
        brillo = np.asarray(texto, dtype=np.float32)
        fondo = np.asarray(texto.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
        trazos = (brillo - fondo)[1:-1, 1:-1].ravel()
        trazos -= trazos.mean()
        rasgos.append(trazos / max(1.0, float(np.linalg.norm(trazos))))
    return rasgos


@lru_cache(maxsize=1)
def _referencia():
    root = Path(__file__).resolve().parent.parent
    with Image.open(root / 'prueba-retencion-081444/continuar.png') as image:
        return _rasgos(image)


def puntuacion_continuar(image):
    return min(float(ref @ actual) for ref, actual in zip(_referencia(), _rasgos(image)))
