"""
Pruebas del paquete de evaluación técnica (application/evaluacion) con un LLM
y un almacén vectorial falsos. Cubren: interruptores C0–C3, exclusión de los
casos propios en el RAG, cadena de hashes, hojas ciegas sin pistas de la
fuente, desacuerdos y el análisis completo de punta a punta.
"""

from __future__ import annotations

import csv
import json
import random

import numpy as np
import pytest
from openpyxl import load_workbook

from application.evaluacion import registro as reg
from application.evaluacion.analisis import analizar, biserial_rangos, guardar, holm, kappa
from application.evaluacion.configuraciones import Configuracion
from application.evaluacion.corpus import HistoriaCorpus, leer_casos_manuales, leer_historias
from application.evaluacion.ejecutar import EjecutarCorrida
from application.evaluacion.gherkin_validez import envolver
from application.evaluacion.hojas import (
    armar_conjuntos, desacuerdos, exportar_conciliacion_fase1, hoja_criterios, hojas_ciegas,
    plantilla_conciliacion_fase1)
from domain.models import TestCase
from ports.llm_provider import LLMProvider
from ports.vector_store import VectorStore


# ------------------------------------------------------------------ fakes
class LLMFake(LLMProvider):
    """Aprueba si la descripción tiene más de 60 caracteres; marca escenarios con 'inventado'."""

    def __init__(self):
        self.verificaciones = 0
        self.casos_similares_vistos = []

    def evaluar_hu(self, hu):
        score = 90 if len(hu.descripcion) > 60 else 30
        return score, [] if score > 62 else ["criterios"], "fake"

    def generar_embedding(self, texto):
        return [0.0, 1.0]

    def generar_test_cases(self, hu, casos_similares=None):
        self.casos_similares_vistos.append(casos_similares)
        n = 2 + len(casos_similares or [])
        return [TestCase(titulo=f"Caso {i}", hu_key=hu.key,
                         gherkin=f"Scenario: caso {i} {'inventado' if i == 0 else ''}\n  Given a\n  When b\n  Then c")
                for i in range(n)]

    def verificar_alucinacion(self, test_cases, contexto):
        self.verificaciones += 1
        return [{"test_case_id": t.id, "alucinado": "inventado" in t.gherkin, "razon": "fake"} for t in test_cases]

    def generar_test_case_individual(self, *a): raise NotImplementedError
    def regenerar_test_case(self, *a): raise NotImplementedError
    def clasificar_cobertura_criterios(self, *a): raise NotImplementedError
    def interpretar_dashboard(self, *a): raise NotImplementedError
    def chat_nexus_insights(self, *a): raise NotImplementedError


class VSFake(VectorStore):
    """Devuelve primero los casos de la clave PROJ-1 (la propia) y luego otros."""

    def buscar_similares(self, vector, top_k):
        propios = [{"referencia_id": f"p{i}", "hu_key": "PROJ-1", "resumen": "propio", "similitud": .99}
                   for i in range(4)]
        otros = [{"referencia_id": f"o{i}", "hu_key": f"PROJ-{9 + i}", "resumen": "otro", "similitud": .5}
                 for i in range(5)]
        return (propios + otros)[:top_k]

    def guardar_embedding(self, *a, **k):
        raise AssertionError("la evaluación no debe escribir en el almacén")


HU_OK = HistoriaCorpus("H01", "Login", "Como usuario quiero ingresar con correo y clave para ver mi panel " * 2)
HU_POBRE = HistoriaCorpus("H02", "Algo", "Arreglar pantalla")


# ------------------------------------------------------------------ configuraciones
def test_c0_excluye_los_casos_de_la_propia_historia():
    llm = LLMFake()
    r = EjecutarCorrida(llm, VSFake()).ejecutar(HU_OK, Configuracion.C0, 1, {"PROJ-1"})
    assert r["genero"] and r["rag_disponible"] is True
    assert r["descartados_por_fuga"] == 4
    assert [c["referencia_id"] for c in r["casos_recuperados"]] == ["o0", "o1", "o2"]
    assert all(c["hu_key"] != "PROJ-1" for c in llm.casos_similares_vistos[0])


def test_c1_no_usa_recuperacion():
    llm = LLMFake()
    r = EjecutarCorrida(llm, VSFake()).ejecutar(HU_OK, Configuracion.C1, 1, {"PROJ-1"})
    assert r["casos_recuperados"] == [] and r["rag_disponible"] is None
    assert not llm.casos_similares_vistos[0]


def test_vera_bloquea_en_c0_pero_c2_genera_igual():
    r0 = EjecutarCorrida(LLMFake(), VSFake()).ejecutar(HU_POBRE, Configuracion.C0, 1, {"PROJ-1"})
    r2 = EjecutarCorrida(LLMFake(), VSFake()).ejecutar(HU_POBRE, Configuracion.C2, 1, {"PROJ-1"})
    assert not r0["vera"]["aprobada"] and not r0["genero"] and r0["escenarios"] == []
    assert not r2["vera"]["aprobada"] and r2["genero"] and r2["escenarios"]


def test_c3_no_verifica():
    llm = LLMFake()
    r = EjecutarCorrida(llm, VSFake()).ejecutar(HU_OK, Configuracion.C3, 1, {"PROJ-1"})
    assert llm.verificaciones == 0
    assert r["escenarios"] and all(not e["alucinacion_detectada"] for e in r["escenarios"])
    assert r["verificaciones_no_disponibles"] == 0


def test_c0_verifica_y_marca():
    r = EjecutarCorrida(LLMFake(), VSFake()).ejecutar(HU_OK, Configuracion.C0, 1, {"PROJ-1"})
    assert [e["alucinacion_detectada"] for e in r["escenarios"]][0] is True


# ------------------------------------------------------------------ registro
def test_cadena_detecta_edicion(tmp_path):
    ruta = tmp_path / "r.jsonl"
    for i in range(3):
        reg.agregar(ruta, {"tipo": "corrida", "i": i})
    assert reg.verificar_cadena(ruta)[0]
    lineas = ruta.read_text().splitlines()
    d = json.loads(lineas[1]); d["i"] = 99
    lineas[1] = json.dumps(d)
    ruta.write_text("\n".join(lineas) + "\n")
    ok, msg = reg.verificar_cadena(ruta)
    assert not ok and "línea 2" in msg


def test_cadena_detecta_borrado(tmp_path):
    ruta = tmp_path / "r.jsonl"
    for i in range(3):
        reg.agregar(ruta, {"i": i})
    lineas = ruta.read_text().splitlines()
    ruta.write_text("\n".join([lineas[0], lineas[2]]) + "\n")
    assert not reg.verificar_cadena(ruta)[0]


# ------------------------------------------------------------------ estadística
def test_kappa_y_holm():
    assert kappa([1, 0, 1, 0], [1, 0, 1, 0]) == pytest.approx(1.0)
    assert kappa([1, 1, 0, 0], [1, 0, 1, 0]) == pytest.approx(0.0)
    assert kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5], ponderado=True) == pytest.approx(1.0)
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert biserial_rangos(np.array([1.0, 2.0, 3.0])) == pytest.approx(1.0)


def test_envolver_agrega_feature():
    t = envolver("Scenario: x\n  Given a\n  Then b")
    assert t.startswith("Feature:") and "  Scenario: x" in t
    assert envolver("Feature: f\n  Scenario: x\n    Given a").startswith("Feature: f")
    assert envolver("Escenario: x\n  Dado a\n  Entonces b").startswith("# language: es\nCaracterística:")


def test_parser_oficial_si_esta_instalado():
    pytest.importorskip("gherkin.parser")
    from application.evaluacion.gherkin_validez import es_valido
    assert es_valido("Scenario: x\n  Given a\n  When b\n  Then c")[0]
    assert not es_valido("Esto no es Gherkin")[0]
    assert es_valido("Escenario: x\n  Dado a\n  Cuando b\n  Entonces c")[0]


# ------------------------------------------------------------------ de punta a punta
def _escribir_csv(ruta, cab, filas):
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(cab); w.writerows(filas)


def _completar(ruta, hoja, col, fn):
    wb = load_workbook(ruta)
    ws = wb[hoja]
    cab = [c.value for c in ws[1]]
    j = cab.index(col) + 1
    for i, fila in enumerate(ws.iter_rows(min_row=2), start=2):
        ws.cell(i, j).value = fn(dict(zip(cab, [c.value for c in fila])))
    wb.save(ruta)


def test_flujo_completo(tmp_path):
    rnd = random.Random(1)
    historias = [HistoriaCorpus(f"H{i:02d}", f"Historia {i}",
                                ("Como usuario quiero registrar pedidos y ver su estado con filtros " * 2)
                                if i % 5 else "Corregir pantalla") for i in range(1, 13)]
    _escribir_csv(tmp_path / "corpus.csv", ["codigo_historia", "titulo", "descripcion"],
                  [[h.codigo, h.titulo, h.descripcion] for h in historias])
    _escribir_csv(tmp_path / "manuales.csv", ["codigo_historia", "n", "titulo", "gherkin"],
                  [[h.codigo, n, f"Manual {n}", "Scenario: m\n  Given a\n  Then b"]
                   for h in historias for n in (1, 2)])
    historias = leer_historias(tmp_path / "corpus.csv")
    manuales = leer_casos_manuales(tmp_path / "manuales.csv")

    ruta = tmp_path / "registro.jsonl"
    llm = LLMFake()
    for h in historias:
        for cfg in Configuracion:
            for k in (1, 2, 3):
                reg.agregar(ruta, EjecutarCorrida(llm, VSFake()).ejecutar(h, cfg, k, {"PROJ-1"}))
    assert reg.verificar_cadena(ruta)[0]

    # Fase 1
    for ev in "AB":
        hoja_criterios(historias, tmp_path / f"crit_{ev}.xlsx", ev, 7)
        _completar(tmp_path / f"crit_{ev}.xlsx", "Historias", "comprobable",
                   lambda f: "NO" if f["codigo_historia"] in ("H05", "H10") else "SI")
        _completar(tmp_path / f"crit_{ev}.xlsx", "Criterios", "n", lambda f: 1)
        _completar(tmp_path / f"crit_{ev}.xlsx", "Criterios", "criterio", lambda f: "Ver estado")
    conc = plantilla_conciliacion_fase1(tmp_path / "crit_A.xlsx", tmp_path / "crit_B.xlsx", tmp_path / "conc.xlsx")
    wb = load_workbook(conc)
    ws = wb["Criterios"]
    for h in historias:
        for cid in (1, 2, 3):
            ws.append([h.codigo, cid, f"criterio {cid}"])
    wb.save(conc)
    crit_csv, comp_csv = exportar_conciliacion_fase1(conc, tmp_path)

    # Fase 2
    import pandas as pd
    conjuntos = armar_conjuntos(reg.leer(ruta), manuales, historias, semilla=3)
    clave = hojas_ciegas(conjuntos, historias, pd.read_csv(crit_csv), tmp_path, semilla=3)
    reg.agregar(ruta, {"tipo": "clave_ciega", "sha256": reg.hash_archivo(clave)})
    fuentes = {r["conjunto"]: r["fuente"] for r in csv.DictReader(clave.open())}
    assert set(fuentes.values()) == {"C0", "C1", "C2", "C3", "M"}
    sub = armar_conjuntos(reg.leer(ruta), manuales, historias, submuestra=2, semilla=3)
    c2 = {c["codigo_historia"] for c in sub if c["fuente"] == "C2"}
    assert {"H05", "H10"} <= c2 and len({c["codigo_historia"] for c in sub if c["fuente"] == "C1"}) <= 2

    # la hoja ciega no revela la fuente
    for ev in "AB":
        wb = load_workbook(tmp_path / f"hoja_ciega_{ev}.xlsx")
        texto = " ".join(str(c.value) for ws in wb for fila in ws.iter_rows() for c in fila if c.value is not None)
        for marca in ("C0", "C1", "C2", "C3", "agente", "Manual 1", "Caso 0"):
            assert marca not in texto, marca

    def nota(f, ev):
        fuente = fuentes[f["conjunto"]]
        base = {"M": 3, "C0": 4, "C1": 3, "C2": 4, "C3": 4}[fuente]
        return min(5, max(1, base + rnd.choice([0, 0, 1, -1])))
    for ev in "AB":
        p = tmp_path / f"hoja_ciega_{ev}.xlsx"
        _completar(p, "Cobertura", "cubierto",
                   lambda f: "SI" if (fuentes[f["conjunto"]] != "M" or f["criterio_id"] == 1) or rnd.random() < .1 else "NO")
        _completar(p, "Escenarios", "sin_soporte",
                   lambda f: "SI" if "inventado" in f["gherkin"] and rnd.random() < .9 else "NO")
        _completar(p, "Utilidad", "utilidad", lambda f, ev=ev: nota(f, ev))
        _completar(p, "Utilidad", "origen_percibido", lambda f: rnd.choice(["PERSONA", "HERRAMIENTA", "NO_SE"]))

    n = desacuerdos(tmp_path / "hoja_ciega_A.xlsx", tmp_path / "hoja_ciega_B.xlsx", tmp_path / "desac.xlsx")
    assert n > 0
    with pytest.raises(ValueError):
        analizar(ruta, clave, tmp_path / "hoja_ciega_A.xlsx", tmp_path / "hoja_ciega_B.xlsx",
                 tmp_path / "desac.xlsx", comp_csv, tmp_path / "manuales.csv", validez=lambda g: (True, ""))
    for hoja in ("Cobertura", "Escenarios"):
        _completar(tmp_path / "desac.xlsx", hoja, "consenso", lambda f: f["A"])

    cifras = analizar(ruta, clave, tmp_path / "hoja_ciega_A.xlsx", tmp_path / "hoja_ciega_B.xlsx",
                      tmp_path / "desac.xlsx", comp_csv, tmp_path / "manuales.csv",
                      validez=lambda g: ("Then" in g, ""), reps=200)
    assert cifras["poblacion"] == {"historias": 12, "aprobadas_vera": 10, "bloqueadas_vera": 2}
    comps = {(c["metrica"], c["comparacion"], c["poblacion"]) for c in cifras["comparaciones"]}
    assert ("cobertura", "C0 - M", "aprobadas") in comps and ("cobertura", "C2 - M", "bloqueadas") in comps
    c0m = next(c for c in cifras["comparaciones"] if c["metrica"] == "cobertura" and c["comparacion"] == "C0 - M")
    assert c0m["n_pares"] == 10 and c0m["dif_media"] > 0 and "p_holm" in c0m
    assert cifras["vera"]["sensibilidad"] == 1.0 and cifras["vera"]["especificidad"] == 1.0
    assert cifras["verificacion"]["no_disponibles"] == 0
    assert cifras["estabilidad"]["C0"]["jaccard_medio"] == pytest.approx(1.0)
    assert cifras["fuga"]["casos_propios_descartados"] > 0
    assert set(cifras["cegamiento"]) == {"A", "B"}
    j, m = guardar(cifras, tmp_path / "res")
    assert "Comparaciones pareadas" in m.read_text()
