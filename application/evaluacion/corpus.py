"""
Corpus de la evaluación.

Tres archivos, separados a propósito:

- `corpus_historias.csv` (se publica, anonimizado):
      codigo_historia, titulo, descripcion
  `descripcion` es el texto completo de la historia con sus criterios de
  aceptación, sin nombres de la institución, productos, personas ni claves.

- `casos_manuales.csv` (se publica, anonimizado):
      codigo_historia, n, titulo, gherkin
  Un caso manual histórico por fila (un escenario Gherkin cada uno).

- `clave_corpus_PRIVADA.csv` (NO se publica):
      codigo_historia, hu_key_original
  Solo sirve para el control de fuga: quitar del RAG los casos históricos de la
  propia historia. Nunca entra en un prompt ni en una hoja de evaluación.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from domain.models import HistoriaUsuario


@dataclass(frozen=True)
class HistoriaCorpus:
    codigo: str
    titulo: str
    descripcion: str

    def como_hu(self) -> HistoriaUsuario:
        # La clave que ve el modelo es el código anónimo, nunca la de Jira.
        return HistoriaUsuario(key=self.codigo, titulo=self.titulo, descripcion=self.descripcion)


@dataclass(frozen=True)
class CasoManual:
    codigo_historia: str
    n: int
    titulo: str
    gherkin: str


def _leer(ruta: Path) -> list[dict]:
    with Path(ruta).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def leer_historias(ruta: Path) -> list[HistoriaCorpus]:
    filas = _leer(ruta)
    faltan = {"codigo_historia", "titulo", "descripcion"} - set(filas[0] if filas else {})
    if faltan:
        raise ValueError(f"{ruta}: faltan columnas {sorted(faltan)}")
    codigos = [f["codigo_historia"].strip() for f in filas]
    if len(codigos) != len(set(codigos)):
        raise ValueError(f"{ruta}: hay códigos de historia repetidos")
    return [HistoriaCorpus(f["codigo_historia"].strip(), f["titulo"].strip(), f["descripcion"].strip())
            for f in filas]


def leer_casos_manuales(ruta: Path) -> dict[str, list[CasoManual]]:
    out: dict[str, list[CasoManual]] = {}
    for f in _leer(ruta):
        c = CasoManual(f["codigo_historia"].strip(), int(f["n"]), f["titulo"].strip(), f["gherkin"].strip())
        out.setdefault(c.codigo_historia, []).append(c)
    for v in out.values():
        v.sort(key=lambda c: c.n)
    return out


def leer_clave_privada(ruta: Path | None) -> dict[str, str]:
    if ruta is None:
        return {}
    return {f["codigo_historia"].strip(): f["hu_key_original"].strip() for f in _leer(ruta)}
