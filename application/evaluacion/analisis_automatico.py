"""
Análisis automático de la evaluación técnica (sin evaluadores humanos).

Calcula, a partir del registro de corridas encadenado y, si se entrega, de los
casos manuales históricos, solo medidas que no requieren juicio humano:

- población: historias, corridas, errores, bloqueos del filtro de imágenes,
  decisiones y puntajes de Vera, y su consistencia entre evaluaciones;
- por configuración (corrida 1): escenarios por historia, validez con el
  parser oficial de Cucumber, tipo de cobertura declarado por Gio, escenarios
  marcados por la verificación y verificaciones no disponibles;
- recuperación: similitud de los casos recuperados, casos propios descartados
  por el control de fuga, corridas sin RAG;
- solapamiento léxico con los casos manuales (indicador automático de cercanía
  al trabajo del analista; NO es cobertura de criterios);
- estabilidad entre las corridas y latencia por etapa;
- comparaciones pareadas por historia fijadas antes de generar:
      C0 vs C1 en validez, n.º de escenarios, proporción marcada y solapamiento;
      C0 vs C3 en validez, n.º de escenarios y solapamiento;
  Wilcoxon de rangos con signo, biserial de rangos, IC 95 % bootstrap por
  historia y Holm sobre las 7 pruebas. Población: historias aprobadas por Vera
  en la corrida 1 de C0 que generaron en ambas configuraciones.
- C2 en las historias que Vera bloqueó: descriptivo.

Unidad de análisis: la historia. Toda cifra sale de este módulo sin edición.
"""

from __future__ import annotations

import itertools
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from application.evaluacion import registro as reg
from application.evaluacion.analisis import _p, biserial_rangos, bootstrap_ic, holm, jaccard_tokens

CONFIGS = ("C0", "C1", "C2", "C3")
COMPARACIONES = (
    ("C1", "validez"), ("C1", "n_escenarios"), ("C1", "marcados"), ("C1", "solapamiento"),
    ("C3", "validez"), ("C3", "n_escenarios"), ("C3", "solapamiento"),
)


def _resumen(x) -> dict:
    x = [v for v in x if v is not None and not (isinstance(v, float) and np.isnan(v))]
    if not x:
        return {"n": 0, "mediana": None, "q1": None, "q3": None, "media": None}
    a = np.asarray(x, dtype=float)
    return {"n": int(len(a)), "mediana": _p(np.median(a)), "q1": _p(np.percentile(a, 25)),
            "q3": _p(np.percentile(a, 75)), "media": _p(a.mean())}


def solapamiento(escenarios: list[str], manuales: list[str]) -> float | None:
    """Media, sobre los casos manuales, del mayor Jaccard de tokens con algún escenario generado."""
    if not manuales or not escenarios:
        return None
    return float(np.mean([max(jaccard_tokens(m, e) for e in escenarios) for m in manuales]))


def _wilcoxon(d: np.ndarray) -> float:
    if len(d) == 0:
        return float("nan")
    if np.all(d == 0):
        return 1.0
    return float(stats.wilcoxon(d, zero_method="wilcox", alternative="two-sided").pvalue)


def analizar_automatico(ruta_registro: Path, casos_manuales: Path | None = None, validez=None,
                        reps: int = 2000) -> tuple[dict, pd.DataFrame]:
    """Devuelve (cifras, tabla por historia y configuración sin texto de las historias)."""
    ok, msg = reg.verificar_cadena(ruta_registro)
    if not ok:
        raise ValueError(f"El registro no pasa la verificación: {msg}")
    todos = reg.leer(ruta_registro)
    corridas = [r for r in todos if r.get("tipo") == "corrida"]
    errores = [r for r in todos if r.get("tipo") == "error"]
    inicio = next((r for r in todos if r.get("tipo") == "inicio"), {})
    if not corridas:
        raise ValueError("El registro no tiene corridas.")

    if validez is None:
        from application.evaluacion.gherkin_validez import _parser, es_valido
        parser = _parser()
        validez = lambda g: es_valido(g, parser)  # noqa: E731

    manuales: dict[str, list[str]] = {}
    manuales_para_validez: list[str] = []
    cabeceras_reconstruidas = 0
    if casos_manuales is not None:
        from application.evaluacion.corpus import leer_casos_manuales
        from application.evaluacion.gherkin_validez import armar_caso_manual
        leidos = leer_casos_manuales(casos_manuales)
        # El solapamiento léxico usa los pasos tal como están en Xray (sin cambios desde v1.2.0).
        manuales = {k: [c.gherkin for c in v] for k, v in leidos.items()}
        # La validez reconstruye la cabecera "Scenario: <título>" que Xray guarda aparte (v1.2.1).
        for v in leidos.values():
            for c in v:
                texto, rec = armar_caso_manual(c.titulo, c.gherkin)
                manuales_para_validez.append(texto)
                cabeceras_reconstruidas += rec

    cifras: dict = {
        "hash_registro": reg.hash_final(ruta_registro),
        "inicio": {k: inicio.get(k) for k in ("sha256_corpus", "sha256_codigo", "configs", "corridas",
                                               "semilla", "n_historias", "modelo", "ollama", "umbral_vera")},
    }

    # ------------------------------------------------------------ tabla por historia
    filas = []
    for r in corridas:
        esc = r.get("escenarios", [])
        textos = [e["gherkin"] for e in esc]
        val = [bool(validez(t)[0]) for t in textos]
        filas.append({
            "codigo_historia": r["codigo_historia"], "configuracion": r["configuracion"], "corrida": r["corrida"],
            "vera_aprobada": r["vera"]["aprobada"], "vera_imagen": r["vera"]["depende_de_imagen"],
            "vera_score": r["vera"]["score"], "genero": r["genero"],
            "n_escenarios": len(esc) if r["genero"] else None,
            "validez": float(np.mean(val)) if val else None,
            "n_validos": int(sum(val)),
            "marcados": (float(np.mean([bool(e["alucinacion_detectada"]) for e in esc]))
                         if esc and r["configuracion"] != "C3" else None),
            "n_marcados": int(sum(bool(e["alucinacion_detectada"]) for e in esc)),
            "verif_no_disponibles": r.get("verificaciones_no_disponibles", 0),
            "tipos": dict(Counter(e.get("tipo_cobertura") for e in esc)),
            "solapamiento": solapamiento(textos, manuales.get(r["codigo_historia"], [])) if manuales else None,
            "similitud_recuperada_media": (float(np.mean([c["similitud"] for c in r.get("casos_recuperados", [])]))
                                           if r.get("casos_recuperados") else None),
            "descartados_por_fuga": r.get("descartados_por_fuga", 0),
            "rag_disponible": r.get("rag_disponible"),
            "t_vera": r["tiempos_s"].get("vera"),
            "t_gen": r["tiempos_s"].get("generacion_y_verificacion"),
            "t_total": r["tiempos_s"].get("total"),
        })
    df = pd.DataFrame(filas)
    c1 = df[df.corrida == 1]
    base = c1[c1.configuracion == "C0"].set_index("codigo_historia")

    # ------------------------------------------------------------ población y Vera
    historias = sorted(df.codigo_historia.unique())
    imagen = base[base.vera_imagen]
    con_puntaje = base[~base.vera_imagen]
    consistencia = []
    de_score = []
    for h, g in df.groupby("codigo_historia"):
        dec = g.vera_aprobada.tolist()
        consistencia.append(max(dec.count(True), dec.count(False)) / len(dec))
        s = g.loc[~g.vera_imagen, "vera_score"].dropna().astype(float)
        if len(s) >= 2:
            de_score.append(float(s.std(ddof=1)))
    cifras["poblacion"] = {
        "historias": len(historias),
        "corridas": int(len(corridas)),
        "corridas_con_error": int(len(errores)),
        "bloqueadas_por_imagen": int(len(imagen)),
        "aprobadas_vera": int(base.vera_aprobada.sum()),
        "bloqueadas_vera": int((~base.vera_aprobada).sum()),
        "umbral": inicio.get("umbral_vera"),
        "puntaje_vera": _resumen(con_puntaje.vera_score.astype(float).tolist()),
        "vera_decision_unanime": int(sum(c == 1.0 for c in consistencia)),
        "vera_acuerdo_medio": _p(np.mean(consistencia)),
        "vera_de_puntaje_mediana": _p(np.median(de_score)) if de_score else None,
        "casos_manuales_por_historia": _resumen([len(manuales.get(h, [])) for h in historias]) if manuales else None,
    }

    # ------------------------------------------------------------ por configuración (corrida 1)
    por_cfg = {}
    for cfg in CONFIGS:
        g = c1[(c1.configuracion == cfg) & c1.genero.astype(bool)]
        tipos = Counter()
        for t in g.tipos:
            tipos.update(t)
        total_esc = int(g.n_escenarios.fillna(0).sum())
        por_cfg[cfg] = {
            "historias_que_generaron": int(len(g)),
            "escenarios": total_esc,
            "escenarios_por_historia": _resumen(g.n_escenarios.tolist()),
            "validos": int(g.n_validos.sum()),
            "validez_global": _p(g.n_validos.sum() / total_esc) if total_esc else None,
            "validez_por_historia": _resumen(g.validez.tolist()),
            "marcados": int(g.n_marcados.sum()) if cfg != "C3" else None,
            "marcados_global": _p(g.n_marcados.sum() / total_esc) if total_esc and cfg != "C3" else None,
            "verificaciones_no_disponibles": int(g.verif_no_disponibles.sum()),
            "tipo_cobertura": {k or "sin_tipo": int(v) for k, v in tipos.items()},
            "solapamiento_por_historia": _resumen(g.solapamiento.tolist()) if manuales else None,
        }
    if manuales:
        val_m = [bool(validez(t)[0]) for t in manuales_para_validez]
        por_cfg["M"] = {
            "escenarios": len(val_m),
            "escenarios_por_historia": _resumen([len(manuales.get(h, [])) for h in historias]),
            "validos": int(sum(val_m)), "validez_global": _p(np.mean(val_m)) if val_m else None,
            "cabeceras_reconstruidas": int(cabeceras_reconstruidas),
        }
    cifras["por_configuracion"] = por_cfg

    # ------------------------------------------------------------ recuperación y fuga
    rc = df[df.configuracion.isin(["C0", "C2", "C3"])]
    cifras["recuperacion"] = {
        "similitud_media_por_corrida": _resumen(rc.similitud_recuperada_media.tolist()),
        "casos_propios_descartados": int(df.descartados_por_fuga.sum()),
        "corridas_con_descartes": int((df.descartados_por_fuga > 0).sum()),
        "corridas_sin_rag": int((df.rag_disponible == False).sum()),  # noqa: E712
    }

    # ------------------------------------------------------------ estabilidad
    est = {}
    for cfg in CONFIGS:
        de, jac = [], []
        sub = [r for r in corridas if r["configuracion"] == cfg and r["genero"]]
        for h in {r["codigo_historia"] for r in sub}:
            rs = [r for r in sub if r["codigo_historia"] == h]
            if len(rs) < 2:
                continue
            de.append(float(np.std([len(r["escenarios"]) for r in rs], ddof=1)))
            textos = ["\n".join(e["gherkin"] for e in r["escenarios"]) for r in rs]
            jac.append(float(np.mean([jaccard_tokens(x, y) for x, y in itertools.combinations(textos, 2)])))
        est[cfg] = {"historias": len(de), "de_n_escenarios": _resumen(de), "jaccard": _resumen(jac)}
    cifras["estabilidad"] = est

    # ------------------------------------------------------------ latencia
    lat = {}
    for cfg in CONFIGS:
        g = df[(df.configuracion == cfg) & df.genero.astype(bool)]
        lat[cfg] = {"total_s": _resumen(g.t_total.tolist()), "vera_s": _resumen(g.t_vera.tolist()),
                    "generacion_y_verificacion_s": _resumen(g.t_gen.tolist())}
    bl = df[~df.genero.astype(bool)]
    lat["bloqueadas_solo_vera_s"] = _resumen(bl.t_total.tolist())
    cifras["latencia"] = lat

    # ------------------------------------------------------------ comparaciones pareadas
    aprobadas = set(base.index[base.vera_aprobada & base.genero.astype(bool)])
    comps = []
    for otra, m in COMPARACIONES:
        if m == "solapamiento" and not manuales:
            continue
        x = c1[(c1.configuracion == "C0")].set_index("codigo_historia")[m]
        y = c1[(c1.configuracion == otra)].set_index("codigo_historia")[m]
        hs = sorted(h for h in aprobadas if h in y.index and pd.notna(x.get(h)) and pd.notna(y.get(h)))
        xv = np.array([float(x[h]) for h in hs])
        yv = np.array([float(y[h]) for h in hs])
        d = xv - yv
        ic = bootstrap_ic(d, reps=reps) if len(d) else (None, None)
        comps.append({"metrica": m, "comparacion": f"C0 vs {otra}", "n": len(hs),
                      "media_C0": _p(xv.mean()) if len(xv) else None, "media_otra": _p(yv.mean()) if len(yv) else None,
                      "dif_media": _p(d.mean()) if len(d) else None, "ic95": [_p(ic[0]), _p(ic[1])],
                      "r_rb": _p(biserial_rangos(d)) if len(d) else None, "p": _wilcoxon(d)})
    pv = [c["p"] if not np.isnan(c["p"]) else 1.0 for c in comps]
    for c, a in zip(comps, holm(pv) if pv else []):
        c["p"], c["p_holm"] = _p(c["p"]), _p(a)
    cifras["comparaciones"] = comps

    # ------------------------------------------------------------ C2 en historias bloqueadas
    bloq = set(base.index[~base.vera_aprobada])
    g2 = c1[(c1.configuracion == "C2") & c1.codigo_historia.isin(bloq)]
    g2a = c1[(c1.configuracion == "C2") & c1.codigo_historia.isin(aprobadas)]
    cifras["c2_bloqueadas"] = {
        "historias": int(len(g2)),
        "escenarios_por_historia": _resumen(g2.n_escenarios.tolist()),
        "validez_por_historia": _resumen(g2.validez.tolist()),
        "marcados_por_historia": _resumen(g2.marcados.tolist()),
        "marcados_por_historia_en_aprobadas": _resumen(g2a.marcados.tolist()),
        "solapamiento_por_historia": _resumen(g2.solapamiento.tolist()) if manuales else None,
    }

    publica = df.drop(columns=["tipos"]).copy()
    return cifras, publica


# ----------------------------------------------------------------- salida
def _r(v):
    s = v or {}
    if s.get("mediana") is None:
        return "–"
    return f"{s['mediana']} [{s['q1']}–{s['q3']}]"


def tablas_markdown(c: dict) -> str:
    p = c["poblacion"]
    L = ["# Cifras de la evaluación técnica automática", "",
         "Generado por scripts/evaluacion/05_analizar_automatico.py. Copiar al artículo sin cambios.", "",
         f"Hash final del registro: `{c['hash_registro']}`", "",
         "## Población y Vera", "",
         f"- Historias: {p['historias']}; corridas: {p['corridas']}; corridas con error: {p['corridas_con_error']}.",
         f"- Bloqueadas por el filtro de imágenes: {p['bloqueadas_por_imagen']}.",
         f"- Vera (C0, corrida 1): aprobadas {p['aprobadas_vera']}, bloqueadas {p['bloqueadas_vera']} "
         f"(umbral {p['umbral']}).",
         f"- Puntaje de Vera, mediana [Q1–Q3]: {_r(p['puntaje_vera'])}.",
         f"- Historias con la misma decisión de Vera en todas sus evaluaciones: {p['vera_decision_unanime']} "
         f"de {p['historias']}; acuerdo medio con la decisión mayoritaria: {p['vera_acuerdo_medio']}; "
         f"DE mediana del puntaje por historia: {p['vera_de_puntaje_mediana']}.", "",
         "## Tabla 3. Medidas automáticas por configuración (corrida 1; mediana por historia [Q1–Q3])", "",
         "| Medida | C0 Full agent | C1 No retrieval | C2 No Vera | C3 No check | M Manual |",
         "|---|---|---|---|---|---|"]
    pc = c["por_configuracion"]
    m = pc.get("M", {})

    def fila(nombre, f, fm=lambda _: "–"):
        L.append(f"| {nombre} | " + " | ".join(f(pc[k]) for k in CONFIGS) + f" | {fm(m) if m else '–'} |")

    fila("Stories that produced scenarios", lambda v: str(v["historias_que_generaron"]),
         lambda v: str(p["historias"]))
    fila("Scenarios (total)", lambda v: str(v["escenarios"]), lambda v: str(v["escenarios"]))
    fila("Scenarios per story", lambda v: _r(v["escenarios_por_historia"]),
         lambda v: _r(v["escenarios_por_historia"]))
    fila("Gherkin validity, all scenarios (%)",
         lambda v: "–" if v["validez_global"] is None else f"{100 * v['validez_global']:.1f}",
         lambda v: "–" if v.get("validez_global") is None else f"{100 * v['validez_global']:.1f}")
    fila("Flagged by the check (%)",
         lambda v: "n/a" if v["marcados_global"] is None else f"{100 * v['marcados_global']:.1f}")
    fila("Verification not available (n)", lambda v: str(v["verificaciones_no_disponibles"]))
    fila("Lexical overlap with manual cases", lambda v: _r(v.get("solapamiento_por_historia")))
    if m.get("cabeceras_reconstruidas") is not None:
        L.append("")
        L.append(f"Casos manuales: {m['cabeceras_reconstruidas']} de {m['escenarios']} sin cabecera Scenario; "
                 "se reconstruyó con su título original antes de validarlos (v1.2.1).")
        L.append("")
    e = c["estabilidad"]
    L.append("| Stability: SD of scenario count | " + " | ".join(_r(e[k]["de_n_escenarios"]) for k in CONFIGS) + " | n/a |")
    L.append("| Stability: mean pairwise Jaccard | " + " | ".join(_r(e[k]["jaccard"]) for k in CONFIGS) + " | n/a |")
    la = c["latencia"]
    L.append("| Latency per story (s) | " + " | ".join(_r(la[k]["total_s"]) for k in CONFIGS) + " | n/a |")
    L += ["", "Tipo de cobertura declarado por Gio (corrida 1):", ""]
    for k in CONFIGS:
        L.append(f"- {k}: {pc[k]['tipo_cobertura']}")
    r = c["recuperacion"]
    L += ["", "## Recuperación y control de fuga", "",
          f"- Similitud media de los casos recuperados por corrida: {_r(r['similitud_media_por_corrida'])}.",
          f"- Casos propios descartados: {r['casos_propios_descartados']} en {r['corridas_con_descartes']} corridas; "
          f"corridas sin RAG disponible: {r['corridas_sin_rag']}.", "",
          "## Comparaciones pareadas (historias aprobadas por Vera)", "",
          "| Measure | Comparison | n | Mean C0 | Mean other | Mean difference [95% CI] | r_rb | p | Holm p |",
          "|---|---|---|---|---|---|---|---|---|"]
    for f in c["comparaciones"]:
        L.append(f"| {f['metrica']} | {f['comparacion']} | {f['n']} | {f['media_C0']} | {f['media_otra']} | "
                 f"{f['dif_media']} [{f['ic95'][0]}, {f['ic95'][1]}] | {f['r_rb']} | {f['p']} | {f['p_holm']} |")
    b = c["c2_bloqueadas"]
    L += ["", "## C2 en historias bloqueadas por Vera (descriptivo)", "",
          f"- Historias: {b['historias']}; escenarios por historia {_r(b['escenarios_por_historia'])}; "
          f"validez {_r(b['validez_por_historia'])}; proporción marcada {_r(b['marcados_por_historia'])} "
          f"(en historias aprobadas: {_r(b['marcados_por_historia_en_aprobadas'])}); "
          f"solapamiento {_r(b.get('solapamiento_por_historia'))}.", "",
          "## Latencia por etapa (todas las corridas que generaron)", ""]
    for k in CONFIGS:
        L.append(f"- {k}: Vera {_r(la[k]['vera_s'])} s; generación y verificación "
                 f"{_r(la[k]['generacion_y_verificacion_s'])} s; total {_r(la[k]['total_s'])} s.")
    L.append(f"- Historias bloqueadas (solo Vera): {_r(la['bloqueadas_solo_vera_s'])} s.")
    return "\n".join(L) + "\n"


def figura(df: pd.DataFrame, cifras: dict, ruta: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c1 = df[df.corrida == 1]
    plt.rcParams.update({"font.size": 7})
    # 18.8 cm de ancho: dentro del rango de Frontiers (8.5–20 cm) a 300 dpi
    fig, ax = plt.subplots(1, 3, figsize=(7.4, 2.5), dpi=300)
    s = c1[(c1.configuracion == "C0") & ~c1.vera_imagen].vera_score.astype(float)
    ax[0].hist(s, bins=range(0, 105, 5), color="#4C72B0", edgecolor="white")
    um = cifras["poblacion"].get("umbral")
    if um:
        ax[0].axvline(float(um), color="black", ls="--", lw=1)
    ax[0].set_xlabel("Vera score (C0, run 1)")
    ax[0].set_ylabel("Stories")
    ax[0].set_title("A. Story-quality score")
    g = c1[c1.genero.astype(bool)]
    datos = [g[g.configuracion == k].n_escenarios.dropna().astype(float).values for k in CONFIGS]
    ax[1].boxplot(datos, tick_labels=list(CONFIGS), showfliers=True)
    ax[1].set_ylabel("Scenarios per story")
    ax[1].set_title("B. Output size by configuration")
    t = [df[(df.configuracion == k) & df.genero.astype(bool)].t_total.dropna().astype(float).values for k in CONFIGS]
    ax[2].boxplot(t, tick_labels=list(CONFIGS), showfliers=True)
    ax[2].set_ylabel("Seconds per story")
    ax[2].set_title("C. Latency by configuration")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ruta, dpi=300)
    fig.savefig(ruta.with_suffix(".tif"), dpi=300, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
    return ruta


def guardar(cifras: dict, df: pd.DataFrame, carpeta: Path) -> list[Path]:
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    rj = carpeta / "cifras_automaticas.json"
    rj.write_text(json.dumps(cifras, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    rm = carpeta / "tablas_automaticas.md"
    rm.write_text(tablas_markdown(cifras), encoding="utf-8")
    rc = carpeta / "metricas_por_historia.csv"  # sin texto de historias ni escenarios: publicable
    df.to_csv(rc, index=False)
    rf = figura(df, cifras, carpeta / "Figure4_automatic_results.png")
    return [rj, rm, rc, rf]
