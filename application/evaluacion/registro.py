"""
Registro de corridas encadenado por hash (cadena de custodia).

Cada línea del archivo JSONL es un registro con:
    secuencia, registrado_en (UTC, ISO 8601), hash_anterior, hash
`hash` = SHA-256 del registro serializado sin el campo `hash`. Cambiar,
borrar o insertar una línea rompe la cadena desde ese punto, y
`verificar_cadena()` lo detecta. Así, quien analiza los datos (la asesora)
puede comprobar que el archivo es el que produjo el script, sin edición a mano.

No es una firma criptográfica: alguien con el script podría regenerar la
cadena entera. Por eso el protocolo pide además enviar el hash final a la
asesora al terminar la generación (docs/EVALUACION_TECNICA.md, paso 3).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _hash(registro: dict) -> str:
    cuerpo = {k: v for k, v in registro.items() if k != "hash"}
    datos = json.dumps(cuerpo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(datos.encode("utf-8")).hexdigest()


def leer(ruta: Path) -> list[dict]:
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def agregar(ruta: Path, datos: dict) -> dict:
    """Añade un registro al final de la cadena y lo devuelve con su hash."""
    ruta = Path(ruta)
    previos = leer(ruta)
    anterior = previos[-1]["hash"] if previos else GENESIS
    registro = {
        **datos,
        "secuencia": len(previos) + 1,
        "registrado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hash_anterior": anterior,
    }
    registro["hash"] = _hash(registro)
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    return registro


def verificar_cadena(ruta: Path) -> tuple[bool, str]:
    """Devuelve (ok, mensaje). Revisa secuencia, enlaces y hashes."""
    anterior = GENESIS
    for i, r in enumerate(leer(ruta), start=1):
        if r.get("secuencia") != i:
            return False, f"línea {i}: secuencia {r.get('secuencia')} fuera de orden"
        if r.get("hash_anterior") != anterior:
            return False, f"línea {i}: el enlace con la línea anterior no coincide"
        if _hash(r) != r.get("hash"):
            return False, f"línea {i}: el contenido no coincide con su hash (fue editado)"
        anterior = r["hash"]
    return True, f"cadena íntegra; hash final {anterior}"


def hash_final(ruta: Path) -> str:
    regs = leer(ruta)
    return regs[-1]["hash"] if regs else GENESIS


def hash_archivo(ruta: Path) -> str:
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()
