"""
Paso 3 — Fase 2: hojas ciegas para los evaluadores.

    python scripts/evaluacion/03_hojas_ciegas.py generar \
        --registro datos_evaluacion/registro_corridas.jsonl \
        --historias datos_evaluacion/corpus_historias.csv \
        --manuales datos_evaluacion/casos_manuales.csv \
        --criterios datos_evaluacion/criterios_conciliados.csv \
        --salida para_evaluadores/ [--submuestra 20]

`clave_ciega.csv` se envía SOLO a la asesora; su hash queda en el registro.

Con las dos hojas ciegas completadas (en poder de la asesora):
    python scripts/evaluacion/03_hojas_ciegas.py desacuerdos \
        --hoja-a hoja_ciega_A.xlsx --hoja-b hoja_ciega_B.xlsx --salida desacuerdos.xlsx
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from application.evaluacion import registro as reg  # noqa: E402
from application.evaluacion.corpus import leer_casos_manuales, leer_historias  # noqa: E402
from application.evaluacion.hojas import armar_conjuntos, desacuerdos, hojas_ciegas  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="accion", required=True)
    g = sub.add_parser("generar")
    for n in ("--registro", "--historias", "--manuales", "--criterios", "--salida"):
        g.add_argument(n, type=Path, required=True)
    g.add_argument("--submuestra", type=int); g.add_argument("--semilla", type=int, default=20261130)
    d = sub.add_parser("desacuerdos")
    for n in ("--hoja-a", "--hoja-b", "--salida"):
        d.add_argument(n, type=Path, required=True)
    a = ap.parse_args()

    if a.accion == "desacuerdos":
        print(f"{desacuerdos(a.hoja_a, a.hoja_b, a.salida)} desacuerdos para conciliar en {a.salida}")
        return
    ok, msg = reg.verificar_cadena(a.registro)
    if not ok:
        sys.exit(f"Registro alterado: {msg}")
    hs = leer_historias(a.historias)
    conj = armar_conjuntos(reg.leer(a.registro), leer_casos_manuales(a.manuales), hs,
                           submuestra=a.submuestra, semilla=a.semilla)
    clave = hojas_ciegas(conj, hs, pd.read_csv(a.criterios), a.salida, semilla=a.semilla)
    reg.agregar(a.registro, {"tipo": "clave_ciega", "sha256": reg.hash_archivo(clave),
                             "conjuntos": len(conj), "submuestra": a.submuestra})
    print(f"{len(conj)} conjuntos. Hojas en {a.salida}. Clave: {clave} (solo para la asesora).")
    print("Hash final del registro:", reg.hash_final(a.registro))


if __name__ == "__main__":
    main()
