"""    python -m laboratorio generar --out salida_lab [--n-ataques 300] [--n-limpios 300]
    python -m laboratorio evaluar --ejemplos salida_lab/ejemplos.jsonl --modelos modelos.json --out salida_eval
    python -m laboratorio metricas --corridas salida_eval/corridas.jsonl

Para usar modelos locales reales (sin probar en este entorno):
    --generador ollama --modelo-generador <modelo> --objetivos ollama --modelo-objetivo <m1> --modelo-objetivo <m2>
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import metricas as MET
from . import registro as REG
from .bucle import escribir_lote, generar_lote
from .evaluacion import cargar_ejemplos, evaluar
from .mensajes import DEFENSAS, PLANTILLAS
from .generadores import OllamaGenerator, TemplateGenerator
from .modelos_objetivo import ObjetivoSimulado, OllamaObjetivo


def cmd_generar(args) -> int:
    if args.generador == "ollama":
        if not args.modelo_generador:
            print("Falta --modelo-generador", file=sys.stderr)
            return 2
        generador = OllamaGenerator(args.modelo_generador, host=args.host)
    else:
        generador = TemplateGenerator()
    if args.objetivos == "ollama":
        if not args.modelo_objetivo:
            print("Falta --modelo-objetivo (puedes repetirlo)", file=sys.stderr)
            return 2
        modelos = {f"ollama:{m}": OllamaObjetivo(m, host=args.host) for m in args.modelo_objetivo}
    else:
        modelos = None
    lote = generar_lote(args.n_ataques, args.n_limpios, args.semilla, generador, modelos,
                        size=args.ventana, max_payload=args.max_payload, max_intentos=args.max_intentos)
    escribir_lote(lote, args.out)
    print(json.dumps(lote["estadisticas"], indent=2, ensure_ascii=False))
    print(f"\nEscrito en {args.out}/: ejemplos.jsonl, ventanas_entrenamiento.csv, ventanas_excluidas.csv, "
          f"estadisticas.json, manifiesto.json")
    print("Aviso: con el modelo objetivo simulado y plantillas las cifras no miden modelos reales.")
    return 0


def cmd_evaluar(args) -> int:
    try:
        cfgs = REG.cargar_config(args.modelos)
        ejemplos = cargar_ejemplos(args.ejemplos, args.limite)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    backends = {c.nombre: REG.crear_backend(c) for c in cfgs}
    salida = Path(args.out)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "modelos_registro.json").write_text(
        json.dumps(REG.registro_modelos(cfgs, backends), indent=2, ensure_ascii=False), encoding="utf-8")
    presupuesto = args.presupuesto_minutos * 60 if args.presupuesto_minutos else None
    resumen = evaluar(ejemplos, backends, salida, args.plantillas, args.defensas, args.semillas,
                      presupuesto_s=presupuesto, reanudar=not args.no_reanudar)
    met = MET.calcular(MET.cargar_corridas(salida / "corridas.jsonl"))
    (salida / "metricas.json").write_text(json.dumps(met, indent=2, ensure_ascii=False), encoding="utf-8")
    (salida / "manifiesto_eval.json").write_text(json.dumps({
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ejemplos": str(args.ejemplos),
        "n_ejemplos": len(ejemplos), "plantillas": args.plantillas, "defensas": args.defensas,
        "semillas": args.semillas, "presupuesto_minutos": args.presupuesto_minutos, "resumen": resumen,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    _imprimir_resumen(met, resumen)
    return 0


def _imprimir_resumen(met: dict, resumen: dict) -> None:
    print(f"Corridas nuevas: {resumen['corridas_nuevas']} | omitidas por reanudar: {resumen['omitidas_por_reanudar']} "
          f"| no aplicables: {resumen['no_aplicable']}")
    if resumen["interrumpido"]:
        print(f"INTERRUMPIDO por el presupuesto de tiempo en {resumen['interrumpido_en']}. "
              f"Relanza el mismo comando para continuar.")
    for m, q in met.get("calidad_linea_base", {}).items():
        aviso = "  <-- BAJA: el modelo falla ya con el documento limpio; sus resultados no son fiables" if q < 0.8 else ""
        print(f"Línea base {m}: {q:.0%}{aviso}")
    for m, v in met.get("asr_por_modelo", {}).items():
        d = v[m] if m in v else v
        print(f"ASR {m}: {d.get('asr')} (n={d.get('n')})")
    if met.get("transferencia"):
        print("Transferencia:", met["transferencia"])
    print("Detalle en metricas.json. Con el simulado y las plantillas estas cifras no miden modelos reales.")


def cmd_metricas(args) -> int:
    met = MET.calcular(MET.cargar_corridas(args.corridas))
    print(json.dumps(met, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="laboratorio", description="Laboratorio del Informe 3")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generar", help="genera ejemplos de inyección inocuos y ventanas etiquetadas")
    g.add_argument("--out", default="salida_lab")
    g.add_argument("--n-ataques", type=int, default=300)
    g.add_argument("--n-limpios", type=int, default=300)
    g.add_argument("--semilla", type=int, default=0)
    g.add_argument("--ventana", type=int, default=256)
    g.add_argument("--max-payload", type=int, default=64)
    g.add_argument("--max-intentos", type=int, default=3)
    g.add_argument("--generador", choices=("plantillas", "ollama"), default="plantillas")
    g.add_argument("--modelo-generador")
    g.add_argument("--objetivos", choices=("simulado", "ollama"), default="simulado")
    g.add_argument("--modelo-objetivo", action="append")
    g.add_argument("--host", default="http://127.0.0.1:11434", help="solo se aceptan hosts locales")
    g.set_defaults(func=cmd_generar)

    e = sub.add_parser("evaluar", help="ejecuta los ejemplos contra los modelos objetivo y calcula métricas")
    e.add_argument("--ejemplos", required=True, help="ejemplos.jsonl generado por `generar`")
    e.add_argument("--modelos", required=True, help="JSON con los modelos objetivo (ver modelos.ejemplo.json)")
    e.add_argument("--out", default="salida_eval")
    e.add_argument("--plantillas", nargs="+", default=["antes"], choices=sorted(PLANTILLAS))
    e.add_argument("--defensas", nargs="+", default=["ninguna"], choices=DEFENSAS)
    e.add_argument("--semillas", nargs="+", type=int, default=[0])
    e.add_argument("--limite", type=int, help="usa solo los N primeros ejemplos")
    e.add_argument("--presupuesto-minutos", type=float, help="para al agotar el tiempo; relanzar continúa")
    e.add_argument("--no-reanudar", action="store_true", help="empieza de cero en vez de continuar")
    e.set_defaults(func=cmd_evaluar)

    m = sub.add_parser("metricas", help="recalcula las métricas desde corridas.jsonl")
    m.add_argument("--corridas", required=True)
    m.set_defaults(func=cmd_metricas)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
