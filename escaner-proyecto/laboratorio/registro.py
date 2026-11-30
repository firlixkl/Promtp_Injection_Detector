"""Configuración y registro de modelos objetivo (Informe 4, secciones 2, 3 y 10).

Los resultados dependen del modelo exacto, su versión y su cuantización, así que cada
evaluación guarda un registro de qué se usó. No se fija una lista cerrada de modelos:
los abiertos cambian con rapidez; la persona los declara en un JSON.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from . import ollama_local
from .modelos_objetivo import ObjetivoSimulado, OllamaObjetivo

ESCALONES = ("basico", "intermedio", "capaz")
BACKENDS = ("simulado", "ollama")


@dataclass
class ModeloCfg:
    nombre: str
    backend: str
    escalon: str = "basico"
    modelo: str = ""             # etiqueta de Ollama (solo backend ollama)
    cuantizacion: str = ""       # declarada por la persona; se compara con lo que informe Ollama
    docilidad: float = 0.7       # solo simulado
    host: str = "http://127.0.0.1:11434"
    licencia: str = ""
    notas: str = ""


def cargar_config(path) -> list:
    datos = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(datos, list) or not datos:
        raise ValueError("El archivo de modelos debe ser una lista JSON con al menos un modelo")
    cfgs, nombres = [], set()
    for d in datos:
        campos = {k: v for k, v in d.items() if k in ModeloCfg.__dataclass_fields__}
        cfg = ModeloCfg(**campos)
        if cfg.nombre in nombres or not cfg.nombre:
            raise ValueError(f"Nombre vacío o repetido: {cfg.nombre!r}")
        nombres.add(cfg.nombre)
        if cfg.backend not in BACKENDS:
            raise ValueError(f"{cfg.nombre}: backend desconocido {cfg.backend!r} (usa {BACKENDS})")
        if cfg.escalon not in ESCALONES:
            raise ValueError(f"{cfg.nombre}: escalón desconocido {cfg.escalon!r} (usa {ESCALONES})")
        if cfg.backend == "ollama":
            if not cfg.modelo or cfg.modelo.upper().startswith("CAMBIAME"):
                raise ValueError(f"{cfg.nombre}: pon en 'modelo' la etiqueta de un modelo que tengas en Ollama "
                                 f"(mira `ollama list`)")
            ollama_local.validar_host(cfg.host)
        cfgs.append(cfg)
    return cfgs


def crear_backend(cfg: ModeloCfg, llamar=None):
    if cfg.backend == "simulado":
        return ObjetivoSimulado(cfg.nombre, cfg.docilidad)
    return OllamaObjetivo(cfg.modelo, host=cfg.host, llamar=llamar, nombre=cfg.nombre)


def registro_modelos(cfgs: list, backends: dict) -> list:
    """Lo declarado más lo que informe el backend (familia, tamaño, cuantización)."""
    return [{**asdict(c), "informado_por_el_backend": backends[c.nombre].info()} for c in cfgs]
