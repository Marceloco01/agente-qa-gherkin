"""
Hojas para los dos evaluadores humanos.

Fase 1 (antes de ver cualquier escenario):
    `hoja_criterios_<evaluador>.xlsx` — cada evaluador, por separado, lista los
    criterios de aceptación comprobables de cada historia y marca si la historia
    es comprobable tal como está escrita (SI/NO). Luego ambos concilian en
    `criterios_conciliados.csv` y `comprobabilidad_conciliada.csv`.

Fase 2 (a ciegas):
    `hoja_ciega_<evaluador>.xlsx` — conjuntos de escenarios con un código
    aleatorio que no revela si vienen del agente (C0–C3) o de los casos
    manuales (M). El orden se baraja por evaluador. La correspondencia
    código → fuente queda en `clave_ciega.csv`, que NO se entrega a los
    evaluadores; su hash se escribe en el registro.

Los evaluadores envían sus hojas directamente a la asesora, no al autor.
"""

from __future__ import annotations

import csv
import random
import re
import secrets
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from application.evaluacion.corpus import CasoManual, HistoriaCorpus

AMARILLO = PatternFill("solid", fgColor="FFF2CC")
NEGRITA = Font(bold=True)
SI_NO = '"SI,NO"'


def _hoja(wb, titulo, cabecera, filas, editables=(), anchos=None, validaciones=None):
    ws = wb.create_sheet(titulo)
    ws.append(cabecera)
    for c in ws[1]:
        c.font = NEGRITA
    for f in filas:
        ws.append(f)
    for i, nombre in enumerate(cabecera, start=1):
        letra = ws.cell(1, i).column_letter
        ws.column_dimensions[letra].width = (anchos or {}).get(nombre, 18)
        for fila in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            fila[0].alignment = Alignment(wrap_text=True, vertical="top")
            if nombre in editables:
                fila[0].fill = AMARILLO
    for nombre, formula in (validaciones or {}).items():
        col = ws.cell(1, cabecera.index(nombre) + 1).column_letter
        dv = DataValidation(type="list", formula1=formula, allow_blank=True) if formula.startswith('"') \
            else DataValidation(type="whole", operator="between", formula1="1", formula2="5", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}{max(2, ws.max_row)}")
    ws.freeze_panes = "A2"
    return ws


def _instrucciones(wb, lineas):
    ws = wb.active
    ws.title = "Instrucciones"
    ws.column_dimensions["A"].width = 120
    for l in lineas:
        ws.append([l])
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True)


# --------------------------------------------------------------- Fase 1
def hoja_criterios(historias: list[HistoriaCorpus], destino: Path, evaluador: str, semilla: int) -> Path:
    orden = historias[:]
    random.Random(f"{semilla}-{evaluador}-f1").shuffle(orden)
    wb = Workbook()
    _instrucciones(wb, [
        f"Evaluador: {evaluador}. Trabaje solo; no consulte al otro evaluador ni al autor.",
        "1) Hoja 'Historias': marque 'comprobable' = SI si la historia, tal como está escrita, permite "
        "derivar al menos un resultado esperado verificable sin información externa; NO en otro caso.",
        "2) Hoja 'Criterios': escriba un criterio comprobable por fila (codigo_historia, n, criterio). "
        "Un criterio es una condición observable que un caso de prueba podría confirmar o refutar.",
        "3) Envíe el archivo directamente a la asesora. No lo envíe al autor.",
    ])
    _hoja(wb, "Historias", ["codigo_historia", "titulo", "descripcion", "comprobable", "observacion"],
          [[h.codigo, h.titulo, h.descripcion, None, None] for h in orden],
          editables=("comprobable", "observacion"),
          anchos={"descripcion": 80, "titulo": 30, "observacion": 30},
          validaciones={"comprobable": SI_NO})
    _hoja(wb, "Criterios", ["codigo_historia", "n", "criterio"],
          [[h.codigo, None, None] for h in orden],
          editables=("n", "criterio"), anchos={"criterio": 90})
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


def plantilla_conciliacion_fase1(hoja_a: Path, hoja_b: Path, destino: Path) -> Path:
    """Pone lado a lado lo que listó cada evaluador para que ambos concilien."""
    ha, hb = (pd.read_excel(h, sheet_name=None) for h in (hoja_a, hoja_b))
    wb = Workbook()
    _instrucciones(wb, [
        "Concilien juntos. 'Criterios': una fila por criterio acordado (codigo_historia, criterio_id, criterio). "
        "'Comprobabilidad': completar 'consenso' (SI/NO). Exportar cada hoja como "
        "criterios_conciliados.csv y comprobabilidad_conciliada.csv (o usar scripts/evaluacion/02_hoja_criterios.py --exportar).",
    ])
    filas = []
    for _, r in pd.concat([ha["Criterios"].assign(evaluador="A"), hb["Criterios"].assign(evaluador="B")]).dropna(
            subset=["criterio"]).sort_values(["codigo_historia", "evaluador", "n"]).iterrows():
        filas.append([r["codigo_historia"], r["evaluador"], r["criterio"]])
    _hoja(wb, "Propuestos", ["codigo_historia", "evaluador", "criterio"], filas, anchos={"criterio": 90})
    _hoja(wb, "Criterios", ["codigo_historia", "criterio_id", "criterio"], [],
          editables=("codigo_historia", "criterio_id", "criterio"), anchos={"criterio": 90})
    ca = ha["Historias"].set_index("codigo_historia")["comprobable"]
    cb = hb["Historias"].set_index("codigo_historia")["comprobable"]
    _hoja(wb, "Comprobabilidad", ["codigo_historia", "evaluador_A", "evaluador_B", "consenso"],
          [[c, ca.get(c), cb.get(c), ca.get(c) if ca.get(c) == cb.get(c) else None] for c in sorted(ca.index)],
          editables=("consenso",), validaciones={"consenso": SI_NO})
    wb.save(destino)
    return destino


def exportar_conciliacion_fase1(conciliacion: Path, carpeta: Path) -> tuple[Path, Path]:
    hojas = pd.read_excel(conciliacion, sheet_name=None)
    crit = hojas["Criterios"].dropna(subset=["criterio"])
    comp = hojas["Comprobabilidad"]
    if comp["consenso"].isna().any():
        raise ValueError("Falta el consenso de comprobabilidad en: " +
                         ", ".join(comp.loc[comp["consenso"].isna(), "codigo_historia"].astype(str)))
    if crit["criterio_id"].isna().any():
        raise ValueError("Hay criterios sin criterio_id")
    a, b = carpeta / "criterios_conciliados.csv", carpeta / "comprobabilidad_conciliada.csv"
    crit[["codigo_historia", "criterio_id", "criterio"]].to_csv(a, index=False)
    comp.to_csv(b, index=False)
    return a, b


# --------------------------------------------------------------- Fase 2
def armar_conjuntos(registros: list[dict], manuales: dict[str, list[CasoManual]],
                    historias: list[HistoriaCorpus], corrida: int = 1,
                    configs: tuple[str, ...] = ("C0", "C1", "C2", "C3"),
                    submuestra: int | None = None, semilla: int = 0) -> list[dict]:
    """
    Un conjunto = escenarios de una historia de una sola fuente. Solo entra la
    corrida pre-registrada (por defecto la 1). Si `submuestra` se da, C1–C3
    se evalúan solo en esa cantidad de historias elegidas al azar (C0 y M en
    todas; C2 además en todas las que Vera bloqueó).
    """
    codigos = [h.codigo for h in historias]
    sub = set(codigos)
    if submuestra:
        sub = set(random.Random(f"{semilla}-sub").sample(sorted(codigos), min(submuestra, len(codigos))))
    # C2 en historias que Vera bloqueó (C0, corrida 1) entra siempre: es la única
    # forma de evaluar qué se pierde o se gana con la compuerta.
    bloqueadas = {r["codigo_historia"] for r in registros if r.get("tipo") == "corrida"
                  and r["configuracion"] == "C0" and r["corrida"] == 1 and not r["vera"]["aprobada"]}
    usados = set()
    conjuntos = []
    for r in registros:
        if r.get("tipo") != "corrida" or r["corrida"] != corrida or r["configuracion"] not in configs:
            continue
        if r["configuracion"] != "C0" and r["codigo_historia"] not in sub and not (
                r["configuracion"] == "C2" and r["codigo_historia"] in bloqueadas):
            continue
        if not r["genero"] or not r["escenarios"]:
            continue
        clave = (r["codigo_historia"], r["configuracion"])
        if clave in usados:
            continue
        usados.add(clave)
        conjuntos.append({"codigo_historia": r["codigo_historia"], "fuente": r["configuracion"], "corrida": corrida,
                          "escenarios": [(e["titulo"], e["gherkin"]) for e in r["escenarios"]]})
    for c in codigos:
        if manuales.get(c):
            conjuntos.append({"codigo_historia": c, "fuente": "M", "corrida": None,
                              "escenarios": [(m.titulo, m.gherkin) for m in manuales[c]]})
    return conjuntos


_PASO = re.compile(r"^(Given|When|Then|And|But|\*|Dado|Cuando|Entonces|Y|Pero)\b", re.IGNORECASE)


def normalizar_gherkin(texto: str) -> str:
    """
    Quita pistas de forma que delatarían la fuente sin cambiar el contenido:
    comentarios, etiquetas (@...), líneas vacías y sangrías propias de cada
    herramienta. Los pasos quedan con dos espacios; tablas y docstrings, con cuatro.
    """
    out = []
    for linea in (texto or "").splitlines():
        l = linea.strip()
        if not l or l.startswith("#") or l.startswith("@"):
            continue
        if _PASO.match(l):
            out.append("  " + l)
        elif l.startswith("|") or l.startswith('"""'):
            out.append("    " + l)
        else:
            out.append(l)
    return "\n".join(out)


def _codigo_ciego(usados: set[str]) -> str:
    alfabeto = "ABDEFGHJKLNPQRTUVWXYZ456789"  # sin C, M, S, 0–3: ningún código contiene "C0".."C3" ni "M"
    while True:
        c = "S-" + "".join(secrets.choice(alfabeto) for _ in range(5))
        if c not in usados:
            usados.add(c)
            return c


def hojas_ciegas(conjuntos: list[dict], historias: list[HistoriaCorpus], criterios: pd.DataFrame,
                 carpeta: Path, evaluadores=("A", "B"), semilla: int = 0) -> Path:
    """Escribe una hoja por evaluador y `clave_ciega.csv`. Devuelve la ruta de la clave."""
    carpeta.mkdir(parents=True, exist_ok=True)
    usados: set[str] = set()
    for c in conjuntos:
        c["conjunto"] = _codigo_ciego(usados)
    texto = {h.codigo: h for h in historias}
    crit = criterios.sort_values(["codigo_historia", "criterio_id"])

    for ev in evaluadores:
        rnd = random.Random(f"{semilla}-{ev}-f2")
        orden_hist = sorted({c["codigo_historia"] for c in conjuntos})
        rnd.shuffle(orden_hist)
        por_hist = {h: [c for c in conjuntos if c["codigo_historia"] == h] for h in orden_hist}
        for v in por_hist.values():
            rnd.shuffle(v)
        orden = [c for h in orden_hist for c in por_hist[h]]

        wb = Workbook()
        _instrucciones(wb, [
            f"Evaluador: {ev}. Trabaje solo. No sabe ni debe intentar averiguar de qué fuente viene cada conjunto.",
            "Cobertura: para cada conjunto y cada criterio conciliado, 'cubierto' = SI si al menos un escenario "
            "del conjunto lo verificaría; NO en otro caso.",
            "Escenarios: 'sin_soporte' = SI si el escenario afirma comportamientos, datos, campos o reglas que "
            "no están en la historia (no cuenta si solo concreta un ejemplo razonable); NO en otro caso.",
            "Utilidad: 1 = no sirve; 2 = requiere reescribirlo casi todo; 3 = sirve con cambios importantes; "
            "4 = sirve con cambios menores; 5 = se usaría tal cual. Una nota por conjunto.",
            "Origen percibido (opcional, control del cegamiento): PERSONA, HERRAMIENTA o NO_SE.",
            "Los títulos de los escenarios se omiten y el formato está normalizado para no revelar la fuente.",
            "Envíe el archivo completo directamente a la asesora.",
        ])
        _hoja(wb, "Historias", ["codigo_historia", "titulo", "descripcion"],
              [[h, texto[h].titulo, texto[h].descripcion] for h in orden_hist],
              anchos={"descripcion": 90, "titulo": 30})
        _hoja(wb, "Escenarios", ["codigo_historia", "conjunto", "escenario_n", "gherkin", "sin_soporte"],
              [[c["codigo_historia"], c["conjunto"], i, normalizar_gherkin(g), None]
               for c in orden for i, (_t, g) in enumerate(c["escenarios"], start=1)],
              editables=("sin_soporte",), anchos={"gherkin": 90},
              validaciones={"sin_soporte": SI_NO})
        filas_cob = []
        for c in orden:
            for _, k in crit[crit["codigo_historia"] == c["codigo_historia"]].iterrows():
                filas_cob.append([c["codigo_historia"], c["conjunto"], k["criterio_id"], k["criterio"], None])
        _hoja(wb, "Cobertura", ["codigo_historia", "conjunto", "criterio_id", "criterio", "cubierto"], filas_cob,
              editables=("cubierto",), anchos={"criterio": 70}, validaciones={"cubierto": SI_NO})
        _hoja(wb, "Utilidad", ["codigo_historia", "conjunto", "n_escenarios", "utilidad", "origen_percibido",
                               "comentario"],
              [[c["codigo_historia"], c["conjunto"], len(c["escenarios"]), None, None, None] for c in orden],
              editables=("utilidad", "origen_percibido", "comentario"), anchos={"comentario": 50},
              validaciones={"utilidad": "1-5", "origen_percibido": '"PERSONA,HERRAMIENTA,NO_SE"'})
        wb.save(carpeta / f"hoja_ciega_{ev}.xlsx")

    clave = carpeta / "clave_ciega.csv"
    with clave.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["conjunto", "codigo_historia", "fuente", "corrida", "n_escenarios"])
        for c in sorted(conjuntos, key=lambda c: c["conjunto"]):
            w.writerow([c["conjunto"], c["codigo_historia"], c["fuente"], c["corrida"] or "", len(c["escenarios"])])
    return clave


# --------------------------------------------------------------- Lectura y desacuerdos
_HOJAS = {"Cobertura": ["conjunto", "criterio_id"], "Escenarios": ["conjunto", "escenario_n"],
          "Utilidad": ["conjunto"]}
_VALOR = {"Cobertura": "cubierto", "Escenarios": "sin_soporte", "Utilidad": "utilidad"}


def leer_hoja_ciega(ruta: Path) -> dict[str, pd.DataFrame]:
    wb = load_workbook(ruta, read_only=True, data_only=True)
    out = {}
    for nombre, claves in _HOJAS.items():
        filas = list(wb[nombre].values)
        df = pd.DataFrame(filas[1:], columns=filas[0])
        col = _VALOR[nombre]
        if nombre == "Utilidad":
            df[col] = pd.to_numeric(df[col], errors="coerce")
            vacias = df[col].isna() | ~df[col].between(1, 5)
        else:
            df[col] = df[col].astype(str).str.strip().str.upper().map({"SI": 1, "SÍ": 1, "NO": 0})
            vacias = df[col].isna()
        if vacias.any():
            raise ValueError(f"{ruta.name}/{nombre}: {int(vacias.sum())} filas sin completar o con valor inválido")
        out[nombre] = df
    return out


def desacuerdos(hoja_a: Path, hoja_b: Path, destino: Path) -> int:
    """Lista los juicios binarios en que A y B difieren, para conciliarlos."""
    a, b = leer_hoja_ciega(hoja_a), leer_hoja_ciega(hoja_b)
    wb = Workbook()
    _instrucciones(wb, ["Concilien cada fila y escriban 'consenso' (SI/NO). La utilidad no se concilia: "
                        "se promedian las dos notas."])
    total = 0
    for nombre in ("Cobertura", "Escenarios"):
        claves, col = _HOJAS[nombre], _VALOR[nombre]
        m = a[nombre].merge(b[nombre][claves + [col]], on=claves, suffixes=("_A", "_B"))
        d = m[m[f"{col}_A"] != m[f"{col}_B"]]
        total += len(d)
        extra = "criterio" if nombre == "Cobertura" else "gherkin"
        _hoja(wb, nombre, ["codigo_historia"] + claves + [extra, "A", "B", "consenso"],
              [[r["codigo_historia"], *[r[k] for k in claves], r[extra],
                "SI" if r[f"{col}_A"] else "NO", "SI" if r[f"{col}_B"] else "NO", None] for _, r in d.iterrows()],
              editables=("consenso",), anchos={extra: 80}, validaciones={"consenso": SI_NO})
    wb.save(destino)
    return total


def leer_desacuerdos(ruta: Path) -> dict[str, pd.DataFrame]:
    out = {}
    for nombre in ("Cobertura", "Escenarios"):
        df = pd.read_excel(ruta, sheet_name=nombre)
        df["consenso"] = df["consenso"].astype(str).str.strip().str.upper().map({"SI": 1, "SÍ": 1, "NO": 0})
        if df["consenso"].isna().any():
            raise ValueError(f"{ruta.name}/{nombre}: hay desacuerdos sin consenso")
        out[nombre] = df
    return out
