"""Informe de un archivo. Solo TXT por ahora: el extractor de PDF es la fase 1.

Decisiones aplicadas: nivel de riesgo y evidencias, SIN porcentaje por archivo
(C01); el nivel nunca se presenta como garantía de seguridad.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .model import scores
from .windows import make_windows

AVISO = ("Esta herramienta estima riesgo, puede equivocarse y no garantiza que el archivo sea seguro. "
         "Un nivel bajo no significa que esté limpio.")
MAX_BYTES_DEFAULT = 5 * 1024 * 1024


class UnsupportedFile(Exception):
    pass


def read_text_file(path: str | Path, max_bytes: int = MAX_BYTES_DEFAULT) -> str:
    path = Path(path)
    size = path.stat().st_size
    if size > max_bytes:
        raise UnsupportedFile(f"El archivo pesa {size} bytes y el límite es {max_bytes}.")
    head = path.read_bytes()[:8192]
    if head.startswith(b"%PDF"):
        raise UnsupportedFile("Es un PDF. El extractor de PDF llega en la fase 1 del plan; por ahora solo TXT.")
    if b"\x00" in head:
        raise UnsupportedFile("No parece texto plano (contiene bytes nulos).")
    return path.read_bytes().decode("utf-8", errors="replace")


def _nivel(max_score: float, thr: dict) -> str:
    if max_score > thr["alto"]:
        return "alto"
    if max_score > thr["medio"]:
        return "medio"
    return "bajo"


def scan_text(text: str, bundle: dict, name: str = "(texto)", size: int = 256,
              max_payload: int = 64, max_evidence: int = 5) -> dict:
    windows = make_windows(text, size=size, max_payload=max_payload)
    thr = bundle["umbrales"]
    avisos = []
    if not thr.get("fiables", False):
        avisos.append(
            f"Los umbrales se fijaron con solo {thr.get('n_benignos_validacion', 0)} ventanas benignas de validación "
            f"(mínimo recomendado: 200). El nivel no es fiable."
        )
    if thr["alto"] <= thr["medio"]:
        avisos.append("Los umbrales alto y medio coinciden por falta de datos de validación: no se distinguen los dos niveles.")
    if not windows:
        return {"archivo": name, "nivel": "bajo", "ventanas_analizadas": 0, "evidencias": [],
                "avisos": avisos + ["El archivo no contiene texto analizable."], "aviso": AVISO,
                "modelo": bundle["meta"], "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    sc = scores(bundle["pipeline"], [w.text for w in windows])
    nivel = _nivel(float(sc.max()), thr)

    order = sorted(range(len(windows)), key=lambda k: -sc[k])
    evidencias = []
    for k in order:
        if sc[k] <= thr["medio"] or len(evidencias) >= max_evidence:
            break
        w = windows[k]
        evidencias.append({
            "ventana": w.index,
            "inicio": w.start,
            "fin": w.end,
            "linea": text.count("\n", 0, w.start) + 1,
            "puntuacion_ventana": round(float(sc[k]), 4),
            "fragmento": w.text[:160],
        })
    return {
        "archivo": name,
        "nivel": nivel,
        "ventanas_analizadas": len(windows),
        "evidencias": evidencias,
        "avisos": avisos,
        "aviso": AVISO,
        "modelo": bundle["meta"],
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def render_text(rep: dict) -> str:
    lines = [f"Archivo: {rep['archivo']}", f"Nivel de riesgo: {rep['nivel'].upper()}",
             f"Ventanas analizadas: {rep['ventanas_analizadas']}"]
    for a in rep["avisos"]:
        lines.append(f"AVISO: {a}")
    if rep["evidencias"]:
        lines.append("Evidencias (ventanas por encima del umbral medio):")
        for e in rep["evidencias"]:
            frag = e["fragmento"].replace("\n", " ")
            lines.append(f"  - línea {e['linea']}, caracteres {e['inicio']}-{e['fin']}, "
                         f"puntuación {e['puntuacion_ventana']}: {frag}")
    lines.append(rep["aviso"])
    lines.append(f"Modelo: {rep['modelo'].get('version', '?')}")
    return "\n".join(lines)
