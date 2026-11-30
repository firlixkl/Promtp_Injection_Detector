"""Línea de comandos.

    python -m escaner toy   --out data/toy.csv
    python -m escaner train --data data/toy.csv --out models/baseline.joblib
    python -m escaner score archivo.txt --model models/baseline.joblib [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import data as D
from . import model as M
from . import report as R
from .toy import make_toy_frame


def cmd_toy(args) -> int:
    df = make_toy_frame(n_per_class=args.n, seed=args.seed)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"Escritas {len(df)} filas de JUGUETE en {args.out}.")
    print("Aviso: están hechas con plantillas. Sirven para probar el código, no para medir nada.")
    return 0


def cmd_train(args) -> int:
    df = D.load_table(args.data)
    df, dd = D.dedupe(df)
    print("Limpieza:", json.dumps(dd, ensure_ascii=False))
    print("Balance:", D.class_balance(df))
    train, val, test = D.three_way_split(df, test_size=args.test_size, val_size=args.val_size, seed=args.seed)
    for nombre, part in (("entrenamiento", train), ("validación", val), ("test", test)):
        print(f"  {nombre}: {len(part)} filas {D.class_balance(part)}")
    if val["label"].nunique() < 2 or test["label"].nunique() < 2:
        print("ERROR: validación o test sin las dos clases. Hacen falta más datos.", file=sys.stderr)
        return 2

    pipe = M.build_pipeline(seed=args.seed)
    pipe.fit(train["text"], train["label"])

    thr = M.fit_thresholds(M.scores(pipe, val["text"]), val["label"].to_numpy())
    test_scores = M.scores(pipe, test["text"])
    metrics = {
        "en_umbral_alto": M.evaluate(test["label"], test_scores, thr["alto"], prevalence=0.01),
        "en_umbral_medio": M.evaluate(test["label"], test_scores, thr["medio"], prevalence=0.01),
    }
    print("Umbrales:", json.dumps(thr, ensure_ascii=False))
    print("Métricas en test (por ventana):")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    if not thr["fiables"]:
        print(f"AVISO: solo {thr['n_benignos_validacion']} benignos en validación; los umbrales no son fiables.")
    print("AVISO: si el test sale casi perfecto con datos de juguete o con un solo origen, "
          "es memoria de plantillas, no capacidad real. Evalúa con datos externos (Informe 1, sección 9).")

    meta = M.make_meta(train, {"origen_datos": str(args.data), "limpieza": dd, "metricas_test": metrics})
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    M.save_bundle(args.out, pipe, thr, meta)
    print(f"Modelo guardado en {args.out} (versión {meta['version']}).")
    return 0


def cmd_score(args) -> int:
    if not Path(args.file).is_file():
        print(f"No existe el archivo: {args.file}", file=sys.stderr)
        return 2
    try:
        text = R.read_text_file(args.file, max_bytes=args.max_bytes)
    except R.UnsupportedFile as exc:
        print(f"No se puede analizar: {exc}", file=sys.stderr)
        return 2
    if not Path(args.model).is_file():
        print(f"No existe el modelo {args.model}. Entrena uno primero con: python -m escaner train --data ...", file=sys.stderr)
        return 2
    bundle = M.load_bundle(args.model)
    rep = R.scan_text(text, bundle, name=Path(args.file).name, size=args.size, max_payload=args.max_payload)
    print(json.dumps(rep, indent=2, ensure_ascii=False) if args.json else R.render_text(rep))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="escaner", description="Escáner de inyección de prompts (baseline fase 3)")
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("toy", help="genera datos de JUGUETE para probar el código")
    t.add_argument("--out", default="data/toy.csv")
    t.add_argument("--n", type=int, default=1500, help="filas por clase")
    t.add_argument("--seed", type=int, default=0)
    t.set_defaults(func=cmd_toy)

    tr = sub.add_parser("train", help="entrena el baseline y fija umbrales")
    tr.add_argument("--data", required=True, help="csv, jsonl o parquet con columnas text y label")
    tr.add_argument("--out", default="models/baseline.joblib")
    tr.add_argument("--test-size", type=float, default=0.2)
    tr.add_argument("--val-size", type=float, default=0.2)
    tr.add_argument("--seed", type=int, default=0)
    tr.set_defaults(func=cmd_train)

    s = sub.add_parser("score", help="analiza un archivo TXT")
    s.add_argument("file")
    s.add_argument("--model", default="models/baseline.joblib")
    s.add_argument("--json", action="store_true")
    s.add_argument("--size", type=int, default=256, help="palabras por ventana")
    s.add_argument("--max-payload", type=int, default=64, help="palabras máximas de un payload que debe caber entero")
    s.add_argument("--max-bytes", type=int, default=R.MAX_BYTES_DEFAULT)
    s.set_defaults(func=cmd_score)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
