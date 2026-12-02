"""
Paso 2 (versión automática) — Analiza el registro de corridas sin evaluadores.

    python scripts/evaluacion/05_analizar_automatico.py \
        --registro datos_evaluacion/registro_corridas.jsonl \
        --casos-manuales datos_evaluacion/casos_manuales.csv \
        --salida resultados_automaticos/

Verifica la cadena de hashes antes de calcular. Escribe:
    cifras_automaticas.json        todas las cifras
    tablas_automaticas.md          tablas listas para el artículo
    metricas_por_historia.csv      una fila por corrida, sin texto (publicable)
    Figure4_automatic_results.png  figura de resultados

`--casos-manuales` es opcional: sin él no se calculan la validez de M ni el
solapamiento léxico con los casos manuales.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from application.evaluacion.analisis_automatico import analizar_automatico, guardar  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registro", type=Path, required=True)
    ap.add_argument("--casos-manuales", type=Path, default=None)
    ap.add_argument("--salida", type=Path, default=Path("resultados_automaticos"))
    a = ap.parse_args()
    cifras, df = analizar_automatico(a.registro, a.casos_manuales)
    for r in guardar(cifras, df, a.salida):
        print("Escrito:", r)
    print("Hash final del registro:", cifras["hash_registro"])


if __name__ == "__main__":
    main()
