# Diseño exploratorio de septiembre de 2026 y diseño del artículo

Este documento existe para que nadie confunda dos análisis distintos que
conviven en el código.

## 1. Análisis retrospectivo exploratorio (septiembre de 2026)

Módulos: `infrastructure/reportes/pretest_posttest.py`,
`infrastructure/reportes/registro_pretest.py`,
`application/tesis/calcular_metricas_tesis.py`,
`scripts/armar_registros_con_keys.py` y la pantalla "Pre-Test / Post-Test".

Lo que dicen sus propios comentarios fechados:

| Fecha | Archivo | Contenido |
|---|---|---|
| 06/09/2026 | `pretest_posttest.py` | Corpus de 43 HU; el post-test era la salida del agente sobre esas mismas HU; "los casos del agente nunca se subieron ni se ejecutaron". |
| 16/09/2026 | `calcular_metricas_tesis.py` | "Índice de ejecuciones" medía ejecutabilidad estructural del guion; el estado de defectos post era un conjunto de defectos "mitigados". |
| 20/09/2026 | `armar_registros_con_keys.py` | Una versión previa del registro completaba la muestra con 13 filas simuladas (SIM-xx); 20 HU cerradas entre el 10/08 y el 11/09 tenían ejecuciones en curso. |
| 14/10/2026 | `frontend/streamlit_app.py` | Primera mención del diseño de 60 ciclos de prueba. |

## 2. Diseño del artículo (60 ciclos pre-test frente a 60 post-test)

Módulos: `application/tesis/hoja_datos.py`, `application/tesis/analisis_articulo.py`,
`application/tesis/estadistica.py`, `application/tesis/modelos_ajustados.py`,
`scripts/construir_hoja_datos.py`, `scripts/analisis_estadistico.py`,
`scripts/analisis_ajustado.py` y la pantalla "Resultados".

## 3. Pendiente para cerrar la trazabilidad

Completar `docs/plantilla_trazabilidad_postest.csv` con la exportación de
Jira/Xray de los ciclos PT1-PT60 (creador y fecha de creación de cada test,
fechas de ejecución, plan de pruebas) y publicarla, anonimizada, como Hoja de
datos 3. Esa tabla es la que demuestra que los casos del post-test fueron
generados por el agente y ejecutados dentro del periodo declarado.

Consulta JQL sugerida en Jira (ajustar el proyecto):

    issuetype = Test AND "Test Type" = Cucumber AND created >= "2026-08-03"
    AND created <= "2026-09-11" ORDER BY created ASC

Exportar al menos: clave del test, creado, creador (usuario o app de API),
Test Plan vinculado, Test Execution, estado final y fecha de ejecución.
