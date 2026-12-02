"""
Paso 2 — Fase 1 de los evaluadores (antes de ver escenarios).

Generar las hojas:
    python scripts/evaluacion/02_hoja_criterios.py generar \
        --historias datos_evaluacion/corpus_historias.csv --salida para_evaluadores/

Con las dos hojas completadas, armar la plantilla de conciliación:
    python scripts/evaluacion/02_hoja_criterios.py conciliar \
        --hoja-a hoja_criterios_A.xlsx --hoja-b hoja_criterios_B.xlsx --salida conciliacion_fase1.xlsx

Con la conciliación completada, exportar los CSV que usa el resto:
    python scripts/evaluacion/02_hoja_criterios.py exportar \
        --conciliacion conciliacion_fase1.xlsx --salida datos_evaluacion/
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from application.evaluacion.corpus import leer_historias  # noqa: E402
from application.evaluacion.hojas import (  # noqa: E402
    exportar_conciliacion_fase1, hoja_criterios, plantilla_conciliacion_fase1)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="accion", required=True)
    g = sub.add_parser("generar"); g.add_argument("--historias", type=Path, required=True)
    g.add_argument("--salida", type=Path, required=True); g.add_argument("--semilla", type=int, default=20261130)
    c = sub.add_parser("conciliar"); c.add_argument("--hoja-a", type=Path, required=True)
    c.add_argument("--hoja-b", type=Path, required=True); c.add_argument("--salida", type=Path, required=True)
    e = sub.add_parser("exportar"); e.add_argument("--conciliacion", type=Path, required=True)
    e.add_argument("--salida", type=Path, required=True)
    a = ap.parse_args()
    if a.accion == "generar":
        hs = leer_historias(a.historias)
        for ev in ("A", "B"):
            print(hoja_criterios(hs, a.salida / f"hoja_criterios_{ev}.xlsx", ev, a.semilla))
    elif a.accion == "conciliar":
        print(plantilla_conciliacion_fase1(a.hoja_a, a.hoja_b, a.salida))
    else:
        a.salida.mkdir(parents=True, exist_ok=True)
        print(*exportar_conciliacion_fase1(a.conciliacion, a.salida), sep="\n")


if __name__ == "__main__":
    main()
