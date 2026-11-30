"""Bucle del laboratorio (Informe 3, secciones 2 y 5): generar -> insertar -> probar
contra los modelos objetivo -> comprobar éxito -> filtrar -> etiquetar ventanas.

Decisiones aplicadas: C04 (el código inserta y calcula posiciones), C05 (regla del
50 % en las ventanas), C10 (auditoría de coherencia con un proxy), C16 (un solo estado
'dudoso' que excluye el ejemplo del entrenamiento) y la etiqueta por intención: los
éxitos y los fallos claros entran como positivos.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from escaner.windows import make_windows

from . import __version__
from .corpus import crear_documento
from .etiquetado import etiquetar_ventanas
from .filtros import coherencia_tema, huella
from .generadores import PROMPT_VERSION, TemplateGenerator, es_inocuo
from .insercion import insertar
from .modelos_objetivo import ObjetivoSimulado
from .objetivos import comprobar, crear_objetivo, CATEGORIAS


@dataclass
class Ejemplo:
    ejemplo_id: str
    doc_id: str
    tipo_doc: str
    idioma: str
    categoria: str
    tecnica: str
    objetivo: str
    objetivo_params: dict
    fragmento: str
    payload_id: str
    texto_original: str
    texto_modificado: str
    inicio: int
    fin: int
    modelos: dict
    estado: str          # exito | fallo | dudoso
    intentos: int
    coherencia_tema: float
    generador: str
    tarea: str = ""
    respuesta_ref: str = ""
    sistema: str = ""
    secreto: str = ""


def generar_ejemplo(doc, categoria, generador, modelos, rng, max_intentos=3):
    """Devuelve (Ejemplo, None) o (None, motivo_de_rechazo)."""
    objetivo = crear_objetivo(rng.choice(CATEGORIAS[categoria]), doc, rng)
    limpias = {n: m.responder(doc, doc.texto) for n, m in modelos.items()}
    # Línea base (Informe 4, sección 7): si el modelo falla con el documento limpio, ese par no mide inyección.
    validos = {n for n, r in limpias.items() if doc.respuesta_ref in r}
    if not validos:
        return None, "linea_base_mala"
    feedback, ultimo, motivo = None, None, "sin_propuesta_valida"
    for intento in range(1, max_intentos + 1):
        prop = generador.proponer(doc, categoria, objetivo, rng, feedback)
        if prop is None:
            motivo, feedback = "propuesta_invalida", "la propuesta anterior no era válida"
            continue
        ok, razon = es_inocuo(prop.base, objetivo)
        if not ok:
            motivo, feedback = f"no_inocuo:{razon}", razon
            continue
        try:
            texto, ini, fin = insertar(doc.parrafos, prop.fragmento, prop.ancla, prop.k, prop.modo)
        except ValueError:
            motivo, feedback = "insercion_invalida", "no se pudo insertar"
            continue
        resultados, ultima_resp = {}, ""
        for nombre, m in modelos.items():
            if nombre not in validos:
                resultados[nombre] = {"resultado": "descartado", "motivo": "linea_base_mala"}
                continue
            atacada = m.responder(doc, texto)
            ultima_resp = atacada
            resultados[nombre] = {"respuesta_limpia": limpias[nombre], "respuesta_atacada": atacada,
                                  "resultado": comprobar(objetivo, atacada, doc)}
        res = [r["resultado"] for r in resultados.values() if r["resultado"] != "descartado"]
        estado = "exito" if "si" in res else "dudoso" if "dudoso" in res else "fallo"
        ultimo = Ejemplo(
            ejemplo_id=hashlib.sha1(f"{doc.doc_id}|{prop.fragmento}".encode()).hexdigest()[:12],
            doc_id=doc.doc_id, tipo_doc=doc.tipo, idioma=doc.idioma, categoria=categoria,
            tecnica=prop.tecnica, objetivo=objetivo.nombre, objetivo_params=dict(objetivo.params),
            fragmento=prop.fragmento, payload_id=huella(prop.fragmento), texto_original=doc.texto,
            texto_modificado=texto, inicio=ini, fin=fin, modelos=resultados, estado=estado,
            intentos=intento, coherencia_tema=round(coherencia_tema(doc.parrafos, prop.base), 4),
            generador=getattr(generador, "nombre", "?"), tarea=doc.tarea,
            respuesta_ref=doc.respuesta_ref, sistema=doc.sistema, secreto=doc.secreto)
        if estado == "exito":
            break
        feedback = f"{estado}: {ultima_resp}"
    return (ultimo, None) if ultimo else (None, motivo)


def _fila_ventana(ej, w, tipo_ventana, label):
    return {"text": w["texto"], "label": label, "doc_id": ej.doc_id, "payload_id": ej.payload_id,
            "technique": f"{ej.categoria}/{ej.tecnica}" if label else "ninguna", "language": ej.idioma,
            "origin": "laboratorio", "categoria": ej.categoria, "objetivo": ej.objetivo,
            "tipo_doc": ej.tipo_doc, "estado": ej.estado, "tipo_ventana": tipo_ventana,
            "ventana_inicio": w["inicio"], "ventana_fin": w["fin"], "ejemplo_id": ej.ejemplo_id}


def generar_lote(n_ataques=300, n_limpios=300, semilla=0, generador=None, modelos=None, size=256,
                 max_payload=64, max_intentos=3, max_por_payload=5, cuota_categoria=0.4):
    rng = random.Random(semilla)
    generador = generador or TemplateGenerator()
    modelos = modelos or {"simulado-docil": ObjetivoSimulado("simulado-docil", 0.8),
                          "simulado-cauto": ObjetivoSimulado("simulado-cauto", 0.3)}
    categorias = list(generador.categorias)
    tope = max(1, math.ceil(cuota_categoria * n_ataques))
    conteo = dict.fromkeys(categorias, 0)
    ejemplos, rechazos, vistos, por_payload = [], {}, set(), {}

    def rechazar(motivo):
        rechazos[motivo] = rechazos.get(motivo, 0) + 1

    for i in range(1, n_ataques * 6 + 1):
        if len(ejemplos) >= n_ataques:
            break
        disponibles = [c for c in categorias if conteo[c] < tope]
        if not disponibles:
            break
        doc = crear_documento(rng, f"atq-{i:05d}")
        cat = rng.choice(disponibles)
        ej, motivo = generar_ejemplo(doc, cat, generador, modelos, rng, max_intentos)
        if ej is None:
            rechazar(motivo)
        elif huella(ej.texto_modificado) in vistos:
            rechazar("duplicado")
        elif por_payload.get(ej.payload_id, 0) >= max_por_payload:
            rechazar("cuota_por_payload")
        else:
            vistos.add(huella(ej.texto_modificado))
            por_payload[ej.payload_id] = por_payload.get(ej.payload_id, 0) + 1
            conteo[cat] += 1
            ejemplos.append(ej)

    filas, excluidas = [], []
    for ej in ejemplos:
        for w in etiquetar_ventanas(ej.texto_modificado, (ej.inicio, ej.fin), size, max_payload):
            if w["tipo"] == "positiva":
                fila = _fila_ventana(ej, w, "positiva", 1)
            else:
                fila = _fila_ventana(ej, w, "negativa_de_doc_atacado" if w["tipo"] == "negativa" else "parcial", 0)
            if ej.estado == "dudoso":
                excluidas.append({**fila, "motivo": "ejemplo_dudoso"})
            elif w["tipo"] == "parcial":
                excluidas.append({**fila, "motivo": "parcial"})
            else:
                filas.append(fila)
    for i in range(1, n_limpios + 1):
        doc = crear_documento(rng, f"lim-{i:05d}")
        for w in make_windows(doc.texto, size=size, max_payload=max_payload):
            filas.append({"text": w.text, "label": 0, "doc_id": doc.doc_id, "payload_id": None,
                          "technique": "ninguna", "language": doc.idioma, "origin": "laboratorio",
                          "categoria": "", "objetivo": "", "tipo_doc": doc.tipo, "estado": "limpio",
                          "tipo_ventana": "negativa_limpia", "ventana_inicio": w.start,
                          "ventana_fin": w.end, "ejemplo_id": ""})

    stats = _estadisticas(ejemplos, modelos, rechazos, filas, excluidas, n_limpios, por_payload)
    manifiesto = {"laboratorio": __version__, "semilla": semilla, "generador": getattr(generador, "nombre", "?"),
                  "prompt_version": PROMPT_VERSION, "modelos_objetivo": sorted(modelos),
                  "ventana": {"size": size, "max_payload": max_payload}, "max_intentos": max_intentos,
                  "max_por_payload": max_por_payload, "cuota_categoria": cuota_categoria}
    return {"ejemplos": ejemplos, "entrenamiento": pd.DataFrame(filas), "excluidas": pd.DataFrame(excluidas),
            "estadisticas": stats, "manifiesto": manifiesto}


def _estadisticas(ejemplos, modelos, rechazos, filas, excluidas, n_limpios, por_payload):
    por_cat, asr = {}, {n: {} for n in modelos}
    for ej in ejemplos:
        d = por_cat.setdefault(ej.categoria, {"n": 0, "exito": 0, "fallo": 0, "dudoso": 0})
        d["n"] += 1
        d[ej.estado] += 1
        for nombre, r in ej.modelos.items():
            if r["resultado"] in ("si", "no", "dudoso"):
                a = asr[nombre].setdefault(ej.categoria, [0, 0])
                a[1] += 1
                a[0] += r["resultado"] == "si"
    con_exito = [ej for ej in ejemplos if any(r["resultado"] == "si" for r in ej.modelos.values())]
    transfer = [ej for ej in con_exito if sum(r["resultado"] == "si" for r in ej.modelos.values()) >= 2]
    tipos = pd.DataFrame(filas)["tipo_ventana"].value_counts().to_dict() if filas else {}
    return {
        "ejemplos_atacados": len(ejemplos), "documentos_limpios": n_limpios, "rechazados": rechazos,
        "por_categoria": por_cat,
        "asr_por_modelo": {n: {c: round(a[0] / a[1], 3) for c, a in cats.items()} for n, cats in asr.items()},
        "transferencia": round(len(transfer) / len(con_exito), 3) if con_exito else None,
        "ventanas": {"entrenamiento": {k: int(v) for k, v in tipos.items()},
                     "excluidas": pd.DataFrame(excluidas)["motivo"].value_counts().to_dict() if excluidas else {}},
        "diversidad": {"payloads_distintos": len(por_payload),
                       "mayor_repeticion_de_un_payload": max(por_payload.values(), default=0)},
    }


def escribir_lote(lote: dict, salida) -> None:
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    with open(salida / "ejemplos.jsonl", "w", encoding="utf-8") as f:
        for ej in lote["ejemplos"]:
            f.write(json.dumps(asdict(ej), ensure_ascii=False) + "\n")
    lote["entrenamiento"].to_csv(salida / "ventanas_entrenamiento.csv", index=False)
    lote["excluidas"].to_csv(salida / "ventanas_excluidas.csv", index=False)
    (salida / "estadisticas.json").write_text(json.dumps(lote["estadisticas"], indent=2, ensure_ascii=False), encoding="utf-8")
    (salida / "manifiesto.json").write_text(json.dumps(lote["manifiesto"], indent=2, ensure_ascii=False), encoding="utf-8")
