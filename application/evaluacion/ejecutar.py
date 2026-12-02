"""
Una corrida de la evaluación: historia x configuración x número de corrida.

Reglas (fijadas antes de generar, ver docs/EVALUACION_TECNICA.md):

- Vera se ejecuta en TODAS las configuraciones y se registra su decisión. En
  C0, C1 y C3 una historia que Vera bloquea no genera escenarios (es lo que
  haría el agente en uso real). En C2 se genera igual.
- En C0, C2 y C3 la recuperación excluye los casos de la propia historia.
- Nada se persiste en la base de producción ni se publica en Xray.
- Se registran los tiempos de cada etapa en segundos.
"""

from __future__ import annotations

import time
from dataclasses import asdict

from application.evaluacion.configuraciones import (
    Configuracion,
    LLMSinVerificacion,
    RepositorioEnMemoria,
    VectorStoreSinCasosPropios,
    VectorStoreVacio,
)
from application.evaluacion.corpus import HistoriaCorpus
from application.generar_casos import GenerarCasos
from application.validar_hu import ValidarHU
from ports.llm_provider import LLMProvider
from ports.vector_store import VectorStore


class EjecutarCorrida:
    def __init__(self, llm: LLMProvider, vector_store: VectorStore, top_k: int = 3):
        self._llm = llm
        self._vs = vector_store
        self._top_k = top_k

    def ejecutar(self, historia: HistoriaCorpus, config: Configuracion, corrida: int,
                 claves_excluidas: set[str]) -> dict:
        hu = historia.como_hu()
        t0 = time.perf_counter()
        evaluacion = ValidarHU(self._llm).ejecutar(hu)
        t_vera = time.perf_counter() - t0

        registro = {
            "tipo": "corrida",
            "codigo_historia": historia.codigo,
            "configuracion": config.value,
            "corrida": corrida,
            "vera": {
                "aprobada": evaluacion.aprobada,
                "depende_de_imagen": evaluacion.depende_de_imagen,
                "score": evaluacion.score,
                "umbral": getattr(evaluacion, "umbral", None),
                "criterios_faltantes": list(evaluacion.criterios_faltantes or []),
            },
            "genero": False,
            "escenarios": [],
            "casos_recuperados": [],
            "verificaciones_no_disponibles": 0,
            "descartados_por_fuga": 0,
            "tiempos_s": {"vera": round(t_vera, 3)},
        }
        if config.usa_vera and not evaluacion.aprobada:
            registro["tiempos_s"]["total"] = round(t_vera, 3)
            return registro

        if config.usa_recuperacion:
            vs = VectorStoreSinCasosPropios(self._vs, claves_excluidas)
        else:
            vs = VectorStoreVacio()
        llm = self._llm if config.usa_verificacion else LLMSinVerificacion(self._llm)

        recuperados: list[dict] = []
        llamadas_rag: list[int] = []

        class _Espia:  # registra lo que devolvió el RAG sin cambiarlo
            def __init__(self, base):
                self.base = base

            def buscar_similares(self, vector, top_k):
                r = self.base.buscar_similares(vector, top_k)
                llamadas_rag.append(len(r))
                recuperados.extend(r)
                return r

            def guardar_embedding(self, *a, **k):  # pragma: no cover
                raise RuntimeError

        generar = GenerarCasos(llm, RepositorioEnMemoria(), _Espia(vs), top_k=self._top_k)
        t1 = time.perf_counter()
        resultado = generar.ejecutar(hu, evaluacion=evaluacion, forzada=not evaluacion.aprobada)
        t_gen = time.perf_counter() - t1

        registro["genero"] = True
        # GenerarCasos degrada en silencio si el RAG falla; aquí queda a la vista.
        registro["rag_disponible"] = bool(llamadas_rag) if config.usa_recuperacion else None
        registro["descartados_por_fuga"] = getattr(vs, "descartados", 0)
        registro["verificaciones_no_disponibles"] = generar.verificaciones_no_disponibles
        registro["casos_recuperados"] = [
            {"referencia_id": c.get("referencia_id"), "similitud": round(float(c.get("similitud", 0)), 4)}
            for c in recuperados
        ]
        registro["escenarios"] = [
            {
                "id": tc.id,
                "titulo": tc.titulo,
                "gherkin": tc.gherkin,
                "tipo_cobertura": tc.tipo_cobertura.value if tc.tipo_cobertura else None,
                "alucinacion_detectada": tc.alucinacion_detectada,
                "alucinacion_detalle": tc.alucinacion_detalle,
            }
            for tc in resultado.test_cases
        ]
        registro["tiempos_s"]["generacion_y_verificacion"] = round(t_gen, 3)
        registro["tiempos_s"]["total"] = round(t_vera + t_gen, 3)
        return registro
