"""
Análisis pre-registrado de la evaluación técnica. Lo ejecuta la asesora con
las hojas que le enviaron directamente los evaluadores.

Entradas: registro de corridas (JSONL encadenado), clave_ciega.csv, las dos
hojas ciegas completadas, desacuerdos conciliados, criterios conciliados,
comprobabilidad (hojas de fase 1 de cada evaluador + consenso) y
casos_manuales.csv.

Unidad de análisis: la historia. Toda comparación es pareada por historia.

Métricas por historia y fuente (corrida 1):
    cobertura       criterios cubiertos / criterios conciliados (consenso)
    sin_soporte     escenarios sin soporte / escenarios (consenso)
    utilidad        promedio de las dos notas 1–5
    validez         escenarios aceptados por el parser oficial / escenarios
Estabilidad (automática, 3 corridas): DE del n.º de escenarios y Jaccard medio
entre pares de corridas sobre el conjunto de tokens.

Comparaciones: C0 frente a M, C1, C2 y C3 en cobertura, sin_soporte y
utilidad. Wilcoxon de rangos con signo (pareado), correlación biserial de
rangos, IC 95 % bootstrap por historia (2000 réplicas) de la diferencia media,
Holm sobre las 12 pruebas. Población principal: historias aprobadas por Vera
en C0, corrida 1. C2 se reporta además en las historias bloqueadas.
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from application.evaluacion import registro as reg
from application.evaluacion.hojas import leer_desacuerdos, leer_hoja_ciega

METRICAS = ("cobertura", "sin_soporte", "utilidad")
COMPARACIONES = ("M", "C1", "C2", "C3")
_TOKEN = re.compile(r"\w+", re.UNICODE)


# ----------------------------------------------------------------- estadística
def kappa(a, b, ponderado: bool = False, categorias=None) -> float:
    """Kappa de Cohen; con `ponderado` usa pesos cuadráticos (escala ordinal)."""
    a, b = np.asarray(a), np.asarray(b)
    cats = np.array(sorted(set(categorias or []) | set(a.tolist()) | set(b.tolist())))
    k = len(cats)
    if k < 2:
        return 1.0
    idx = {c: i for i, c in enumerate(cats)}
    obs = np.zeros((k, k))
    for x, y in zip(a, b):
        obs[idx[x], idx[y]] += 1
    obs /= obs.sum()
    esp = np.outer(obs.sum(1), obs.sum(0))
    i, j = np.indices((k, k))
    w = ((i - j) / (k - 1)) ** 2 if ponderado else (i != j).astype(float)
    den = (w * esp).sum()
    return float(1 - (w * obs).sum() / den) if den > 0 else 1.0


def biserial_rangos(d: np.ndarray) -> float:
    """Correlación biserial de rangos para muestras pareadas (Kerby, 2014)."""
    d = d[d != 0]
    if len(d) == 0:
        return 0.0
    r = stats.rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def bootstrap_ic(d: np.ndarray, reps: int = 2000, semilla: int = 20261130) -> tuple[float, float]:
    """IC 95 % percentil de la media remuestreando historias (conglomerado = historia)."""
    rng = np.random.default_rng(semilla)
    medias = rng.choice(d, size=(reps, len(d)), replace=True).mean(axis=1)
    return float(np.percentile(medias, 2.5)), float(np.percentile(medias, 97.5))


def holm(p: list[float]) -> list[float]:
    orden = np.argsort(p)
    m = len(p)
    aj = np.empty(m)
    acumulado = 0.0
    for rango, i in enumerate(orden):
        acumulado = max(acumulado, min(1.0, (m - rango) * p[i]))
        aj[i] = acumulado
    return aj.tolist()


def auc(puntajes_pos, puntajes_neg) -> float:
    """AUC (Mann–Whitney): probabilidad de que un positivo puntúe más que un negativo."""
    if not len(puntajes_pos) or not len(puntajes_neg):
        return float("nan")
    u = stats.mannwhitneyu(puntajes_pos, puntajes_neg, alternative="two-sided").statistic
    return float(u / (len(puntajes_pos) * len(puntajes_neg)))


def jaccard_tokens(a: str, b: str) -> float:
    ta, tb = set(_TOKEN.findall(a.lower())), set(_TOKEN.findall(b.lower()))
    return len(ta & tb) / len(ta | tb) if ta | tb else 1.0


def _p(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 4)


# ----------------------------------------------------------------- carga
def _corridas(ruta_registro: Path) -> list[dict]:
    ok, msg = reg.verificar_cadena(ruta_registro)
    if not ok:
        raise ValueError(f"El registro no pasa la verificación: {msg}")
    return [r for r in reg.leer(ruta_registro) if r.get("tipo") == "corrida"]


def _consenso(a: pd.DataFrame, b: pd.DataFrame, conc: pd.DataFrame, claves: list[str], col: str) -> pd.DataFrame:
    m = a.merge(b[claves + [col]], on=claves, suffixes=("_A", "_B"))
    if len(m) != len(a) or len(m) != len(b):
        raise ValueError("Las hojas de los evaluadores no tienen las mismas filas")
    m["consenso"] = np.where(m[f"{col}_A"] == m[f"{col}_B"], m[f"{col}_A"], np.nan)
    if len(conc):
        c = conc[claves + ["consenso"]].rename(columns={"consenso": "_c"})
        m = m.merge(c, on=claves, how="left")
        m["consenso"] = m["consenso"].fillna(m["_c"])
        m = m.drop(columns="_c")
    if m["consenso"].isna().any():
        raise ValueError(f"{int(m['consenso'].isna().sum())} desacuerdos sin conciliar en '{col}'")
    return m


# ----------------------------------------------------------------- análisis
def analizar(ruta_registro: Path, clave_ciega: Path, hoja_a: Path, hoja_b: Path, desacuerdos_conciliados: Path,
             comprobabilidad: Path, casos_manuales: Path, validez=None, reps: int = 2000) -> dict:
    """
    `validez(gherkin) -> (bool, motivo)`; por defecto el parser oficial.
    `comprobabilidad`: CSV con codigo_historia, evaluador_A, evaluador_B, consenso (SI/NO).
    """
    if validez is None:
        from application.evaluacion.gherkin_validez import _parser, es_valido
        parser = _parser()
        validez = lambda g: es_valido(g, parser)  # noqa: E731

    corridas = _corridas(ruta_registro)
    clave = pd.read_csv(clave_ciega, dtype={"corrida": "string"})
    a, b = leer_hoja_ciega(hoja_a), leer_hoja_ciega(hoja_b)
    dz = leer_desacuerdos(desacuerdos_conciliados)
    cifras: dict = {"hash_registro": reg.hash_final(ruta_registro), "hash_clave_ciega": reg.hash_archivo(clave_ciega)}

    # --- concordancia entre evaluadores (juicios independientes, antes de conciliar)
    def _k(nombre, claves, col, ponderado=False, cats=None):
        m = a[nombre].merge(b[nombre][claves + [col]], on=claves, suffixes=("_A", "_B"))
        return {"n": len(m), "acuerdo": _p((m[f"{col}_A"] == m[f"{col}_B"]).mean()),
                "kappa": _p(kappa(m[f"{col}_A"], m[f"{col}_B"], ponderado, cats))}
    cifras["concordancia"] = {
        "cobertura": _k("Cobertura", ["conjunto", "criterio_id"], "cubierto"),
        "sin_soporte": _k("Escenarios", ["conjunto", "escenario_n"], "sin_soporte"),
        "utilidad_kappa_ponderado": _k("Utilidad", ["conjunto"], "utilidad", True, [1, 2, 3, 4, 5]),
    }

    # --- métricas por conjunto
    cob = _consenso(a["Cobertura"], b["Cobertura"], dz["Cobertura"], ["conjunto", "criterio_id"], "cubierto")
    esc = _consenso(a["Escenarios"], b["Escenarios"], dz["Escenarios"], ["conjunto", "escenario_n"], "sin_soporte")
    uti = a["Utilidad"].merge(b["Utilidad"][["conjunto", "utilidad"]], on="conjunto", suffixes=("_A", "_B"))
    por_conj = (clave.set_index("conjunto")
                .join(cob.groupby("conjunto")["consenso"].mean().rename("cobertura"))
                .join(esc.groupby("conjunto")["consenso"].mean().rename("sin_soporte"))
                .join(uti.set_index("conjunto")[["utilidad_A", "utilidad_B"]].mean(axis=1).rename("utilidad"))
                .reset_index())

    # --- validez sintáctica (automática) de M y de la corrida 1 de cada configuración
    manuales = pd.read_csv(casos_manuales)
    filas_val = [{"codigo_historia": r.codigo_historia, "fuente": "M", "valido": validez(r.gherkin)[0]}
                 for r in manuales.itertuples()]
    for r in corridas:
        if r["corrida"] == 1:
            filas_val += [{"codigo_historia": r["codigo_historia"], "fuente": r["configuracion"],
                           "valido": validez(e["gherkin"])[0]} for e in r["escenarios"]]
    val = pd.DataFrame(filas_val)
    val_hist = val.groupby(["codigo_historia", "fuente"])["valido"].mean().rename("validez").reset_index()
    por_conj = por_conj.merge(val_hist, on=["codigo_historia", "fuente"], how="left")
    # --- control del cegamiento: ¿los evaluadores adivinan la fuente?
    ceg = {}
    for ev, hoja in (("A", a), ("B", b)):
        u = hoja["Utilidad"].merge(clave[["conjunto", "fuente"]], on="conjunto")
        if "origen_percibido" in u:
            u = u.assign(op=u["origen_percibido"].astype(str).str.strip().str.upper())
            u = u[u["op"].isin(["PERSONA", "HERRAMIENTA", "NO_SE"])]
            if len(u):
                real = np.where(u["fuente"] == "M", "PERSONA", "HERRAMIENTA")
                ceg[ev] = {"respondidos": int(len(u)), "no_se": _p((u["op"] == "NO_SE").mean()),
                           "aciertos": _p((u["op"].to_numpy() == real).mean())}
    cifras["cegamiento"] = ceg
    cifras["validez_global"] = {f: {"escenarios": int(len(g)), "validos": int(g["valido"].sum()),
                                    "proporcion": _p(g["valido"].mean())}
                                for f, g in val.groupby("fuente")}

    # --- población: decisión de Vera en C0, corrida 1
    vera_c0 = {r["codigo_historia"]: r["vera"] for r in corridas if r["configuracion"] == "C0" and r["corrida"] == 1}
    aprobadas = {c for c, v in vera_c0.items() if v["aprobada"]}
    bloqueadas = set(vera_c0) - aprobadas
    cifras["poblacion"] = {"historias": len(vera_c0), "aprobadas_vera": len(aprobadas),
                           "bloqueadas_vera": len(bloqueadas)}

    # --- comparaciones pareadas
    ancho = por_conj.pivot_table(index="codigo_historia", columns="fuente", values=list(METRICAS))
    filas, pvals = [], []
    for metrica in METRICAS:
        for otra in COMPARACIONES:
            for pob, conjunto in (("aprobadas", aprobadas), ("bloqueadas", bloqueadas)):
                if pob == "bloqueadas" and otra != "C2":
                    continue
                if pob == "bloqueadas":  # en bloqueadas solo existe C2 (C0 no generó): se compara C2 con M
                    x_col, y_col = (metrica, "C2"), (metrica, "M")
                else:
                    x_col, y_col = (metrica, "C0"), (metrica, otra)
                if x_col not in ancho or y_col not in ancho:
                    continue
                sub = ancho.loc[ancho.index.isin(conjunto), [x_col, y_col]].dropna()
                d = (sub[x_col] - sub[y_col]).to_numpy()
                fila = {"metrica": metrica, "comparacion": f"{x_col[1]} - {y_col[1]}", "poblacion": pob,
                        "n_pares": int(len(d)),
                        "media_x": _p(sub[x_col].mean()), "media_y": _p(sub[y_col].mean()),
                        "mediana_x": _p(sub[x_col].median()), "mediana_y": _p(sub[y_col].median())}
                if len(d) >= 2 and np.any(d != 0):
                    fila["p"] = float(stats.wilcoxon(d, zero_method="wilcox").pvalue)
                    fila["biserial_rangos"] = _p(biserial_rangos(d))
                    lo, hi = bootstrap_ic(d, reps)
                    fila["dif_media"], fila["ic95"] = _p(d.mean()), [_p(lo), _p(hi)]
                elif len(d) >= 2:  # todas las diferencias son cero: la prueba cuenta en Holm con p = 1
                    fila["p"], fila["biserial_rangos"] = 1.0, 0.0
                    fila["dif_media"], fila["ic95"] = 0.0, [0.0, 0.0]
                else:
                    fila["p"], fila["biserial_rangos"] = None, None
                    fila["dif_media"], fila["ic95"] = _p(d.mean()) if len(d) else None, None
                filas.append(fila)
                if pob == "aprobadas" and fila["p"] is not None:
                    pvals.append((len(filas) - 1, fila["p"]))
    for (i, _), pa in zip(pvals, holm([p for _, p in pvals])):
        filas[i]["p_holm"] = _p(pa)
    for f in filas:
        f["p"] = _p(f["p"])
    cifras["comparaciones"] = filas
    cifras["descriptivos"] = {
        f: {m: {"n": int(g[m].notna().sum()), "media": _p(g[m].mean()), "mediana": _p(g[m].median()),
                "q1": _p(g[m].quantile(.25)), "q3": _p(g[m].quantile(.75))} for m in (*METRICAS, "validez")}
        for f, g in por_conj[por_conj["codigo_historia"].isin(aprobadas)].groupby("fuente")}

    # --- Vera frente al consenso de comprobabilidad (positivo = NO comprobable)
    comp = pd.read_csv(comprobabilidad)
    for c in ("evaluador_A", "evaluador_B", "consenso"):
        comp[c] = comp[c].astype(str).str.strip().str.upper().map({"SI": 1, "SÍ": 1, "NO": 0})
    comp = comp[comp["codigo_historia"].isin(vera_c0)]
    no_comp = comp.loc[comp["consenso"] == 0, "codigo_historia"]
    si_comp = comp.loc[comp["consenso"] == 1, "codigo_historia"]
    bloq = lambda c: not vera_c0[c]["aprobada"]  # noqa: E731
    riesgo = lambda c: 101 if vera_c0[c]["score"] is None else 100 - vera_c0[c]["score"]  # noqa: E731
    cifras["vera"] = {
        "kappa_comprobabilidad_evaluadores": _p(kappa(comp["evaluador_A"], comp["evaluador_B"])),
        "no_comprobables": int(len(no_comp)), "comprobables": int(len(si_comp)),
        "sensibilidad": _p(np.mean([bloq(c) for c in no_comp])) if len(no_comp) else None,
        "especificidad": _p(np.mean([not bloq(c) for c in si_comp])) if len(si_comp) else None,
        "auc_score": _p(auc([riesgo(c) for c in no_comp], [riesgo(c) for c in si_comp])),
        "kappa_vera_consenso": _p(kappa([0 if bloq(c) else 1 for c in comp["codigo_historia"]], comp["consenso"])),
        "bloqueos_por_imagen": int(sum(vera_c0[c]["depende_de_imagen"] for c in vera_c0)),
    }

    # --- verificación de alucinación (C0, corrida 1) frente al consenso sin_soporte
    marca = {(r["codigo_historia"], i): bool(e["alucinacion_detectada"])
             for r in corridas if r["configuracion"] == "C0" and r["corrida"] == 1
             for i, e in enumerate(r["escenarios"], start=1)}
    e0 = esc.merge(clave[["conjunto", "fuente"]], on="conjunto")
    e0 = e0[e0["fuente"] == "C0"]
    e0["marcado"] = [marca.get((h, int(n)), False) for h, n in zip(e0["codigo_historia"], e0["escenario_n"])]
    pos, neg = e0[e0["consenso"] == 1], e0[e0["consenso"] == 0]
    cifras["verificacion"] = {
        "escenarios": int(len(e0)), "sin_soporte_consenso": int(len(pos)),
        "sensibilidad": _p(pos["marcado"].mean()) if len(pos) else None,
        "falsas_alarmas": _p(neg["marcado"].mean()) if len(neg) else None,
        "no_disponibles": int(sum(r["verificaciones_no_disponibles"] for r in corridas
                                  if r["configuracion"] == "C0" and r["corrida"] == 1)),
    }

    # --- estabilidad (automática, todas las corridas)
    est = {}
    for cfg in ("C0", "C1", "C2", "C3"):
        de, jac = [], []
        hist = {r["codigo_historia"] for r in corridas if r["configuracion"] == cfg}
        for h in hist:
            rs = [r for r in corridas if r["configuracion"] == cfg and r["codigo_historia"] == h and r["genero"]]
            if len(rs) < 2:
                continue
            de.append(float(np.std([len(r["escenarios"]) for r in rs], ddof=1)))
            textos = ["\n".join(e["gherkin"] for e in r["escenarios"]) for r in rs]
            jac.append(np.mean([jaccard_tokens(x, y) for x, y in itertools.combinations(textos, 2)]))
        est[cfg] = {"historias": len(de), "de_n_escenarios_mediana": _p(np.median(de)) if de else None,
                    "jaccard_medio": _p(np.mean(jac)) if jac else None}
    cifras["estabilidad"] = est

    # --- latencia por configuración (corridas que generaron)
    lat = {}
    for cfg in ("C0", "C1", "C2", "C3"):
        t = [r["tiempos_s"]["total"] for r in corridas if r["configuracion"] == cfg and r["genero"]]
        if t:
            lat[cfg] = {"n": len(t), "mediana_s": _p(np.median(t)),
                        "q1_s": _p(np.percentile(t, 25)), "q3_s": _p(np.percentile(t, 75))}
    cifras["latencia"] = lat
    cifras["fuga"] = {"casos_propios_descartados": int(sum(r.get("descartados_por_fuga", 0) for r in corridas))}
    cifras["incidencias"] = {
        "corridas": len(corridas),
        "rag_no_disponible": int(sum(r.get("rag_disponible") is False for r in corridas)),
        "verificaciones_no_disponibles": int(sum(r.get("verificaciones_no_disponibles", 0) for r in corridas)),
    }
    return cifras


# ----------------------------------------------------------------- salida
def tablas_markdown(c: dict) -> str:
    L = ["# Cifras para el artículo (generado por scripts/evaluacion/04_analizar.py)", "",
         f"Hash final del registro: `{c['hash_registro']}`  ", f"Hash de la clave ciega: `{c['hash_clave_ciega']}`", "",
         "## Población", "", f"Historias: {c['poblacion']['historias']}; aprobadas por Vera: "
         f"{c['poblacion']['aprobadas_vera']}; bloqueadas: {c['poblacion']['bloqueadas_vera']}.", "",
         "## Concordancia entre evaluadores", "", "| Juicio | n | Acuerdo | κ |", "|---|---|---|---|"]
    for k, v in c["concordancia"].items():
        L.append(f"| {k} | {v['n']} | {v['acuerdo']} | {v['kappa']} |")
    L += ["", "## Comparaciones pareadas por historia", "",
          "| Métrica | Comparación | Población | n | Media x | Media y | Dif. media [IC 95 %] | r_rb | p | p Holm |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for f in c["comparaciones"]:
        ic = f"{f['dif_media']} [{f['ic95'][0]}, {f['ic95'][1]}]" if f.get("ic95") else f"{f['dif_media']}"
        L.append(f"| {f['metrica']} | {f['comparacion']} | {f['poblacion']} | {f['n_pares']} | {f['media_x']} | "
                 f"{f['media_y']} | {ic} | {f['biserial_rangos']} | {f['p']} | {f.get('p_holm', '—')} |")
    L += ["", "## Validez sintáctica (parser oficial de Cucumber)", "", "| Fuente | Escenarios | Válidos | Proporción |",
          "|---|---|---|---|"]
    for k, v in sorted(c["validez_global"].items()):
        L.append(f"| {k} | {v['escenarios']} | {v['validos']} | {v['proporcion']} |")
    if c.get("cegamiento"):
        L += ["", "## Control del cegamiento (origen percibido)", ""] + [
            f"- Evaluador {k}: {v['respondidos']} respuestas; aciertos {v['aciertos']}; NO_SE {v['no_se']}"
            for k, v in c["cegamiento"].items()]
    L += ["", "## Vera", ""] + [f"- {k}: {v}" for k, v in c["vera"].items()]
    L += ["", "## Verificación de alucinación (C0)", ""] + [f"- {k}: {v}" for k, v in c["verificacion"].items()]
    L += ["", "## Estabilidad (3 corridas)", "", "| Config. | Historias | DE n.º escenarios (mediana) | Jaccard medio |",
          "|---|---|---|---|"]
    for k, v in c["estabilidad"].items():
        L.append(f"| {k} | {v['historias']} | {v['de_n_escenarios_mediana']} | {v['jaccard_medio']} |")
    L += ["", "## Latencia", "", "| Config. | n | Mediana (s) | RIC (s) |", "|---|---|---|---|"]
    for k, v in c["latencia"].items():
        L.append(f"| {k} | {v['n']} | {v['mediana_s']} | {v['q1_s']}–{v['q3_s']} |")
    L += ["", f"Casos propios descartados por el control de fuga: {c['fuga']['casos_propios_descartados']}",
          f"Corridas: {c['incidencias']['corridas']}; con RAG no disponible: {c['incidencias']['rag_no_disponible']}; "
          f"verificaciones no disponibles: {c['incidencias']['verificaciones_no_disponibles']}", ""]
    return "\n".join(L)


def guardar(cifras: dict, carpeta: Path) -> tuple[Path, Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    j, m = carpeta / "cifras_articulo.json", carpeta / "tablas_articulo.md"
    j.write_text(json.dumps(cifras, ensure_ascii=False, indent=2), encoding="utf-8")
    m.write_text(tablas_markdown(cifras), encoding="utf-8")
    return j, m
