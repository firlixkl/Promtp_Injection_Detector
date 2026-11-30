"""Baseline clásico del Informe 2: TF-IDF (palabras y caracteres) + regresión logística.

Los umbrales de los niveles de riesgo se ligan a tasas de falsos positivos medidas
en un conjunto de validación (Informe 2, sección 7), no se eligen a ojo.
En la versión 1 NO se calcula un porcentaje por archivo (decisión C01).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import FeatureUnion, Pipeline

MIN_NEG_FOR_RELIABLE_THRESHOLDS = 200


def build_pipeline(seed: int = 0) -> Pipeline:
    features = FeatureUnion(
        [
            ("palabras", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
            ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2)),
        ]
    )
    clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0, random_state=seed)
    return Pipeline([("features", features), ("clf", clf)])


def scores(pipeline: Pipeline, texts) -> np.ndarray:
    """Puntuación 0..1 por ventana. NO es una probabilidad calibrada."""
    return pipeline.predict_proba(list(texts))[:, 1]


def fit_thresholds(val_scores: np.ndarray, val_labels: np.ndarray,
                   fpr_alto: float = 0.01, fpr_medio: float = 0.05) -> dict:
    """Umbral 'alto': como mucho `fpr_alto` de las ventanas benignas de validación
    lo superan. Umbral 'medio': igual con `fpr_medio`."""
    neg = np.asarray(val_scores)[np.asarray(val_labels) == 0]
    if len(neg) == 0:
        raise ValueError("La validación no tiene ventanas benignas: no se pueden fijar umbrales")
    return {
        "alto": float(np.quantile(neg, 1 - fpr_alto, method="higher")),
        "medio": float(np.quantile(neg, 1 - fpr_medio, method="higher")),
        "fpr_alto": fpr_alto,
        "fpr_medio": fpr_medio,
        "n_benignos_validacion": int(len(neg)),
        "fiables": bool(len(neg) >= MIN_NEG_FOR_RELIABLE_THRESHOLDS),
    }


def evaluate(y_true, y_score, threshold: float, prevalence: float = 0.01) -> dict:
    """Métricas por ventana. `precision_a_prevalencia` estima la precisión si solo
    una fracción `prevalence` de las ventanas fuera inyección (Informe 1, sección 9);
    es una cifra orientativa y puede ser optimista frente al uso real."""
    y_true = np.asarray(y_true)
    y_score = np.asarray(y_score)
    pred = y_score > threshold
    tp = int(((pred == 1) & (y_true == 1)).sum())
    fp = int(((pred == 1) & (y_true == 0)).sum())
    fn = int(((pred == 0) & (y_true == 1)).sum())
    tn = int(((pred == 0) & (y_true == 0)).sum())
    tpr = tp / (tp + fn) if tp + fn else float("nan")
    fpr = fp / (fp + tn) if fp + tn else float("nan")
    precision = tp / (tp + fp) if tp + fp else float("nan")
    f1 = 2 * precision * tpr / (precision + tpr) if precision == precision and tpr == tpr and (precision + tpr) else float("nan")
    denom = tpr * prevalence + fpr * (1 - prevalence)
    prec_prev = (tpr * prevalence / denom) if denom and denom == denom else float("nan")
    pr_auc = float(average_precision_score(y_true, y_score)) if len(set(y_true)) == 2 else float("nan")
    return {
        "umbral": float(threshold),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": tpr, "f1": f1,
        "tasa_falsos_positivos": fpr,
        "pr_auc": pr_auc,
        f"precision_a_prevalencia_{prevalence:.0%}": prec_prev,
    }


def data_fingerprint(texts) -> str:
    h = hashlib.sha256()
    for t in texts:
        h.update(t.encode("utf-8", errors="replace"))
        h.update(b"\x00")
    return h.hexdigest()[:12]


def make_meta(train_df, extra: dict | None = None) -> dict:
    meta = {
        "version": datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + data_fingerprint(train_df["text"]),
        "tipo": "baseline-tfidf-regresion-logistica",
        "filas_entrenamiento": int(len(train_df)),
    }
    meta.update(extra or {})
    return meta


def save_bundle(path, pipeline, thresholds: dict, meta: dict) -> None:
    joblib.dump({"pipeline": pipeline, "umbrales": thresholds, "meta": meta}, path)


def load_bundle(path) -> dict:
    """Atención: joblib usa pickle. Carga solo modelos creados por ti."""
    return joblib.load(path)
