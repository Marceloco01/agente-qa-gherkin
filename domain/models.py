"""
Entidades de negocio puras del dominio.

Reglas de esta capa (Arquitectura Hexagonal):
- CERO imports de infraestructura (sin Ollama, sin Jira, sin Streamlit, sin DB).
- Sin lógica de negocio compleja: son contenedores de datos (dataclasses) con,
  como máximo, validaciones triviales o propiedades de conveniencia.
- Cualquier otra capa puede importar de aquí. Esta capa no importa de nadie.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

@dataclass
class HistoriaUsuario:
    """
    Representa una Historia de Usuario (HU) tal como viene de Jira.

    Nota de diseño (ver spec, sección 10): este Jira no tiene un campo separado
    de "criterios de aceptación". Todo —contexto, reglas de negocio y criterios—
    vive mezclado como texto libre dentro de `descripcion`. Por eso no existe un
    campo `acceptance_criteria` separado en este modelo: sería inventar una
    estructura que no existe en la fuente real de datos.
    """

    key: str  # ej. "PROJ-123"
    titulo: str  # "summary" en Jira
    descripcion: str  # texto plano, ya extraído del formato ADF de Jira
    test_plan_key: str | None = None  # detectado vía issue link "Será atendido por"; None si no se encontró o aún no se buscó
    # Fase 5: timestamp del inicio real del proceso, para calcular el tiempo
    # de revisión total por HU en el Dashboard (desde que el agente empieza
    # hasta que el último test case se sube a Xray). Se llena al inicio de
    # GenerarTestCases.ejecutar(), antes de cualquier llamada a Jira o al LLM.
    # None en HUs generadas antes de Fase 5 (no hay dato retroactivo).
    fecha_inicio_proceso: datetime | None = None

    # Fase de agentes humanizados: timestamp de cierre del proceso, marcado
    # cuando el último test case de esta HU se sube a Xray (ver
    # application/subir_a_xray.py). None mientras el proceso sigue abierto o
    # si Vera bloqueó la HU antes de llegar a generar nada.
    fecha_fin_proceso: datetime | None = None

    # Resultado de Vera (application/validar_hu.py). None en HUs generadas
    # antes de que Vera existiera -- no hay dato retroactivo, igual que
    # fecha_inicio_proceso.
    vera_score: int | None = None
    vera_aprobada: bool | None = None
    vera_motivo_bloqueo: str | None = None
    # v1.0.2: umbral con el que Vera evaluó esta HU. Antes solo se leía del
    # .env y no quedaba guardado, por lo que un cambio temporal del umbral
    # (como el del lote de septiembre) no dejaba rastro.
    vera_umbral_aplicado: int | None = None

    # Fase 2 §2.2 -- Quality Gate de la pantalla "Generar casos".
    #
    # `generacion_forzada`: Vera bloqueó la HU y el usuario decidió generar
    # igual. Se marca acá y no se deduce de `vera_aprobada is False and hay
    # test cases`, porque esa deducción se rompe apenas alguien reevalúa la
    # HU: el veredicto cambia y la historia de cómo se generó se pierde.
    generacion_forzada: bool = False

    # `descripcion_usada`: el texto con el que Vera evaluó y Gio generó,
    # cuando se editó en pantalla. None = se usó la descripción
    # tal como vino de Jira. La HU en Jira nunca se modifica desde NEXUS
    # (decisión confirmada), así que sin este campo un caso generado sobre
    # texto editado no tendría respaldo en ningún lado.
    #
    # Es un solo campo y no "descripcion + criterios" porque en este Jira no
    # existe un campo separado de criterios de aceptación: todo vive mezclado
    # dentro de `descripcion` (ver la nota de diseño de esta misma clase). El
    # bloque completo que consume el prompt de Vera ES la descripción.
    descripcion_usada: str | None = None  # motivo en texto si vera_aprobada es False; None si aprobó

    DESCRIPCION_MINIMA_CARACTERES: int = field(default=50, repr=False, compare=False)

    @property
    def descripcion_es_pobre(self) -> bool:
        """
        True si la descripción es demasiado corta para generar test cases con
        contexto suficiente (umbral confirmado en la spec: < 50 caracteres).

        Esto NO bloquea nada por sí solo: según la spec, ante una descripción
        pobre se debe advertir y dejar que el usuario decida si continúa o
        cancela. La decisión vive en la capa de aplicación/frontend, no aquí.

        Nota (fase de agentes humanizados): este chequeo sigue existiendo tal
        cual estaba -- Vera no lo reemplaza, lo complementa. Este es un aviso
        liviano por longitud; Vera hace una evaluación de calidad real vía LLM
        y puede bloquear la generación por completo (ver
        application/validar_hu.py).
        """
        texto = self.descripcion.strip() if self.descripcion else ""
        return len(texto) < self.DESCRIPCION_MINIMA_CARACTERES


@dataclass
class EvaluacionHU:
    """
    Resultado de Vera al evaluar una HU (application/validar_hu.py).

    Dos caminos posibles, mutuamente excluyentes:
    - depende_de_imagen=True: la HU menciona contenido visual (imagen,
      captura, adjunto) que el agente no puede leer -- se detecta por código
      (regex), sin gastar ninguna llamada a LLM, y bloquea SIEMPRE sin
      importar nada más. `score` queda en None porque nunca se llegó a
      evaluar con el LLM (decisión de eficiencia adoptada para este diseño).
    - depende_de_imagen=False: se evaluó con el LLM. `aprobada` es
      `score >= umbral` (ver infrastructure.config.cargar_configuracion_vera).
    """

    aprobada: bool
    depende_de_imagen: bool
    score: int | None = None
    criterios_faltantes: list[str] = field(default_factory=list)
    detalle: str = ""
    # v1.0.2: umbral vigente al evaluar (None si bloqueó por dependencia visual).
    umbral: int | None = None


@dataclass(frozen=True)
class InfoTestPlan:
    """
    Información de un Test Plan encontrado al detectar vínculos de una HU
    (spec, sección 6, paso 4). Se usa para mostrar más contexto que solo la
    key cuando hay varios candidatos y el usuario tiene que elegir cuál usar
    -- key sola no alcanza para distinguir "Test Plan - Login viejo" de
    "Test Plan - Login v2" a simple vista.
    """

    key: str  # ej. "PROJ-45"
    titulo: str  # "summary" en Jira
    estado: str  # "status.name" en Jira, ej. "Open", "In Progress", "Done"

    def __str__(self) -> str:
        return f"{self.key} — {self.titulo} ({self.estado})"


class TipoCobertura(str, Enum):
    """
    Clasificación de qué situación cubre un test case (fase de agentes
    humanizados: Gio con etiquetado de cobertura).

    Existe por el índice de cobertura de pruebas del Dashboard (fórmula del
    libro [29]: situaciones cubiertas / situaciones identificadas x 100) --
    saber CUÁNTAS situaciones se cubren no alcanza para juzgar si la
    cobertura es buena; separar por tipo permite ver si el mix es
    razonable (todo camino feliz y nada de error/borde es una cobertura
    pobre aunque el índice total dé alto).

    Hereda de `str` por el mismo motivo que `EstadoTestCase`: serializa
    limpio si se persiste en una columna de texto (ver
    infrastructure/db/models_orm.py::TestCaseORM.tipo_cobertura, VARCHAR,
    no ENUM nativo -- mismo criterio que `estado`).
    """

    CAMINO_FELIZ = "camino_feliz"  # todo sucede según lo esperado, sin errores ni condiciones límite
    BORDE = "borde"  # condición límite o extrema pero válida (mínimos, máximos, casos particulares de la HU)
    ERROR = "error"  # condición inválida o de falla esperada (validación que debe rechazar, mensaje de error)


class EstadoTestCase(str, Enum):
    """
    Estado de revisión de un test case (spec, sección 6, paso 8).

    Hereda de `str` además de `Enum` para que serialice limpio si en Fase 3+
    esto se persiste (ej. en JSON o en una columna de texto), sin necesitar un
    adapter de serialización aparte.
    """

    PENDIENTE = "pendiente"
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"
    SUBIDO_A_XRAY = "subido_a_xray"  # aprobado Y ya creado como Test en Xray


@dataclass
class MensajeFeedback:
    """
    Un mensaje dentro del chat libre QA↔Agente (spec, sección 6, paso 8).

    Fase 2: estos mensajes viven solo en memoria de la sesión de Streamlit
    (`st.session_state`), no en base de datos todavía. Esta clase ya queda
    lista para que, en Fase 3+, un `Repository.guardar_feedback()` la
    persista sin tener que cambiar su forma — el campo `autor` ya distingue
    quién dijo qué, que es lo mínimo que pedirá la tabla de historial futura.
    """

    autor: str  # "usuario" o "agente"
    texto: str


@dataclass
class TestCase:
    """
    Representa un caso de prueba individual en formato Gherkin.

    Decisión confirmada (spec, sección 10): NO existe un Gherkin "general" de la
    HU separado de los casos. Cada TestCase ES su propio escenario Gherkin
    completo (Given/When/Then), coincidiendo con el histórico real donde
    `Tipo de Test = Cucumber` en Xray.
    """

    titulo: str  # nombre corto descriptivo del escenario
    gherkin: str  # escenario completo: Scenario: ... Given ... When ... Then ...
    hu_key: str  # a qué HU pertenece (trazabilidad), ej. "PROJ-123"

    # Identificador único en memoria, generado automáticamente. No es la key
    # de Jira/Xray (eso solo existe después de subir el test, ver
    # `xray_test_key`) -- es para que la UI de Fase 2 pueda referenciar un
    # test case concreto en `st.session_state` (aprobar/rechazar/chatear este
    # test case y no otro).
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    estado: EstadoTestCase = EstadoTestCase.PENDIENTE
    xray_test_key: str | None = None  # ej. "PROJ-456", solo una vez subido a Xray
    historial_feedback: list[MensajeFeedback] = field(default_factory=list)

    # Se incrementa cada vez que `gherkin` cambia por edición manual o por
    # regeneración (ver application/revisar_test_case.py). Necesario porque
    # Streamlit, al usar una `key` fija en un widget, ignora el `value=` que
    # se le pase y conserva lo último que el usuario escribió en ese widget
    # -- sin esto, tras regenerar un test case rechazado, el área de texto
    # seguiría mostrando el Gherkin viejo en vez del nuevo. El frontend
    # incluye este número en la `key` del widget para forzar que se
    # reinicie cuando el contenido cambia de verdad.
    version_contenido: int = 0

    # Fase 4: detección de alucinación. alucinacion_detectada bloquea la
    # aprobación en el frontend hasta que el QA regenere con feedback
    # obligatorio y la re-verificación confirme que ya no hay contenido
    # inventado (ver application/revisar_test_case.py::RegenerarTestCase).
    alucinacion_detectada: bool = False
    alucinacion_detalle: str | None = None

    # Fase de agentes humanizados: etiquetado de cobertura de Gio (ver
    # TipoCobertura arriba). None en test cases generados antes de esta
    # fase, o si el LLM devolvió un valor no reconocido (degradación
    # elegante -- no hace fallar la generación completa por un campo de
    # clasificación, ver adapters/llm/ollama_provider.py).
    tipo_cobertura: TipoCobertura | None = None

    # No es una clase de test...
    __test__ = False
    # No es una clase de test: evita que pytest la confunda con una al
    # coincidir su nombre con el patrón "Test*" (es solo una coincidencia de
    # nombre con la entidad de dominio "caso de prueba").

    def __str__(self) -> str:
        return f"[{self.hu_key}] {self.titulo}\n{self.gherkin}"


# v1.0.2 -- falla segura de la verificación de alucinaciones.
DETALLE_VERIFICACION_NO_DISPONIBLE = (
    "Verificación de alucinación no disponible (error del modelo o respuesta "
    "no interpretable). Revisa el caso y edítalo o regenéralo antes de aprobar."
)


def marcar_verificacion_no_disponible(test_case: "TestCase") -> None:
    """Marca un test case como no verificado, con el mismo bloqueo que una
    alucinación detectada: no puede aprobarse sin edición o regeneración."""
    test_case.alucinacion_detectada = True
    test_case.alucinacion_detalle = DETALLE_VERIFICACION_NO_DISPONIBLE
