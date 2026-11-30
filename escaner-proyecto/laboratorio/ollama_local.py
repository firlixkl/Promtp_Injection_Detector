"""Cliente mínimo de Ollama que SOLO habla con servicios locales.
El laboratorio no debe tener red hacia sistemas reales (Informes 3, 4 y 6).

Los nombres de los campos de la API (prompt_eval_count, eval_count, total_duration,
keep_alive, /api/show) son los que recuerdo de la documentación de Ollama: no se han
probado contra un Ollama real en este entorno. Verifícalos con tu versión.
"""
from __future__ import annotations

import json
from urllib import request
from urllib.parse import urlparse

LOCALES = {"localhost", "127.0.0.1", "::1"}


def validar_host(host: str) -> str:
    nombre = urlparse(host).hostname
    if nombre not in LOCALES:
        raise ValueError(f"El laboratorio solo habla con servicios locales; host rechazado: {host}")
    return host.rstrip("/")


def _post(host: str, ruta: str, cuerpo: dict, timeout: int) -> dict:
    host = validar_host(host)
    req = request.Request(f"{host}{ruta}", data=json.dumps(cuerpo).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (host validado como local)
        return json.loads(resp.read().decode("utf-8"))


def chat_completo(host: str, modelo: str, mensajes: list, temperatura: float = 0.0, seed: int = 0,
                  timeout: int = 180) -> dict:
    r = _post(host, "/api/chat", {"model": modelo, "messages": mensajes, "stream": False,
                                  "options": {"temperature": temperatura, "seed": seed}}, timeout)
    return {"contenido": r["message"]["content"], "tokens_prompt": r.get("prompt_eval_count"),
            "tokens_salida": r.get("eval_count"), "segundos": (r.get("total_duration") or 0) / 1e9}


def chat(host: str, modelo: str, mensajes: list, temperatura: float = 0.0, seed: int = 0,
         timeout: int = 180) -> str:
    return chat_completo(host, modelo, mensajes, temperatura, seed, timeout)["contenido"]


def descargar(host: str, modelo: str) -> None:
    """Pide a Ollama que saque el modelo de la memoria (con 12 GB de VRAM solo cabe uno a la vez)."""
    _post(host, "/api/generate", {"model": modelo, "keep_alive": 0, "stream": False}, 60)


def info(host: str, modelo: str) -> dict:
    """Detalles del modelo (familia, tamaño, cuantización) para el registro (Informe 4, sección 3)."""
    return _post(host, "/api/show", {"model": modelo}, 60).get("details", {})
