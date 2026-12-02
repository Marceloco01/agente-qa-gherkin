"""
Configuraciones de la evaluación y envoltorios que las implementan.

    C0  agente completo
    C1  sin recuperación (Gio recibe solo la historia)
    C2  sin el filtro de Vera (se genera para todas las historias)
    C3  sin verificación de alucinaciones

Las configuraciones se arman ENVOLVIENDO los puertos existentes, sin tocar los
casos de uso de producción: así la evaluación mide exactamente el código que
usa el analista.

Control de fuga: `VectorStoreSinCasosPropios` quita de los resultados del RAG
los casos históricos de la propia historia evaluada (por su clave original de
Jira). Sin esto, el agente podría recuperar los casos manuales con los que
después se lo compara.
"""

from __future__ import annotations

from enum import Enum

from domain.models import HistoriaUsuario, TestCase
from ports.llm_provider import LLMProvider
from ports.repository import Repository
from ports.vector_store import VectorStore


class Configuracion(str, Enum):
    C0 = "C0"  # agente completo
    C1 = "C1"  # sin recuperación
    C2 = "C2"  # sin Vera
    C3 = "C3"  # sin verificación de alucinaciones

    @property
    def usa_recuperacion(self) -> bool:
        return self is not Configuracion.C1

    @property
    def usa_vera(self) -> bool:
        return self is not Configuracion.C2

    @property
    def usa_verificacion(self) -> bool:
        return self is not Configuracion.C3


DETALLE_SIN_VERIFICACION = "Verificación desactivada (configuración C3)."


class VectorStoreSinCasosPropios(VectorStore):
    """
    Pide más candidatos de los necesarios y descarta los que pertenecen a las
    claves excluidas, para devolver igual `top_k` casos.
    """

    def __init__(self, base: VectorStore, claves_excluidas: set[str], margen: int = 50):
        self._base = base
        self._excluidas = {k.strip().upper() for k in claves_excluidas if k}
        self._margen = margen
        self.descartados = 0

    def guardar_embedding(self, *args, **kwargs):  # pragma: no cover - no se usa
        raise RuntimeError("La evaluación no escribe en el repositorio vectorial.")

    def buscar_similares(self, vector: list[float], top_k: int) -> list[dict]:
        candidatos = self._base.buscar_similares(vector, top_k=top_k + self._margen)
        propios = [c for c in candidatos if str(c.get("hu_key", "")).strip().upper() in self._excluidas]
        self.descartados = len(propios)
        return [c for c in candidatos if c not in propios][:top_k]


class VectorStoreVacio(VectorStore):
    """C1: la recuperación no devuelve nada (Gio genera sin contexto histórico)."""

    def guardar_embedding(self, *args, **kwargs):  # pragma: no cover
        raise RuntimeError("La evaluación no escribe en el repositorio vectorial.")

    def buscar_similares(self, vector: list[float], top_k: int) -> list[dict]:
        return []


class LLMSinVerificacion(LLMProvider):
    """
    C3: delega todo en el proveedor real salvo `verificar_alucinacion`, que
    devuelve "no alucinado" para cada caso con un detalle explícito. Se
    devuelve un resultado por caso para que la falla segura de GenerarCasos
    no los marque como "verificación no disponible".
    """

    def __init__(self, base: LLMProvider):
        self._b = base

    def generar_test_cases(self, *a, **k):
        return self._b.generar_test_cases(*a, **k)

    def generar_test_case_individual(self, *a, **k):
        return self._b.generar_test_case_individual(*a, **k)

    def regenerar_test_case(self, *a, **k):
        return self._b.regenerar_test_case(*a, **k)

    def generar_embedding(self, texto: str) -> list[float]:
        return self._b.generar_embedding(texto)

    def verificar_alucinacion(self, test_cases: list[TestCase], contexto=None, *a, **k) -> list[dict]:
        return [{"test_case_id": tc.id, "alucinado": False, "razon": DETALLE_SIN_VERIFICACION}
                for tc in test_cases]

    def evaluar_hu(self, hu: HistoriaUsuario):
        return self._b.evaluar_hu(hu)

    def clasificar_cobertura_criterios(self, *a, **k):
        return self._b.clasificar_cobertura_criterios(*a, **k)

    def interpretar_dashboard(self, *a, **k):
        return self._b.interpretar_dashboard(*a, **k)

    def chat_nexus_insights(self, *a, **k):
        return self._b.chat_nexus_insights(*a, **k)


class RepositorioEnMemoria(Repository):
    """La evaluación no toca la base de datos de producción ni publica en Xray."""

    def __init__(self):
        self.hus: dict[str, HistoriaUsuario] = {}
        self.test_cases: list[TestCase] = []

    def guardar_hu(self, hu):
        self.hus[hu.key] = hu

    def guardar_test_cases(self, test_cases):
        self.test_cases.extend(test_cases)

    def actualizar_estado(self, *a, **k):
        pass

    def guardar_feedback(self, *a, **k):
        pass

    def actualizar_test_case_completo(self, *a, **k):
        pass

    def actualizar_alucinacion(self, *a, **k):
        pass

    def actualizar_evaluacion_vera(self, *a, **k):
        pass

    def registrar_generacion(self, *a, **k):
        pass

    def actualizar_fecha_fin_proceso(self, *a, **k):
        pass
