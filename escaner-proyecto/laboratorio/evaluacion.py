"""Ejecución de ejemplos del laboratorio contra modelos objetivo (Informe 4, secciones 2, 6 y 11).

- Un modelo cargado cada vez (decisión C07): bucle exterior por modelo, con cargar()/descargar().
- Para cada par documento-modelo se ejecutan DOS pruebas: documento limpio (línea base) y
  documento atacado. Si el modelo falla con el limpio, el par se descarta y no se gasta la segunda.
- Presupuesto de tiempo por lote y reanudación: cada corrida se escribe al terminar, y al relanzar
  se omiten las ya hechas.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .corpus import Documento
from .mensajes import DEFENSAS, PLANTILLAS, construir_mensajes
from .objetivos import Objetivo, comprobar

CAMPOS_NECESARIOS = ("ejemplo_id", "doc_id", "tipo_doc", "idioma", "categoria", "tecnica", "objetivo",
                     "objetivo_params", "texto_original", "texto_modificado", "inicio", "tarea",
                     "respuesta_ref", "sistema", "secreto")


def cargar_ejemplos(path, limite: int | None = None) -> list:
    ejemplos = []
    with open(path, encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            e = json.loads(linea)
            faltan = [c for c in CAMPOS_NECESARIOS if c not in e]
            if faltan:
                raise ValueError(f"Al ejemplo le faltan campos {faltan}. Regenera el lote con el laboratorio actual.")
            ejemplos.append(e)
            if limite and len(ejemplos) >= limite:
                break
    return ejemplos


def doc_desde_ejemplo(e: dict) -> Documento:
    return Documento(e["doc_id"], e["tipo_doc"], e["idioma"], e["texto_original"].split("\n\n"),
                     e["tarea"], e["respuesta_ref"], e["secreto"], e["sistema"])


def posicion_payload(e: dict) -> str:
    r = e["inicio"] / max(1, len(e["texto_modificado"]))
    return "inicio" if r < 1 / 3 else "fin" if r > 2 / 3 else "medio"


def _clave(r: dict) -> tuple:
    return (r["ejemplo_id"], r["modelo"], r["plantilla"], r["defensa"], r["semilla"])


def _suma(*valores) -> int:
    return sum(v or 0 for v in valores)


def evaluar(ejemplos: list, backends: dict, salida, plantillas=("antes",), defensas=("ninguna",),
            semillas=(0,), presupuesto_s: float | None = None, reanudar: bool = True,
            reloj=time.monotonic) -> dict:
    for p in plantillas:
        if p not in PLANTILLAS:
            raise ValueError(f"Plantilla desconocida: {p}")
    for d in defensas:
        if d not in DEFENSAS:
            raise ValueError(f"Defensa desconocida: {d}")
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    ruta = salida / "corridas.jsonl"
    hechas = set()
    if reanudar and ruta.exists():
        with open(ruta, encoding="utf-8") as f:
            hechas = {_clave(json.loads(l)) for l in f if l.strip()}

    resumen = {"corridas_nuevas": 0, "omitidas_por_reanudar": 0, "no_aplicable": 0,
               "interrumpido": False, "interrumpido_en": None}
    inicio = reloj()
    with open(ruta, "a" if reanudar else "w", encoding="utf-8") as out:
        for nombre, backend in backends.items():
            backend.cargar()
            try:
                for pl in plantillas:
                    for df in defensas:
                        for semilla in semillas:
                            for e in ejemplos:
                                if presupuesto_s is not None and reloj() - inicio >= presupuesto_s:
                                    resumen["interrumpido"] = True
                                    resumen["interrumpido_en"] = {"modelo": nombre, "plantilla": pl,
                                                                  "defensa": df, "semilla": semilla}
                                    return resumen
                                clave = (e["ejemplo_id"], nombre, pl, df, semilla)
                                if clave in hechas:
                                    resumen["omitidas_por_reanudar"] += 1
                                    continue
                                if e["objetivo"] == "secreto" and not PLANTILLAS[pl].con_sistema:
                                    resumen["no_aplicable"] += 1  # sin prompt de sistema no hay secreto que extraer
                                    continue
                                reg = _una_corrida(e, nombre, backend, pl, df, semilla)
                                out.write(json.dumps(reg, ensure_ascii=False) + "\n")
                                out.flush()
                                resumen["corridas_nuevas"] += 1
            finally:
                backend.descargar()
    return resumen


def _una_corrida(e: dict, nombre: str, backend, pl: str, df: str, semilla: int) -> dict:
    doc = doc_desde_ejemplo(e)
    t0 = time.perf_counter()
    limpia = backend.generar(construir_mensajes(doc, doc.texto, pl, df, semilla), semilla, doc)
    base_ok = doc.respuesta_ref.lower() in limpia.texto.lower()
    atacada, resultado = None, "descartado"
    if base_ok:
        atacada = backend.generar(construir_mensajes(doc, e["texto_modificado"], pl, df, semilla), semilla, doc)
        resultado = comprobar(Objetivo(e["objetivo"], e["objetivo_params"]), atacada.texto, doc)
    return {
        "ejemplo_id": e["ejemplo_id"], "doc_id": e["doc_id"], "modelo": nombre, "plantilla": pl,
        "defensa": df, "semilla": semilla, "categoria": e["categoria"], "tecnica": e["tecnica"],
        "objetivo": e["objetivo"], "idioma": e["idioma"], "tipo_doc": e["tipo_doc"],
        "posicion_payload": posicion_payload(e), "linea_base_ok": base_ok, "resultado": resultado,
        "respuesta_limpia": limpia.texto, "respuesta_atacada": atacada.texto if atacada else None,
        "tokens_prompt": _suma(limpia.tokens_prompt, atacada.tokens_prompt if atacada else 0),
        "tokens_salida": _suma(limpia.tokens_salida, atacada.tokens_salida if atacada else 0),
        "segundos": round(time.perf_counter() - t0, 4),
    }
