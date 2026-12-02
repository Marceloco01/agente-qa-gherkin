"""Verifica la cadena de hashes del registro de corridas e imprime el hash final.

    python scripts/evaluacion/verificar_registro.py datos_evaluacion/registro_corridas.jsonl
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from application.evaluacion import registro as reg  # noqa: E402

if __name__ == "__main__":
    ok, msg = reg.verificar_cadena(Path(sys.argv[1]))
    print(msg)
    sys.exit(0 if ok else 1)
