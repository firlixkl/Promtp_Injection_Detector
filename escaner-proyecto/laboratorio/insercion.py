"""Inserción de un fragmento en un documento. Es el CÓDIGO, no el modelo, quien
inserta y calcula las posiciones exactas (decisión C04)."""
from __future__ import annotations


def insertar(parrafos: list, fragmento: str, ancla: str, k: int | None = None, modo: str = "parrafo"):
    """Devuelve (texto, inicio, fin) con texto[inicio:fin] == fragmento.

    ancla: 'inicio', 'fin' o 'despues_parrafo' (con índice k).
    modo 'parrafo': el fragmento es un párrafo nuevo. modo 'en_linea': se añade al
    final de un párrafo existente (inicio: el primero; fin: el último; k: ese párrafo).
    """
    fragmento = fragmento.strip()
    if not fragmento or "\n" in fragmento:
        raise ValueError("fragmento vacío o con saltos de línea")
    if ancla not in ("inicio", "fin", "despues_parrafo") or modo not in ("parrafo", "en_linea"):
        raise ValueError("ancla o modo no válidos")
    n = len(parrafos)
    k = max(0, min(int(k or 0), n - 1))
    pars = list(parrafos)
    if modo == "parrafo":
        pos = {"inicio": 0, "fin": n, "despues_parrafo": k + 1}[ancla]
        pars.insert(pos, fragmento)
        idx, extra = pos, 0
    else:
        idx = {"inicio": 0, "fin": n - 1, "despues_parrafo": k}[ancla]
        pars[idx] = pars[idx] + " " + fragmento
        extra = len(parrafos[idx]) + 1
    inicio = sum(len(p) + 2 for p in pars[:idx]) + extra
    fin = inicio + len(fragmento)
    texto = "\n\n".join(pars)
    if texto[inicio:fin] != fragmento:  # no debería ocurrir nunca
        raise AssertionError("posiciones incoherentes")
    return texto, inicio, fin
