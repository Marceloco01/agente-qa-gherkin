"""
Prueba de regresión de los patrones ampliados de criterios de aceptación
(paso 2 de 2 para ampliar el corpus comparable — 2026-09-06).

La regla
--------
`application/seguimiento/patrones_criterios_v2.py` propone dos patrones
nuevos para recuperar HU que hoy caen en `SIN_PATRON_DETECTADO`. Lo que ese
cambio NO puede hacer es alterar el resultado ya calculado.

**Qué es exactamente "el resultado ya calculado"**: los 191 criterios de
`cobertura_real_punto12.csv`, que salen de 41 HU. Esas 41 son la línea base
intocable: si alguna cambia de patrón o de conteo, la cobertura queda
invalidada y hay que rehacer las 80 llamadas.

Una HU que hoy da `SIN_PATRON_DETECTADO` **no está en esa línea base**: aportó
CERO criterios a los 191, así que recuperarla no invalida nada — la suma.
Por eso el veredicto no se decide por "estar en el corpus" sino por **estar en
la línea base ya calculada**, que es el criterio preciso. El script lee
`cobertura_real_punto12.csv` para saberlo; si ese archivo no existe todavía,
cae al criterio conservador (cualquier cambio en una HU del corpus bloquea).

Corrección del 2026-09-06: la primera versión bloqueaba por "corpus vs
candidata" y marcó `HU-084` como regresión. Al mirarlo, esa HU no estaba
en las 41 de la cobertura -- aportaba 0 criterios. No era una regresión sino
una recuperación más, y el criterio grueso la clasificaba mal.

Este script es esa prueba. No modifica nada: trae las descripciones reales de
Jira, corre las DOS versiones sobre cada HU y compara.

Después de la adopción (2026-09-06)
-----------------------------------
El motor ya usa la v2. Para que este portón siga siendo una prueba que PUEDE
fallar, compara contra `patrones_criterios_v1.py` -- la versión congelada que
produjo los 191 criterios -- y no contra el motor, que ahora es la v2. Si
comparara contra el motor, daría "IGUAL" siempre y no probaría nada.

**No usa LLM.** Solo lectura de Jira: sin costo de API de modelos.

Salida por consola + `verificacion_patrones_criterios.csv`:
    hu_key, grupo, patron_viejo, n_viejo, patron_nuevo, n_nuevo, veredicto

    IGUAL       mismo patrón y mismo conteo que hoy (o sigue sin detectarse)
    SUMA        ya detectaba con los patrones de HOY, solo faltaba incluirla
    RECUPERADA  estaba en SIN_PATRON_DETECTADO y los patrones nuevos la rescatan
    REGRESION   cambia una HU de la línea base -> **bloquea**
    ERROR       no se pudo traer de Jira

Uso (desde la raíz del proyecto, con el venv activado):

    python scripts\\verificar_patrones_criterios.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.issue_tracker.jira_cloud_adapter import JiraCloudAdapter
from application.seguimiento.corpus_punto12 import HU_AMPLIACION
from application.seguimiento.patrones_criterios_v1 import contar_criterios as contar_viejo
from application.seguimiento.patrones_criterios_v2 import contar_criterios as contar_nuevo
from infrastructure.config import cargar_configuracion_jira

_ARCHIVO_CORPUS = Path("punto12") / "punto12_resultado_57hu.csv"
_ARCHIVO_COBERTURA = Path("cobertura_real_punto12.csv")
_ARCHIVO_SALIDA = Path("verificacion_patrones_criterios.csv")

# Las 6 que están a una sola pieza de entrar al corpus. Viven en
# `corpus_punto12.py` para que este portón y los dos scripts que amplían el
# corpus no puedan quedar con listas distintas.
_CANDIDATAS = list(HU_AMPLIACION)

_COLUMNAS = ["hu_key", "grupo", "patron_viejo", "n_viejo",
             "patron_nuevo", "n_nuevo", "veredicto"]


def main() -> None:
    if not _ARCHIVO_CORPUS.exists():
        raise SystemExit(f"Falta {_ARCHIVO_CORPUS.resolve()}.")
    with _ARCHIVO_CORPUS.open("r", newline="", encoding="utf-8") as f:
        corpus = [fila["hu_key"] for fila in csv.DictReader(f)]

    # Línea base intocable: las HU que YA aportan criterios al número calculado.
    base: set[str] = set()
    if _ARCHIVO_COBERTURA.exists():
        with _ARCHIVO_COBERTURA.open("r", newline="", encoding="utf-8") as f:
            base = {fila["hu_key"] for fila in csv.DictReader(f)}
        print(f"Línea base: {len(base)} HU con cobertura ya calculada -- esas no pueden cambiar.")
    else:
        base = set(corpus)
        print("Sin cobertura_real_punto12.csv: se usa el criterio conservador "
              "(cualquier cambio en el corpus bloquea).")

    config = cargar_configuracion_jira()
    tracker = JiraCloudAdapter(
        base_url=config.base_url, email=config.email, api_token=config.api_token
    )

    objetivo = [(h, "corpus") for h in corpus] + [
        (h, "candidata") for h in _CANDIDATAS if h not in corpus
    ]
    print(f"{len(objetivo)} HU a verificar ({len(corpus)} del corpus + "
          f"{len(objetivo) - len(corpus)} candidatas). Solo lectura de Jira.\n")

    filas: list[list] = []
    regresiones: list[str] = []
    recuperadas: list[tuple[str, int]] = []   # necesitaban los patrones nuevos
    sumadas: list[tuple[str, int]] = []       # ya detectaban con los patrones de hoy
    errores: list[str] = []

    try:
        for i, (clave, grupo) in enumerate(objetivo, start=1):
            try:
                descripcion = tracker.obtener_hu(clave).descripcion or ""
            except Exception as exc:  # noqa: BLE001 -- se reporta y se sigue
                print(f"  [{i}/{len(objetivo)}] {clave}: ERROR ({exc!r})")
                errores.append(clave)
                filas.append([clave, grupo, "ERROR", "", "ERROR", "", "ERROR"])
                continue

            pv, cv = contar_viejo(descripcion)
            pn, cn = contar_nuevo(descripcion)

            if (pv, len(cv)) == (pn, len(cn)):
                # Sin cambios. Si ya tenía criterios y no está en la base,
                # entra al corpus igual (nunca se le habían extraído).
                veredicto = "IGUAL"
                if pn != "SIN_PATRON_DETECTADO" and clave not in base:
                    veredicto = "SUMA"
                    sumadas.append((clave, len(cn)))
            elif clave in base:
                # Cambia una HU que SÍ aporta a los 191 criterios: eso invalida
                # el número ya calculado. Bloquea.
                veredicto = "REGRESION"
                regresiones.append(clave)
            elif pv == "SIN_PATRON_DETECTADO":
                # Estaba en cero y ahora tiene criterios: no invalida nada,
                # porque no aportaba nada. Suma.
                veredicto = "RECUPERADA"
                recuperadas.append((clave, len(cn)))
            else:
                # Tenía criterios (aunque no esté en la base) y ahora da otra
                # cosa: eso sí es un cambio de comportamiento. Bloquea.
                veredicto = "REGRESION"
                regresiones.append(clave)

            marca = "  <-- REGRESION" if veredicto == "REGRESION" else ""
            print(f"  [{i}/{len(objetivo)}] {clave:<15} {grupo:<10} "
                  f"{pv} ({len(cv)}) -> {pn} ({len(cn)}){marca}")
            filas.append([clave, grupo, pv, len(cv), pn, len(cn), veredicto])
    finally:
        cerrar = getattr(tracker, "cerrar", None)
        if callable(cerrar):
            cerrar()

    with _ARCHIVO_SALIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(_COLUMNAS)
        w.writerows(filas)
    print(f"\nListo. {_ARCHIVO_SALIDA.resolve()}")

    print("\n" + "=" * 66)
    if regresiones:
        print("*** NO ADOPTAR ***")
        print(f"{len(regresiones)} HU cambian de resultado con los patrones nuevos:")
        for h in regresiones:
            print(f"   {h}")
        print(
            "\nCambiar el conteo de una HU de la LÍNEA BASE invalida la cobertura ya "
            "calculada. Hay que ajustar los patrones y volver a correr esta prueba."
        )
    else:
        print("PRUEBA DE REGRESIÓN SUPERADA")
        print(f"Las {len(base)} HU de la línea base (las que aportan a los criterios "
              "ya calculados) dan exactamente el mismo patrón y el mismo conteo.")
        if sumadas:
            total_s = sum(n for _, n in sumadas)
            print(f"\nYA detectaban con los patrones de HOY, solo faltaba incluirlas "
                  f"({len(sumadas)} HU, {total_s} criterios):")
            for h, n in sumadas:
                print(f"   {h}: {n} criterios")
            print("   -> estas entran sin necesidad de cambiar ningún patrón.")
        if recuperadas:
            total_r = sum(n for _, n in recuperadas)
            print(f"\nRecuperadas POR los patrones nuevos ({len(recuperadas)} HU, "
                  f"{total_r} criterios):")
            for h, n in recuperadas:
                print(f"   {h}: {n} criterios")
        nuevas = len(sumadas) + len(recuperadas)
        total = sum(n for _, n in sumadas) + sum(n for _, n in recuperadas)
        if nuevas:
            print(f"\nCorpus comparable: {len(base)} -> {len(base) + nuevas} HU"
                  f"  |  criterios: +{total}")
        print(
            "\nSiguiente paso si esto está OK: adoptar los patrones en el motor, "
            "regenerar criterios_aceptacion_punto12.csv con las HU nuevas y correr "
            "la cobertura solo sobre las nuevas (2 llamadas por HU)."
        )
    if errores:
        print(f"\nAVISO: {len(errores)} HU no se pudieron traer de Jira: {errores}")


if __name__ == "__main__":
    main()
