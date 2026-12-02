"""
Pruebas del análisis automático (sin evaluadores): de punta a punta con el LLM
y el almacén vectorial falsos de test_evaluacion.py.
"""

from __future__ import annotations

import csv
import json

import pytest

from application.evaluacion import registro as reg
from application.evaluacion.analisis_automatico import analizar_automatico, guardar, solapamiento
from application.evaluacion.configuraciones import Configuracion
from application.evaluacion.corpus import HistoriaCorpus
from application.evaluacion.ejecutar import EjecutarCorrida
from tests.test_evaluacion import LLMFake, VSFake


def _validez_fake(g):
    ok = "Given" in g and "Then" in g
    return ok, "" if ok else "sin pasos"


HISTORIAS = [HistoriaCorpus(f"H{i:02d}", f"Historia {i}",
                            ("Como usuario quiero hacer la operación número %d con criterios claros " % i) * 2)
             for i in range(1, 7)] + [HistoriaCorpus("H07", "Corta", "Arreglar pantalla")]


def _registro(tmp_path):
    ruta = tmp_path / "registro.jsonl"
    reg.agregar(ruta, {"tipo": "inicio", "umbral_vera": "62", "n_historias": len(HISTORIAS)})
    llm = LLMFake()
    for h in HISTORIAS:
        for cfg in Configuracion:
            for k in (1, 2, 3):
                reg.agregar(ruta, EjecutarCorrida(llm, VSFake()).ejecutar(h, cfg, k, {"PROJ-1"}))
    reg.agregar(ruta, {"tipo": "error", "codigo_historia": "H01", "configuracion": "C0", "corrida": 9,
                       "error": "Timeout"})
    return ruta


def _manuales(tmp_path):
    ruta = tmp_path / "casos_manuales.csv"
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["codigo_historia", "n", "titulo", "gherkin"])
        for h in HISTORIAS:
            w.writerow([h.codigo, 1, "m", "Scenario: caso 1\n  Given a\n  When b\n  Then c"])
            w.writerow([h.codigo, 2, "m", "Scenario: otro distinto\n  Given x\n  When y\n  Then z"])
    return ruta


def test_solapamiento():
    assert solapamiento(["a b c"], ["a b c"]) == 1.0
    assert solapamiento([], ["a"]) is None
    assert 0 < solapamiento(["a b"], ["a c", "a b"]) < 1


def test_analisis_automatico_de_punta_a_punta(tmp_path):
    cifras, df = analizar_automatico(_registro(tmp_path), _manuales(tmp_path), validez=_validez_fake, reps=200)
    p = cifras["poblacion"]
    assert p["historias"] == 7 and p["corridas"] == 7 * 4 * 3 and p["corridas_con_error"] == 1
    assert p["aprobadas_vera"] == 6 and p["bloqueadas_vera"] == 1
    assert p["vera_decision_unanime"] == 7
    pc = cifras["por_configuracion"]
    assert pc["C0"]["historias_que_generaron"] == 6 and pc["C2"]["historias_que_generaron"] == 7
    assert pc["C0"]["validez_global"] == 1.0 and pc["M"]["escenarios"] == 14
    assert pc["C3"]["marcados"] is None and pc["C0"]["marcados"] > 0
    # el RAG de C0 añade casos y por eso más escenarios que C1 (regla del LLM falso)
    comp = {(c["comparacion"], c["metrica"]): c for c in cifras["comparaciones"]}
    assert len(comp) == 7 and comp[("C0 vs C1", "n_escenarios")]["dif_media"] == 3.0
    assert all(c["p_holm"] >= c["p"] for c in cifras["comparaciones"])
    assert cifras["recuperacion"]["casos_propios_descartados"] > 0
    assert cifras["c2_bloqueadas"]["historias"] == 1
    assert cifras["estabilidad"]["C0"]["jaccard"]["mediana"] == 1.0
    # la tabla publicable no lleva texto de historias ni escenarios
    assert not {"gherkin", "descripcion", "titulo", "escenarios"} & set(df.columns)
    rutas = guardar(cifras, df, tmp_path / "out")
    assert all(r.exists() for r in rutas)
    md = (tmp_path / "out" / "tablas_automaticas.md").read_text(encoding="utf-8")
    assert "Tabla 3" in md and "C0 vs C1" in md
    json.loads((tmp_path / "out" / "cifras_automaticas.json").read_text(encoding="utf-8"))


def test_sin_casos_manuales_omite_solapamiento(tmp_path):
    cifras, _ = analizar_automatico(_registro(tmp_path), None, validez=_validez_fake, reps=100)
    assert "M" not in cifras["por_configuracion"]
    assert {c["metrica"] for c in cifras["comparaciones"]} == {"validez", "n_escenarios", "marcados"}


def test_registro_editado_se_rechaza(tmp_path):
    ruta = _registro(tmp_path)
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    d = json.loads(lineas[3]); d["vera"]["score"] = 1
    lineas[3] = json.dumps(d, ensure_ascii=False)
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        analizar_automatico(ruta, None, validez=_validez_fake)


def test_exportar_ejemplo(tmp_path):
    import importlib.util
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("exp", raiz / "scripts/evaluacion/06_exportar_ejemplo.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    from application.evaluacion.corpus import leer_historias
    csv_h = raiz / "docs/ejemplo_sintetico/historia_sintetica.csv"
    h = leer_historias(csv_h)[0]
    ruta = tmp_path / "r.jsonl"
    reg.agregar(ruta, {"tipo": "inicio"})
    reg.agregar(ruta, EjecutarCorrida(LLMFake(), VSFake()).ejecutar(h, Configuracion.C0, 1, {"SINTETICA-1"}))
    md = mod.exportar(csv_h, ruta, validez=_validez_fake)
    assert "Bloqueo temporal" in md and "```gherkin" in md and "Valid Gherkin: True" in md


def test_armar_caso_manual_reconstruye_cabecera():
    from application.evaluacion.gherkin_validez import armar_caso_manual
    t, rec = armar_caso_manual("Login correcto", "Given a\nWhen b\nThen c")
    assert rec and t.startswith("Scenario: Login correcto\n  Given a")
    t, rec = armar_caso_manual("Ingreso", "Dado a\nCuando b\nEntonces c")
    assert rec and t.startswith("Escenario: Ingreso")
    t, rec = armar_caso_manual("x", "Scenario: ya tiene\n  Given a\n  Then b")
    assert not rec and t.startswith("Scenario: ya tiene")
    t, rec = armar_caso_manual("x", "Scenario Outline: tabla\n  Given <a>\n  Examples:\n    | a |\n    | 1 |")
    assert not rec


def test_validez_manual_usa_cabecera_reconstruida(tmp_path):
    ruta = tmp_path / "casos_manuales.csv"
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["codigo_historia", "n", "titulo", "gherkin"])
        for h in HISTORIAS:
            w.writerow([h.codigo, 1, "sin cabecera", "Given a\nWhen b\nThen c"])
            w.writerow([h.codigo, 2, "con cabecera", "Scenario: x\n  Given a\n  Then c"])

    def validez(g):  # exige cabecera, como el parser oficial
        ok = ("Scenario:" in g or "Escenario:" in g) and "Given" in g
        return ok, ""
    cifras, _ = analizar_automatico(_registro(tmp_path), ruta, validez=validez, reps=100)
    m = cifras["por_configuracion"]["M"]
    assert m["validez_global"] == 1.0 and m["cabeceras_reconstruidas"] == len(HISTORIAS)
