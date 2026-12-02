"""
Auditoría de los criterios de aceptación extraídos (2026-09-07).

Para qué existe
--------------
El índice de cobertura es `criterios cubiertos / criterios identificados`. El
denominador sale de un regex sobre el texto de Jira, así que **la calidad del
denominador decide si el número significa algo**.

El caso que lo demostró: al ampliar el corpus, `HU-082` dio **Sin IA 0,0%
con 42 casos de prueba escritos por el humano**. Un humano que escribe 42
casos y no cubre ninguno de 12 criterios no es un resultado, es un dato roto.
Al abrir el texto extraído, los "12 criterios" eran los encabezados de una
tabla -- `Modalidad`, `Periodo libre`, `Fecha de desembolso` -- repetidos tres
veces. El juez marcó los 12 como no cubiertos del lado humano y los 12 como
cubiertos del lado del agente: basura en el denominador, y asimétrica, que
empujaba el Δ global casi 4 puntos hacia arriba.

De ahí salió `_LARGO_MINIMO` en `patrones_criterios_v2.py`. Este script es la
evidencia de esa decisión, reproducible cuando haga falta.

Por qué lee Jira y no el CSV de criterios
------------------------------------------
Una versión anterior comparaba contra `criterios_aceptacion_punto12.csv`. No
sirve: una vez que ese CSV se regenera con el filtro puesto, los fragmentos
descartados ya no están en ninguna parte y el script informa "ninguno" -- la
evidencia se borra a sí misma. Así que el script vuelve al texto original de
Jira y corre el detector DOS veces sobre cada HU: en crudo (`largo_minimo=0`)
y con el filtro vigente. Eso es reproducible siempre, corra cuando corra.

**No usa LLM.** Solo lectura de Jira: sin costo de API de modelos.

Lo que este script NO puede reconstruir
----------------------------------------
El índice de cobertura SIN filtro, porque los veredictos del juez sobre los
fragmentos descartados se perdieron al regenerar la cobertura. El valor
medido antes del filtro, para el registro: **48 HU, 230 criterios, Sin IA
62,6%, Con IA 92,2%, Δ +29,6 pts**. Con filtro: **47 HU, 207 criterios, Sin
IA 68,1%, Con IA 94,2%, Δ +26,1 pts**. Que el filtro BAJE el Δ es lo que hace
defendible la decisión: no se eligió el umbral para que el número quedara
mejor.

Salida: consola + `auditoria_criterios_extraidos.csv`
    hu_key, patron, criterio, largo, veredicto (DESCARTADO / OK)

Uso (desde la raíz del proyecto, con el venv activado):

    python scripts\\auditar_criterios_extraidos.py
    python scripts\\auditar_criterios_extraidos.py --largo-minimo 25
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.issue_tracker.jira_cloud_adapter import JiraCloudAdapter
from application.seguimiento.corpus_punto12 import ampliar
from application.seguimiento.patrones_criterios_v2 import _LARGO_MINIMO, contar_criterios
from infrastructure.config import cargar_configuracion_jira

_ARCHIVO_CORPUS = Path("punto12_resultado_57hu.csv")
_ARCHIVO_COBERTURA = Path("cobertura_real_punto12.csv")
_ARCHIVO_SALIDA = Path("auditoria_criterios_extraidos.csv")


def _hu_del_corpus() -> list[str]:
    if not _ARCHIVO_CORPUS.exists():
        raise SystemExit(f"Falta {_ARCHIVO_CORPUS.resolve()}.")
    with _ARCHIVO_CORPUS.open("r", newline="", encoding="utf-8") as f:
        return ampliar([fila["hu_key"] for fila in csv.DictReader(f)])


def _hu_con_cobertura() -> set[str]:
    """Las que realmente entran al índice; el resto se audita igual, marcado."""
    if not _ARCHIVO_COBERTURA.exists():
        return set()
    with _ARCHIVO_COBERTURA.open("r", newline="", encoding="utf-8") as f:
        return {fila["hu_key"] for fila in csv.DictReader(f)}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audita qué descarta el largo mínimo. Solo Jira, sin costo de LLM."
    )
    parser.add_argument("--largo-minimo", type=int, default=_LARGO_MINIMO,
                        help=f"Umbral a auditar (vigente: {_LARGO_MINIMO}).")
    args = parser.parse_args()

    claves = _hu_del_corpus()
    en_indice = _hu_con_cobertura()
    print(f"{len(claves)} HU a auditar. Umbral: {args.largo_minimo} caracteres.")
    print("Solo lectura de Jira: este script no gasta ni una llamada a un modelo.\n")

    config = cargar_configuracion_jira()
    tracker = JiraCloudAdapter(
        base_url=config.base_url, email=config.email, api_token=config.api_token
    )

    filas: list[list] = []
    cambios: list[tuple[str, str, int, int, list[str]]] = []
    vaciadas: list[str] = []
    errores: list[str] = []
    crudo_total = filtrado_total = 0

    try:
        for i, clave in enumerate(claves, start=1):
            try:
                descripcion = tracker.obtener_hu(clave).descripcion or ""
            except Exception as exc:  # noqa: BLE001 -- se reporta y se sigue
                print(f"  [{i}/{len(claves)}] {clave}: ERROR ({exc!r})")
                errores.append(clave)
                continue

            patron, crudos = contar_criterios(descripcion, largo_minimo=0)
            descartados = [c for c in crudos if len(c) < args.largo_minimo]
            quedan = [c for c in crudos if len(c) >= args.largo_minimo]
            crudo_total += len(crudos)
            filtrado_total += len(quedan)

            for c in crudos:
                filas.append([clave, patron, c, len(c),
                              "DESCARTADO" if len(c) < args.largo_minimo else "OK"])
            if descartados:
                cambios.append((clave, patron, len(crudos), len(quedan), descartados))
                if not quedan:
                    vaciadas.append(clave)
    finally:
        cerrar = getattr(tracker, "cerrar", None)
        if callable(cerrar):
            cerrar()

    print("\n" + "=" * 78)
    print("FRAGMENTOS DESCARTADOS -- leelos: si alguno ES un criterio, el umbral está mal")
    print("=" * 78)
    if not cambios:
        print("  Ninguno: con este umbral no se descarta nada en todo el corpus.")
    for clave, patron, n_crudo, n_queda, descartados in cambios:
        marca = "  <-- se queda SIN criterios y sale del corpus" if not n_queda else ""
        en = "" if clave in en_indice or not en_indice else "  (no está en el índice)"
        print(f"\n  {clave}  ({patron})  {n_crudo} -> {n_queda} criterios{marca}{en}")
        for c in descartados:
            print(f"      [{len(c):>3} car] {c}")
    if cambios:
        print(f"\n  Total: {sum(len(c[4]) for c in cambios)} fragmentos descartados "
              f"en {len(cambios)} HU.")
        print(f"  Criterios en todo el corpus: {crudo_total} en crudo -> {filtrado_total} "
              f"con el filtro.")
        if vaciadas:
            print(f"  HU que quedan en cero criterios (salen del corpus comparable): {vaciadas}")

    with _ARCHIVO_SALIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hu_key", "patron", "criterio", "largo", "veredicto"])
        w.writerows(filas)
    print(f"\nDetalle completo ({len(filas)} filas): {_ARCHIVO_SALIDA.resolve()}")
    if errores:
        print(f"\nAVISO: {len(errores)} HU no se pudieron traer de Jira: {errores}")

    print(
        "\nCómo usar esto en la tesis: el umbral no se justifica con un argumento, se "
        "justifica con esta lista. Si ningún fragmento de acá es un criterio de "
        "aceptación, el filtro está bien puesto; si alguno lo es, el umbral está mal "
        "y hay que bajarlo, no defenderlo."
    )


if __name__ == "__main__":
    main()
