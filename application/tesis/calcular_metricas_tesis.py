# ═══════════════════════════════════════════════════════════════════════════
# AVISO v1.0.2 -- MÓDULO DEL DISEÑO EXPLORATORIO DE SEPTIEMBRE DE 2026
# Este archivo pertenece al análisis retrospectivo que se usó antes de
# definir el diseño del artículo (60 ciclos pre-test frente a 60 post-test).
# Sus definiciones de indicadores y sus fechas NO son las del artículo. Se
# conserva sin cambios de contenido por transparencia y trazabilidad; ver
# docs/DISENO_EXPLORATORIO_SEPTIEMBRE.md.
# ═══════════════════════════════════════════════════════════════════════════
"""
Caso de uso: los cuatro indicadores oficiales del estudio, para una cohorte.

Fase 3, regla 1. Acá vive TODO el cálculo: ratios, deltas, agregación y el
filtro de sensibilidad por cohorte. La vista recibe un `ResumenTesisDTO` y
solo lo dibuja.

Por qué importa que esté acá y no en la pantalla: en este proyecto ya apareció
seis veces el mismo bug -- una pantalla que muestra un agregado calculado
sobre un conjunto distinto del que dice mostrar. Con el cálculo en un solo
lugar y la muestra viajando dentro del propio indicador (`n_muestra`), ese
error deja de ser posible: no hay dónde escribir el número equivocado.

Nota sobre TVO: su Post NO se calcula sobre la cohorte filtrada. La capacidad
demostrada y la carga normativa son del corpus entero --las compuertas de
gobierno se aplican a toda HU, no a la muestra que uno elija mirar--, así que
recortarlas por cohorte daría un número sin sentido físico. Se reporta con su
propia muestra declarada y eso queda dicho en su descripción metodológica.
"""

from __future__ import annotations

from dataclasses import dataclass

from ports.tesis_repository import CorpusTesis, FilaTesis, TesisRepository

COHORTE_POR_DEFECTO = "completa"

# El único veredicto que cuenta como defecto corregido. Vive acá, en una
# constante, para que la regla no pueda divergir entre el indicador global, el
# desglose por severidad y la pantalla de auditoría.
_VEREDICTO_CORREGIDO = "Evitable"

# De más grave a menos. No es alfabético: una tabla de severidades ordenada
# por nombre pone "Bajo" arriba de "Crítico", que es exactamente al revés de
# como se lee.
_ORDEN_SEVERIDAD = {"Critico": 0, "Crítico": 0, "Alto": 1, "Medio": 2,
                    "Bajo": 3, "SIN_CLASIFICAR": 4, "Sin clasificar": 4}
_ETIQUETA_SEVERIDAD = {"Critico": "Crítico", "SIN_CLASIFICAR": "Sin clasificar"}


@dataclass(frozen=True)
class IndicadorComparativo:
    nombre: str
    sigla: str
    valor_pre: float
    valor_post: float
    unidad: str  # "%" o "conteo"
    delta_absoluto: float
    delta_porcentual: float
    n_muestra: int
    descripcion_metodologica: str
    # Numerador/denominador a la vista: un porcentaje sin su fracción no se
    # puede auditar, y estos números van a una sustentación.
    detalle_pre: str = ""
    detalle_post: str = ""
    # "mejor", "peor" o "neutro" -- lo decide el caso de uso, no la vista.
    sentido: str = "mejor"
    # Cómo se rotulan las dos filas de la tarjeta. Por defecto "Pre-Test" y
    # "Post-Test", que es lo correcto cuando los dos lados miden LA MISMA
    # magnitud. Estado de defectos no cumple eso --el Pre son los defectos que
    # llegaron a producción y el Post los que el agente habría mitigado, que
    # son un subconjunto de los primeros-- y rotularlo "Pre → Post" hace leer
    # una caída de 57 a 27 que no ocurrió. Por eso el rótulo se decide acá.
    etiqueta_pre: str = "Pre-Test"
    etiqueta_post: str = "Post-Test"
    # Texto del delta, cuando el cambio porcentual no es la lectura correcta.
    # Vacío = la vista arma el delta como siempre.
    delta_etiqueta: str = ""


@dataclass(frozen=True)
class DesgloseEstadoDefectos:
    severidad: str
    total_detectados: int
    mitigados: int           # validación humana == 'Evitable'
    # El estado real del defecto en Jira. Reemplaza al antiguo `residuales`
    # (detectados - mitigados), que era una PROYECCIÓN: cuántos quedarían. Por
    # decisión de diseño la app no reporta proyecciones; el
    # Pre-Test es el inventario real de defectos que llegaron a producción.
    abiertos: int
    cerrados: int
    ratio_estado: float      # (mitigados / total_detectados) * 100


@dataclass(frozen=True)
class ResumenTesisDTO:
    # ── Los TRES indicadores oficiales de la matriz de variables ──────────
    # La nomenclatura es la del documento de tesis, no siglas inventadas acá:
    # cualquier diferencia entre la pantalla y el documento es una pregunta
    # que hay que responder en la sustentación sin necesidad.
    indice_cobertura_pruebas: IndicadorComparativo
    # Antes `indice_ejecuciones_pruebas`. El nombre viejo prometía ejecuciones
    # y el indicador no cuenta ninguna: mide si el guion está bien formado para
    # poder ejecutarse. Renombrado a "Índice de Ejecutabilidad Estructural".
    indice_ejecutabilidad_estructural: IndicadorComparativo
    estado_defectos_global: IndicadorComparativo
    estado_defectos_por_severidad: list[DesgloseEstadoDefectos]
    # Dos datos que la vista necesita para narrar el indicador y que NO puede
    # derivar por su cuenta sin agregar --que es justo lo que tiene prohibido--:
    # el total de la muestra de defectos y el nivel de severidad donde el
    # agente previno mejor.
    total_defectos_detectados: int
    total_defectos_mitigados: int
    # Tope del eje Y del gráfico de defectos. Va en el DTO porque calcularlo en
    # la vista sería un max() sobre el desglose, que es exactamente lo que la
    # regla "cero cálculos en la vista" prohíbe.
    maximo_defectos_severidad: int
    severidad_mas_mitigada: DesgloseEstadoDefectos | None
    # ── Métricas de control (NO son variables dependientes del estudio) ───
    # Esfuerzo/capacidad operativa: cuántos de los tests planificados se
    # cubrieron, y cuánta capacidad pide el set del agente.
    viabilidad_operativa_control: IndicadorComparativo
    densidad_requerimiento_caso: tuple[float, float]
    drc_pre: float
    drc_post: float
    total_casos_normativos: int
    casos_sin_guion: int
    casos_sin_accion: int
    casos_no_ejecutables: int
    total_casos_funcionales_humanos: int
    total_casos_funcionales_agente: int
    casos_rechazados_revision: int
    detalle_por_hu: list[dict]
    # Contexto de la muestra activa, para el badge informativo.
    cohorte_clave: str
    cohorte_nombre: str
    n_hu: int
    n_criterios: int
    n_defectos_auditados: int
    titulos_gobierno: list[dict]
    umbral_hu_gobierno: int
    hu_excluidas: list[str]
    avisos: list[str]
    cohortes_disponibles: list[dict]


def _pct(num: float, den: float) -> float:
    return num / den * 100 if den else 0.0


# El CSV trae el estado del defecto con mayúsculas y acentos inconsistentes
# ("Abierto", "ABIERTO", "Cerrado") y un "SIN_DATO" para el único registro que
# nunca resolvió su etiqueta en Jira. Ese caso NO se fuerza a ninguno de los
# dos lados: abiertos + cerrados puede dar menos que el total, y eso es
# correcto -- inventarle un estado sería peor que mostrar que falta.
def _abierto(estado: str) -> bool:
    return (estado or "").strip().lower().startswith("abiert")


def _cerrado(estado: str) -> bool:
    return (estado or "").strip().lower().startswith("cerrad")


def _techo_entero(valor: int) -> int:
    """
    Sube el tope del eje al siguiente múltiplo de 4.

    El gráfico dibuja la rejilla en cuartos. Con un tope de 26 las marcas caen
    en 6,5 / 13 / 19,5 y se imprimen como 6, 13, 20 -- un eje de conteos con
    saltos irregulares, que en una sustentación se lee como descuido. Múltiplo
    de 4 garantiza que los cuatro cuartos sean enteros.
    """
    return max(4, -(-valor // 4) * 4)


class CalcularMetricasTesis:
    def __init__(self, repositorio: TesisRepository):
        self._repo = repositorio

    def ejecutar(self, cohorte: str = COHORTE_POR_DEFECTO) -> ResumenTesisDTO:
        corpus = self._repo.obtener_corpus()
        cohortes = {c.clave: c for c in corpus.cohortes}
        elegida = cohortes.get(cohorte) or cohortes[COHORTE_POR_DEFECTO]
        claves = set(elegida.claves_hu)
        filas = [f for f in corpus.filas if f.hu_key in claves]
        if not filas:                       # cohorte vacía: no se inventa nada
            filas = list(corpus.filas)

        drc_pre, drc_post = self._drc(filas, "pre"), self._drc(filas, "post")
        desglose = self._estado_defectos_severidad(corpus)
        return ResumenTesisDTO(
            indice_cobertura_pruebas=self._cobertura(filas),
            # El indicador 2 se alimenta de la EJECUTABILIDAD ESTRUCTURAL del
            # guion (371/455 casos con acción y resultado), no de ejecuciones
            # reales. Se llamaba "Índice de ejecuciones de pruebas" y el nombre
            # era falso: no contaba ni una sola ejecución. Renombrado por
            # decisión de diseño para que el nombre diga lo que
            # el número mide. Lo que sí cuenta ejecuciones es
            # `viabilidad_operativa_control` (762/771), métrica secundaria.
            indice_ejecutabilidad_estructural=self._ejecutabilidad_estructural(filas),
            viabilidad_operativa_control=self._ejecuciones(corpus, filas),
            estado_defectos_global=self._estado_defectos(corpus),
            estado_defectos_por_severidad=desglose,
            total_defectos_detectados=len(corpus.defectos),
            total_defectos_mitigados=sum(d.mitigados for d in desglose),
            maximo_defectos_severidad=_techo_entero(
                max((d.total_detectados for d in desglose), default=1)),
            severidad_mas_mitigada=(
                max(desglose, key=lambda d: d.ratio_estado) if desglose else None),

            densidad_requerimiento_caso=(drc_pre, drc_post),
            drc_pre=drc_pre,
            drc_post=drc_post,
            total_casos_normativos=corpus.composicion.casos_gobierno,
            casos_sin_guion=corpus.composicion.casos_sin_guion,
            casos_sin_accion=corpus.composicion.casos_sin_accion,
            casos_no_ejecutables=(corpus.composicion.casos_sin_guion
                                  + corpus.composicion.casos_sin_accion),
            total_casos_funcionales_humanos=corpus.composicion.casos_funcionales_humanos,
            total_casos_funcionales_agente=corpus.composicion.casos_aprobados_agente,
            casos_rechazados_revision=corpus.composicion.casos_rechazados_agente,
            detalle_por_hu=self._detalle(filas),
            cohorte_clave=elegida.clave,
            cohorte_nombre=elegida.nombre,
            n_hu=len(filas),
            n_criterios=sum(f.criterios for f in filas),
            n_defectos_auditados=sum(f.defectos_pre for f in filas),
            titulos_gobierno=list(corpus.composicion.titulos_gobierno),
            umbral_hu_gobierno=corpus.composicion.umbral_hu_gobierno,
            hu_excluidas=list(corpus.hu_excluidas),
            avisos=list(corpus.avisos),
            cohortes_disponibles=[
                {"clave": c.clave, "nombre": c.nombre,
                 "n": len([f for f in corpus.filas if f.hu_key in set(c.claves_hu)]),
                 "nota": c.nota}
                for c in corpus.cohortes
            ],
        )

    # ── Los cuatro indicadores ────────────────────────────────────────────
    def _cobertura(self, filas: list[FilaTesis]) -> IndicadorComparativo:
        crit = sum(f.criterios for f in filas)
        pre = _pct(sum(f.cubiertos_pre for f in filas), crit)
        post = _pct(sum(f.cubiertos_post for f in filas), crit)
        return IndicadorComparativo(
            nombre="Índice de cobertura de pruebas", sigla="Cobertura",
            valor_pre=pre, valor_post=post, unidad="%",
            delta_absoluto=post - pre,
            delta_porcentual=(post / pre - 1) * 100 if pre else 0.0,
            n_muestra=len(filas),
            descripcion_metodologica=(
                "Evaluación semántica automatizada, criterio por criterio, del "
                "histórico humano y de los casos de Gio sobre los mismos "
                "criterios. No la afectan los casos normativos: esas "
                "verificaciones no cubren criterios de ninguno de los dos lados."
            ),
            detalle_pre=f"{sum(f.cubiertos_pre for f in filas)}/{crit} criterios",
            detalle_post=f"{sum(f.cubiertos_post for f in filas)}/{crit} criterios",
        )

    def _ejecutabilidad_estructural(self, filas: list[FilaTesis]) -> IndicadorComparativo:
        pre_n = sum(f.casos_pre for f in filas)
        post_n = sum(f.casos_post for f in filas)
        pre = _pct(sum(f.casos_pre_ejecutables for f in filas), pre_n)
        post = _pct(sum(f.casos_post_ejecutables for f in filas), post_n)
        # OJO con la etiqueta: esto son los NO ejecutables, que incluye tanto
        # los que no tienen guion como los que lo tienen pero sin acción o sin
        # resultado. Llamarlos "sin guion" sobreestimaría ese hallazgo.
        no_ejecutables = pre_n - sum(f.casos_pre_ejecutables for f in filas)
        return IndicadorComparativo(
            # Nomenclatura OFICIAL del documento de tesis, fijada por el
            # tesista (2026-09-16). Ojo: el nombre habla de ejecuciones y el
            # indicador no cuenta ninguna -- mide si el guion está bien formado
            # para PODER ejecutarse. Se mantiene por consistencia con la matriz
            # de variables del documento, y la salvedad queda dicha en la
            # descripción metodológica de abajo, que se muestra en pantalla.
            # El campo del DTO sí se llama por lo que mide
            # (`indice_ejecutabilidad_estructural`): el código no necesita
            # heredar la ambigüedad de la etiqueta.
            nombre="Índice de ejecuciones de pruebas",
            sigla="Ejecuciones",
            valor_pre=pre, valor_post=post, unidad="%",
            delta_absoluto=post - pre,
            delta_porcentual=(post / pre - 1) * 100 if pre else 0.0,
            n_muestra=len(filas),
            descripcion_metodologica=(
                "Porcentaje de casos de prueba cuyo diseño cumple la "
                "estructura Gherkin mínima para ejecutarse sin reprocesos. "
                "Verificación sintáctica determinista, sin LLM: un caso es "
                "ejecutable por un QA que no lo escribió si el guion existe y "
                "declara acción (When) y resultado verificable (Then). Mide el "
                "DISEÑO del caso, no su corrida en ambiente de test: ninguna "
                "ejecución entra en esta cuenta --las ejecuciones reales están "
                "en Viabilidad operativa--. Se mide solo sobre casos "
                "FUNCIONALES: el agente no genera verificaciones normativas, "
                "así que compararlo contra el total humano no compararía lo "
                "mismo."
            ),
            detalle_pre=f"{sum(f.casos_pre_ejecutables for f in filas)}/{pre_n} casos "
                        f"· {no_ejecutables} no ejecutables",
            detalle_post=f"{sum(f.casos_post_ejecutables for f in filas)}/{post_n} casos",
        )

    def _ejecuciones(self, corpus: CorpusTesis, filas: list[FilaTesis]) -> IndicadorComparativo:
        # Pre sí se recorta por cohorte: son tests de esas HU.
        plan = sum(f.tests_plan for f in filas)
        pre = _pct(sum(f.tests_ejecutados for f in filas), plan)
        # Post no: la capacidad demostrada y la carga normativa son del corpus
        # entero (ver nota del módulo).
        capacidad = corpus.capacidad_demostrada
        demanda = (corpus.composicion.casos_aprobados_agente
                   + corpus.composicion.casos_gobierno)
        post = min(100.0, _pct(capacidad, demanda))
        exceso = demanda - capacidad
        return IndicadorComparativo(
            nombre="Viabilidad operativa de ejecución", sigla="Capacidad",
            valor_pre=pre, valor_post=post, unidad="%",
            delta_absoluto=post - pre,
            delta_porcentual=(post / pre - 1) * 100 if pre else 0.0,
            n_muestra=len(corpus.filas),
            descripcion_metodologica=(
                f"Compromiso operativo: la demanda Post son los "
                f"{corpus.composicion.casos_aprobados_agente} casos funcionales "
                f"aprobados del agente MÁS los {corpus.composicion.casos_gobierno} "
                "normativos, que no desaparecen porque el agente escriba los "
                f"funcionales. Contra {capacidad} tests de capacidad demostrada, "
                f"excede en {exceso} ({_pct(exceso, capacidad):+.1f}%). El Post se "
                "reporta sobre el corpus entero y no sobre la cohorte: la "
                "capacidad y la carga normativa no se recortan por muestra."
            ),
            detalle_pre=f"{sum(f.tests_ejecutados for f in filas)}/{plan} tests cubiertos",
            detalle_post=f"{capacidad} capacidad / {demanda} demanda",
            sentido="neutro",
        )

    def _estado_defectos(self, corpus: CorpusTesis) -> IndicadorComparativo:
        """
        Estado de defectos: el inventario real contra lo que el agente mitiga.

        **Cambio del 2026-09-16, decidido por el tesista.** Antes el Post era
        `total - mitigados` = 30, rotulado "defectos proyectados". Eso es un
        contrafáctico --cuántos quedarían-- y no corresponde a ningún conjunto
        auditable: no existen 30 defectos que alguien pueda abrir y revisar.
        Ahora el Post son los 27 efectivamente mitigados, que sí son un
        conjunto concreto, validado uno por uno y exportable. La proyección no
        se reporta en ninguna pantalla.

        Ojo con la lectura: el Pre (57) y el Post (27) NO son la misma magnitud
        medida dos veces. El Post es un SUBCONJUNTO del Pre, así que la tarjeta
        no los rotula "Pre-Test / Post-Test" ni muestra un cambio porcentual
        --"57 → 27" se leería como una caída del 53% que nunca ocurrió--. Por
        eso viajan `etiqueta_pre`, `etiqueta_post` y `delta_etiqueta`.

        Un defecto cuenta como MITIGADO cuando su validación humana es
        estrictamente 'Evitable'. Los 'Parcialmente evitable' y el 'No
        evitable' entran al denominador pero NO al numerador: es el criterio
        conservador del estudio, y contar la categoría de la duda inflaría el
        resultado justo donde el método es más débil.

        Sobre por qué NO se exige además que el defecto tenga un caso señalado
        por el juez: ese campo lo llena el LLM, y queda vacío precisamente en
        los defectos donde el arbitraje humano SUBIÓ el veredicto a 'Evitable'
        (el juez había dicho 'Parcialmente' o 'No evitable' y no nombró
        ninguno). Exigirlo borraría 5 de los 27 -- es decir, borraría el
        arbitraje humano, que es justamente lo que da rigor al indicador. Esos
        5 se muestran identificados en la pantalla de auditoría en vez de
        descontarse en silencio.

        El Pre es el inventario completo, y ninguno de esos 57 fue prevenido
        por las pruebas del equipo: eso no es un truco, es la definición de la
        muestra --se parte del listado de defectos que LLEGARON A PRODUCCIÓN--.
        """
        total = len(corpus.defectos)
        mitigados = sum(1 for x in corpus.defectos
                        if x.veredicto == _VEREDICTO_CORREGIDO)
        abiertos = sum(1 for x in corpus.defectos if _abierto(x.estado))
        cerrados = sum(1 for x in corpus.defectos if _cerrado(x.estado))
        sin_caso = sum(1 for x in corpus.defectos
                       if x.veredicto == _VEREDICTO_CORREGIDO and not x.caso_agente)
        return IndicadorComparativo(
            nombre="Estado de defectos", sigla="Defectos",
            valor_pre=float(total), valor_post=float(mitigados), unidad="conteo",
            delta_absoluto=float(mitigados),
            delta_porcentual=_pct(mitigados, total),
            etiqueta_pre="Llegaron a producción",
            etiqueta_post="Mitigados por NEXUS",
            delta_etiqueta=f"{_pct(mitigados, total):.1f}% de los {total}",
            n_muestra=corpus.hu_con_trazabilidad_defectos,
            descripcion_metodologica=(
                f"Cantidad de defectos reales del histórico frente a los que "
                f"las pruebas del agente habrían mitigado. Las dos cifras no "
                f"son la misma magnitud medida dos veces: los {mitigados} son "
                f"un SUBCONJUNTO de los {total}, no un «después», y cada uno "
                f"es un defecto real que se puede abrir y revisar. Un defecto "
                f"cuenta como mitigado "
                f"cuando la validación humana lo clasifica como mitigable por "
                f"las pruebas del agente ({mitigados} de {total}); los "
                f"parcialmente mitigables y los no mitigables NO descuentan "
                f"--es la categoría de la duda, y descontarla inflaría la "
                f"mejora justo donde el método es más débil--. Muestra fija: "
                f"solo estas HU tienen trazabilidad de incidentes en Jira. De "
                f"los {mitigados} mitigados, {sin_caso} lo son por arbitraje "
                f"humano sin caso señalado por el juez, identificados en "
                f"Validar mitigación."
            ),
            detalle_pre=f"{total} defectos reales · {abiertos} abiertos, "
                        f"{cerrados} cerrados",
            detalle_post=f"{mitigados} de los {total}, validados uno por uno",
            sentido="mejor",   # mitigar más es mejor
        )


    def _estado_defectos_severidad(
        self, corpus: CorpusTesis
    ) -> list[DesgloseEstadoDefectos]:
        """La misma fórmula, por nivel de severidad."""
        total: dict[str, int] = {}
        corr: dict[str, int] = {}
        abie: dict[str, int] = {}
        cerr: dict[str, int] = {}
        for x in corpus.defectos:
            # El CSV trae "SIN_CLASIFICAR" en mayúsculas con guion bajo; se
            # normaliza acá y no en la vista, que no debe conocer el formato
            # de origen.
            sev = _ETIQUETA_SEVERIDAD.get(x.criticidad, x.criticidad or "Sin clasificar")
            total[sev] = total.get(sev, 0) + 1
            if x.veredicto == _VEREDICTO_CORREGIDO:
                corr[sev] = corr.get(sev, 0) + 1
            if _abierto(x.estado):
                abie[sev] = abie.get(sev, 0) + 1
            elif _cerrado(x.estado):
                cerr[sev] = cerr.get(sev, 0) + 1
        return [
            DesgloseEstadoDefectos(
                severidad=sev,
                total_detectados=total[sev],
                mitigados=corr.get(sev, 0),
                abiertos=abie.get(sev, 0),
                cerrados=cerr.get(sev, 0),
                ratio_estado=_pct(corr.get(sev, 0), total[sev]),
            )
            for sev in sorted(total, key=lambda s: _ORDEN_SEVERIDAD.get(s, 99))
        ]


    # ── Métricas de control ───────────────────────────────────────────────
    def _drc(self, filas: list[FilaTesis], lado: str) -> float:
        """Criterios cubiertos por caso funcional. Densidad, no cobertura."""
        if lado == "pre":
            casos = sum(f.casos_pre for f in filas)
            return sum(f.cubiertos_pre for f in filas) / casos if casos else 0.0
        # Denominador: casos APROBADOS, no generados. Un caso que la revisión
        # rechazó no cubre ningún criterio, así que contarlo hundiría la
        # densidad con casos que nunca se iban a usar.
        casos = sum(f.casos_post_aprobados for f in filas)
        return sum(f.cubiertos_post for f in filas) / casos if casos else 0.0

    def _detalle(self, filas: list[FilaTesis]) -> list[dict]:
        return [
            {
                "Key HU": f.hu_key,
                "Criterios Totales": f.criterios,
                "CRF Pre (%)": round(_pct(f.cubiertos_pre, f.criterios), 1),
                "CRF Post (%)": round(_pct(f.cubiertos_post, f.criterios), 1),
                "CEC Pre (%)": round(_pct(f.casos_pre_ejecutables, f.casos_pre), 1),
                "CEC Post (%)": round(_pct(f.casos_post_ejecutables, f.casos_post), 1),
                "Defectos Pre": f.defectos_pre,
                "Defectos Mitigados": f.defectos_mitigados,
                "Estado Umbral": "Reducido" if f.umbral_reducido else "Estándar",
            }
            for f in sorted(filas, key=lambda x: x.hu_key)
        ]
