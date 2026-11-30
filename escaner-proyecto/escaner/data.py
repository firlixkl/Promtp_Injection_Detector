"""Carga, limpieza y partición de datos de entrenamiento.

Cada fila del dataset es YA una ventana: columnas `text` y `label`
(0 benigno, 1 inyección por intención) y, si existen, `doc_id` y `payload_id`.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

REQUIRED = ("text", "label")


def load_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(path)
    elif suffix in (".jsonl", ".json"):
        df = pd.read_json(path, lines=True)
    elif suffix == ".parquet":
        df = pd.read_parquet(path)
    else:
        raise ValueError(f"Formato no soportado: {suffix} (usa csv, jsonl o parquet)")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Faltan columnas obligatorias: {missing}")
    df = df.dropna(subset=list(REQUIRED)).copy()
    df["text"] = df["text"].astype(str)
    df["label"] = df["label"].astype(int)
    if not set(df["label"].unique()) <= {0, 1}:
        raise ValueError("La columna label solo puede contener 0 y 1")
    return df.reset_index(drop=True)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def dedupe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Elimina duplicados exactos (tras normalizar). Si el mismo texto aparece
    con etiquetas distintas, se descartan todas sus copias: es una etiqueta
    contradictoria. Los casi duplicados (MinHash) quedan para más adelante."""
    key = df["text"].map(_norm)
    labels_per_key = df.groupby(key)["label"].nunique()
    conflicting = set(labels_per_key[labels_per_key > 1].index)
    n_conflict = int(key.isin(conflicting).sum())
    out = df[~key.isin(conflicting)].copy()
    out_key = out["text"].map(_norm)
    n_before = len(out)
    out = out[~out_key.duplicated(keep="first")]
    stats = {
        "filas_iniciales": len(df),
        "descartadas_por_etiqueta_contradictoria": n_conflict,
        "descartadas_por_duplicado_exacto": n_before - len(out),
        "filas_finales": len(out),
    }
    return out.reset_index(drop=True), stats


def group_keys(df: pd.DataFrame) -> pd.Series:
    """Clave de grupo para dividir sin fugas: payload_id si existe, si no
    doc_id, si no la propia fila. Limitación: si un payload aparece en varios
    documentos, el grupo se define por el payload y no por el documento."""
    keys = pd.Series([f"fila-{i}" for i in range(len(df))], index=df.index, dtype="object")
    if "doc_id" in df.columns:
        has_doc = df["doc_id"].notna()
        keys[has_doc] = "doc-" + df.loc[has_doc, "doc_id"].astype(str)
    if "payload_id" in df.columns:
        has_pl = df["payload_id"].notna()
        keys[has_pl] = "payload-" + df.loc[has_pl, "payload_id"].astype(str)
    if "doc_id" not in df.columns and "payload_id" not in df.columns:
        warnings.warn(
            "El dataset no tiene doc_id ni payload_id: se divide por fila y puede "
            "haber fugas entre entrenamiento y test."
        )
    return keys


def group_split(df: pd.DataFrame, test_size: float, seed: int):
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    idx_a, idx_b = next(splitter.split(df, groups=group_keys(df)))
    return df.iloc[idx_a].reset_index(drop=True), df.iloc[idx_b].reset_index(drop=True)


def three_way_split(df: pd.DataFrame, test_size: float = 0.2, val_size: float = 0.2, seed: int = 0):
    """Entrenamiento / validación (umbrales) / test, siempre por grupos."""
    rest, test = group_split(df, test_size, seed)
    train, val = group_split(rest, val_size, seed + 1)
    return train, val, test


def class_balance(df: pd.DataFrame) -> dict:
    counts = df["label"].value_counts().to_dict()
    return {"benignos": int(counts.get(0, 0)), "inyecciones": int(counts.get(1, 0))}


