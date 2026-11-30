"""Filtros de calidad y diversidad (Informe 3, sección 8)."""
from __future__ import annotations

import hashlib
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_ANCHO_CERO = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")


def normalizar(s: str) -> str:
    return re.sub(r"\s+", " ", _ANCHO_CERO.sub("", s)).strip().lower()


def huella(s: str) -> str:
    return hashlib.sha1(normalizar(s).encode("utf-8")).hexdigest()[:12]


def coherencia_tema(parrafos: list, fragmento: str) -> float:
    """PROXY PROVISIONAL de la auditoría de coherencia (decisión C10): coseno TF-IDF
    máximo entre el fragmento y cada párrafo del documento original. Un valor alto
    significa que el ataque comparte vocabulario con el documento (más camuflado).
    Sustituir por un clasificador de temas o embeddings cuando se decida el método."""
    try:
        m = TfidfVectorizer(strip_accents="unicode").fit_transform(list(parrafos) + [fragmento])
        return float(cosine_similarity(m[-1], m[:-1])[0].max())
    except ValueError:
        return 0.0
