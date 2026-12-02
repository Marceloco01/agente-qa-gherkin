"""
Exporta a Markdown una corrida del ejemplo de uso (Data Sheet 4 del artículo).

    python scripts/evaluacion/01_generar.py \
        --historias docs/ejemplo_sintetico/historia_sintetica.csv \
        --clave-privada docs/ejemplo_sintetico/clave_sintetica.csv \
        --registro ejemplo/registro_ejemplo.jsonl --configs C0 --corridas 1
    python scripts/evaluacion/06_exportar_ejemplo.py \
        --historias docs/ejemplo_sintetico/historia_sintetica.csv \
        --registro ejemplo/registro_ejemplo.jsonl --salida ejemplo/DataSheet4_ejemplo.md

La historia es sintética (escrita por los autores), así que su texto y la
salida del agente se pueden publicar.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from application.evaluacion import registro as reg  # noqa: E402
from application.evaluacion.corpus import leer_historias  # noqa: E402


def exportar(historias: Path, registro: Path, validez=None) -> str:
    ok, msg = reg.verificar_cadena(registro)
    if not ok:
        raise ValueError(msg)
    if validez is None:
        from application.evaluacion.gherkin_validez import _parser, es_valido
        parser = _parser()
        validez = lambda g: es_valido(g, parser)  # noqa: E731
    hs = {h.codigo: h for h in leer_historias(historias)}
    L = ["# Data Sheet 4. Synthetic example story and the agent's output", ""]
    for r in reg.leer(registro):
        if r.get("tipo") != "corrida":
            continue
        h = hs[r["codigo_historia"]]
        v = r["vera"]
        L += [f"## Story {h.codigo}: {h.titulo}", "", "```", h.descripcion, "```", "",
              f"- Configuration: {r['configuracion']}, run {r['corrida']}",
              f"- Vera: score {v['score']}, approved {v['aprobada']}, image dependent {v['depende_de_imagen']}",
              f"- Retrieved cases (similarity): {', '.join(str(c['similitud']) for c in r['casos_recuperados']) or 'none'}",
              f"- Time: {r['tiempos_s']}", ""]
        for i, e in enumerate(r["escenarios"], start=1):
            valido, motivo = validez(e["gherkin"])
            L += [f"### Scenario {i} ({e.get('tipo_cobertura')})", "",
                  f"- Valid Gherkin: {valido}{'' if valido else ' (' + motivo + ')'}",
                  f"- Flagged by the check: {e['alucinacion_detectada']}"
                  + (f" ({e['alucinacion_detalle']})" if e["alucinacion_detectada"] else ""), "",
                  "```gherkin", e["gherkin"], "```", ""]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--historias", type=Path, required=True)
    ap.add_argument("--registro", type=Path, required=True)
    ap.add_argument("--salida", type=Path, required=True)
    a = ap.parse_args()
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(exportar(a.historias, a.registro), encoding="utf-8")
    print("Escrito:", a.salida)


if __name__ == "__main__":
    main()
