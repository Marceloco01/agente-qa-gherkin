"""
Paso 4 — Análisis (lo ejecuta la asesora).

    python scripts/evaluacion/04_analizar.py \
        --registro registro_corridas.jsonl --clave clave_ciega.csv \
        --hoja-a hoja_ciega_A.xlsx --hoja-b hoja_ciega_B.xlsx \
        --desacuerdos desacuerdos.xlsx \
        --comprobabilidad comprobabilidad_conciliada.csv \
        --manuales casos_manuales.csv --salida resultados/

Escribe resultados/cifras_articulo.json y resultados/tablas_articulo.md.
Antes de calcular, verifica la cadena del registro y que el hash de la clave
ciega coincida con el que quedó registrado al generarla.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from application.evaluacion import registro as reg  # noqa: E402
from application.evaluacion.analisis import analizar, guardar  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    for n in ("--registro", "--clave", "--hoja-a", "--hoja-b", "--desacuerdos", "--comprobabilidad",
              "--manuales", "--salida"):
        ap.add_argument(n, type=Path, required=True)
    ap.add_argument("--replicas", type=int, default=2000)
    a = ap.parse_args()
    registradas = [r["sha256"] for r in reg.leer(a.registro) if r.get("tipo") == "clave_ciega"]
    if not registradas or registradas[-1] != reg.hash_archivo(a.clave):
        sys.exit("La clave ciega no coincide con la registrada al generar las hojas.")
    cifras = analizar(a.registro, a.clave, a.hoja_a, a.hoja_b, a.desacuerdos, a.comprobabilidad,
                      a.manuales, reps=a.replicas)
    print(*guardar(cifras, a.salida), sep="\n")


if __name__ == "__main__":
    main()
