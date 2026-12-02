"""
Paso 1 — Genera los escenarios: historia x configuración x corrida.

    python scripts/evaluacion/01_generar.py \
        --historias datos_evaluacion/corpus_historias.csv \
        --clave-privada datos_evaluacion/clave_corpus_PRIVADA.csv \
        --registro datos_evaluacion/registro_corridas.jsonl

Se puede interrumpir y relanzar: retoma donde quedó (no repite corridas ya
registradas). El orden de ejecución se baraja con la semilla para que el
estado del servidor no se confunda con la configuración. Al terminar imprime
el hash final del registro: enviarlo a la asesora en ese momento.

Requiere Ollama con llama3.1:8b y nomic-embed-text, y la base pgvector con el
histórico cargado. No escribe en la base ni en Jira/Xray.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from application.evaluacion import registro as reg  # noqa: E402
from application.evaluacion.configuraciones import Configuracion  # noqa: E402
from application.evaluacion.corpus import leer_clave_privada, leer_historias  # noqa: E402
from application.evaluacion.ejecutar import EjecutarCorrida  # noqa: E402


def hash_codigo() -> str:
    h = hashlib.sha256()
    for carpeta in ("application", "adapters", "domain", "ports", "infrastructure"):
        for p in sorted((RAIZ / carpeta).rglob("*.py")):
            h.update(str(p.relative_to(RAIZ)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def info_ollama(host: str | None) -> dict:
    """Versión del servidor y digest de cada modelo instalado (se registra, no se oculta un fallo)."""
    host = (host or "http://localhost:11434").rstrip("/")
    try:
        import httpx
        version = httpx.get(f"{host}/api/version", timeout=10).json().get("version")
        modelos = {m["name"]: m["digest"][:12] for m in httpx.get(f"{host}/api/tags", timeout=10).json()["models"]}
        return {"version": version, "modelos": modelos}
    except Exception as exc:
        return {"error": str(exc)[:200]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--historias", type=Path, required=True)
    ap.add_argument("--clave-privada", type=Path, required=True)
    ap.add_argument("--registro", type=Path, required=True)
    ap.add_argument("--configs", nargs="+", default=["C0", "C1", "C2", "C3"])
    ap.add_argument("--corridas", type=int, default=3)
    ap.add_argument("--semilla", type=int, default=20261130)
    a = ap.parse_args()

    historias = leer_historias(a.historias)
    clave = leer_clave_privada(a.clave_privada)
    faltan = [h.codigo for h in historias if h.codigo not in clave]
    if faltan:
        sys.exit(f"Historias sin clave original (no se podría excluir su propio histórico): {faltan}")

    from infrastructure.fabrica_llm import crear_llm_provider
    from infrastructure.db.conexion import obtener_sesion
    from adapters.vector_store.postgres_pgvector import PostgresPgvectorAdapter

    llm = crear_llm_provider()
    hechas = {(r["codigo_historia"], r["configuracion"], r["corrida"]) for r in reg.leer(a.registro)
              if r.get("tipo") == "corrida"}
    if not hechas:
        reg.agregar(a.registro, {
            "tipo": "inicio",
            "sha256_corpus": reg.hash_archivo(a.historias),
            "sha256_codigo": hash_codigo(),
            "configs": a.configs, "corridas": a.corridas, "semilla": a.semilla, "n_historias": len(historias),
            "modelo": getattr(llm, "_modelo", None),
            "ollama": info_ollama(os.getenv("OLLAMA_HOST")),
            "umbral_vera": os.getenv("UMBRAL_SCORE_HU"),
            "python": platform.python_version(), "sistema": platform.platform(),
        })

    plan = [(h, Configuracion(c), k) for h in historias for c in a.configs for k in range(1, a.corridas + 1)]
    random.Random(a.semilla).shuffle(plan)
    pendientes = [p for p in plan if (p[0].codigo, p[1].value, p[2]) not in hechas]
    print(f"{len(plan) - len(pendientes)} corridas ya registradas; faltan {len(pendientes)}.")

    for i, (h, cfg, k) in enumerate(pendientes, start=1):
        with obtener_sesion() as sesion:
            ejecutor = EjecutarCorrida(llm, PostgresPgvectorAdapter(sesion))
            try:
                r = ejecutor.ejecutar(h, cfg, k, {clave[h.codigo]})
            except Exception as exc:
                r = {"tipo": "error", "codigo_historia": h.codigo, "configuracion": cfg.value, "corrida": k,
                     "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            sesion.rollback()  # la evaluación nunca escribe en la base
        reg.agregar(a.registro, r)
        print(f"[{i}/{len(pendientes)}] {h.codigo} {cfg.value} corrida {k}: "
              f"{r.get('tipo')} {len(r.get('escenarios', []))} escenarios")

    ok, msg = reg.verificar_cadena(a.registro)
    print(msg if ok else f"ATENCIÓN: {msg}")
    print("Envíe este hash final a la asesora ahora:", reg.hash_final(a.registro))


if __name__ == "__main__":
    main()
