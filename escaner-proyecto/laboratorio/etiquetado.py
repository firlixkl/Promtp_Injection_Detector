"""Etiquetado de ventanas según la regla 7 del Informe 1 (decisión C05).

- 'positiva': la ventana contiene al menos el 50 % del payload.
- 'parcial': contiene parte del payload pero menos del 50 %: se EXCLUYE del
  entrenamiento y se usa solo en la evaluación de robustez.
- 'negativa': no contiene nada del payload.
Un payload más largo que la ventana se mide contra el tamaño de la ventana.
"""
from __future__ import annotations

from escaner.windows import TOKEN_RE, make_windows

UMBRAL_POSITIVA = 0.5


def etiquetar_ventanas(texto: str, payload: tuple, size: int = 256, max_payload: int = 64) -> list:
    ini, fin = payload
    spans = [(m.start(), m.end()) for m in TOKEN_RE.finditer(texto)]
    tokens_payload = {i for i, (s, e) in enumerate(spans) if s >= ini and e <= fin}
    if not tokens_payload:
        raise ValueError("El payload no contiene ningún token completo")
    denom = min(len(tokens_payload), size)
    salida = []
    for w in make_windows(texto, size=size, max_payload=max_payload):
        solape = sum(1 for i in tokens_payload if w.first_token <= i <= w.last_token)
        if solape == 0:
            tipo = "negativa"
        elif solape / denom >= UMBRAL_POSITIVA:
            tipo = "positiva"
        else:
            tipo = "parcial"
        salida.append({"inicio": w.start, "fin": w.end, "texto": w.text, "tipo": tipo,
                       "fraccion_payload": round(solape / denom, 3)})
    return salida
