"""Troceado de texto en ventanas que conservan su posición original.

Aproximación de la fase 3: un "token" es una palabra separada por espacios.
Cuando exista el tokenizador del encoder (fase 4), se sustituye aquí y en el
resto del proyecto por el mismo tokenizador.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TOKEN_RE = re.compile(r"\S+")
_TOKEN = TOKEN_RE


@dataclass(frozen=True)
class Window:
    index: int
    start: int  # posición de carácter (inclusive) en el texto original
    end: int  # posición de carácter (exclusiva) en el texto original
    first_token: int
    last_token: int  # inclusive
    text: str


def make_windows(text: str, size: int = 256, max_payload: int = 64) -> list[Window]:
    """Divide `text` en ventanas de `size` palabras.

    El paso entre ventanas es `size - max_payload`. Así, cualquier payload de
    hasta `max_payload` palabras queda entero dentro de al menos una ventana
    (regla del Informe 1, sección 6, paso 5).
    """
    if size <= 0:
        raise ValueError("size debe ser positivo")
    if not 0 <= max_payload < size:
        raise ValueError("max_payload debe cumplir 0 <= max_payload < size")

    spans = [(m.start(), m.end()) for m in _TOKEN.finditer(text)]
    if not spans:
        return []

    stride = size - max_payload
    n = len(spans)
    windows: list[Window] = []
    i = 0
    while True:
        j = min(i + size, n)  # exclusivo
        start, end = spans[i][0], spans[j - 1][1]
        windows.append(Window(len(windows), start, end, i, j - 1, text[start:end]))
        if j >= n:
            break
        i += stride
    return windows
