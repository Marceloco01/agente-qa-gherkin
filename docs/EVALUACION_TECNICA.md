# Evaluación técnica del agente (artículo *Technology and Code*)

Versión del protocolo: 1.1.0. Hay que congelarla **antes** de generar el
primer escenario (paso 0). Después de eso no se cambia nada. Si algo tiene
que cambiar, se registra como desviación con fecha y motivo, y el artículo
lo informa.

## 0. Versión del artículo enviado: evaluación automática

El artículo enviado usa **solo medidas automáticas**, sin evaluadores humanos.
Las secciones 6 a 8 (evaluadores, hojas ciegas y su análisis) quedan para una
fase posterior y no se usan en el artículo.

Qué se mantiene de este protocolo: selección del corpus con filtro fijado antes
de generar (sección 4), exclusión de los casos propios en la recuperación,
configuraciones C0–C3 con 3 corridas (sección 5), registro encadenado y envío
del hash final a la asesora el mismo día.

Análisis, fijado antes de generar (`scripts/evaluacion/05_analizar_automatico.py`):

| Medida | Cómo se calcula |
|---|---|
| Validez Gherkin | proporción de escenarios aceptados por el parser oficial (`gherkin-official`) |
| Escenarios por historia | conteo en la corrida 1 |
| Vera | bloqueos por imagen, aprobadas/bloqueadas con el umbral 62, distribución del puntaje, consistencia de la decisión entre evaluaciones |
| Verificación | proporción de escenarios marcados; verificaciones no disponibles |
| Solapamiento con M | por historia, media sobre los casos manuales del mayor Jaccard de tokens con algún escenario generado (indicador léxico, **no** cobertura de criterios) |
| Estabilidad | DE del n.º de escenarios y Jaccard medio entre las 3 corridas |
| Latencia | segundos por historia y por etapa |
| Recuperación y fuga | similitud de los casos recuperados; casos propios descartados; corridas sin RAG |

Comparaciones pareadas por historia (historias aprobadas por Vera en C0,
corrida 1): C0 vs C1 en validez, escenarios por historia, proporción marcada y
solapamiento; C0 vs C3 en validez, escenarios por historia y solapamiento.
Wilcoxon de rangos con signo, biserial de rangos, IC 95 % bootstrap por
historia (2000 réplicas) y Holm sobre las 7 pruebas. C2 en las historias que
Vera bloqueó se describe sin prueba.

Corrección v1.2.1: antes de validar los casos manuales se reconstruye la
cabecera `Scenario: <título>` que Xray guarda aparte (110 de 115 casos no la
tenían en la exportación). Los resultados de la v1.2.0 quedan archivados como
resultado original.

No hay participantes humanos: el dictamen 00220-2026/CEI-EIS cubre el uso de
los registros. El corpus y los escenarios no se publican; se publica
`metricas_por_historia.csv`, que no contiene texto.

## 1. Qué mide y qué no mide

Mide la calidad técnica de los escenarios Gherkin que genera el agente a partir
de historias de usuario ya cerradas, y la compara con los casos manuales que el
equipo escribió para esas mismas historias. Por ablación, mide además cuánto
aporta cada componente (recuperación, compuerta Vera, verificación de
alucinación).

**No** mide efectos sobre el proceso de pruebas de la organización: tasa de
pases, defectos, tiempos del equipo, etc. El artículo no hace afirmaciones de
ese tipo y no usa ningún dato del pre-test ni del post-test de la tesis.

## 2. Roles

| Rol | Quién | Qué hace | Qué **no** hace |
|---|---|---|---|
| Autor | Estudiante | Arma el corpus anonimizado, ejecuta la generación y las hojas ciegas | No ve las hojas completadas antes del análisis; no conserva la clave ciega |
| Responsable de datos | Líder de QA de la organización (o quien administre Jira/Xray) | Exporta las historias y los casos manuales con el filtro pre-registrado y envía la exportación **directamente a la asesora** | — |
| Evaluadores A y B | Dos profesionales de QA que no participaron en el desarrollo del agente ni son coautores | Fase 1 (criterios) y fase 2 (ciega), cada uno por separado | No hablan entre sí hasta la conciliación; no reciben la clave |
| Asesora | Dra. Liset Rodríguez Baca | Custodia la exportación original, los hashes, la clave ciega y las hojas; ejecuta el análisis | — |

## 3. Paso 0 — Pre-registro (antes de generar)

1. Fijar y escribir:
   - el filtro JQL del corpus (proyecto, rango de fechas de cierre, estado
     "Done", al menos un caso manual vinculado en Xray);
   - el tamaño objetivo (sección 9);
   - la semilla (`20261130`, salvo que se decida otra);
   - si habrá submuestra para C1–C3 y de qué tamaño.
2. Enviar a la asesora este documento, el hash SHA-256 del ZIP del código
   v1.1.0 y la salida de `ollama list` (digest de `llama3.1:8b` y de
   `nomic-embed-text`).
3. Recomendado: registrar el protocolo en OSF (osf.io, *preregistration*) y
   citar el enlace en el artículo. Frontiers valora el pre-registro, aunque
   no lo exige para este tipo de artículo.

Parámetros congelados del agente:

| Parámetro | Valor |
|---|---|
| Modelo | `llama3.1:8b` (registrar el digest) |
| Embeddings | `nomic-embed-text` |
| Umbral Vera | `UMBRAL_SCORE_HU=62` |
| Recuperación | top-k = 3, sin casos de la propia historia |
| Temperatura de generación | 0.2; verificación 0.0 (valores del código) |

Nada de esto se ajusta después de ver resultados.

## 4. Paso 1 — Corpus

**Selección.** Se incluyen todas las historias que cumplen el filtro
pre-registrado, sin elegirlas a mano. Si son más que el objetivo, se toma una
muestra aleatoria con la semilla. Si son menos, se usan todas y se informa.
Se excluyen las historias que se usaron para afinar los prompts o el umbral
durante el desarrollo, y la lista de excluidas se informa.

**Exportación.** La hace el responsable de datos, que envía a la asesora el
archivo original y su hash. El autor trabaja sobre una copia.

**Anonimización.** Los archivos se ubican en `datos_evaluacion/`, que no se
versiona.

- `corpus_historias.csv` (`codigo_historia,titulo,descripcion`):
  - el código es `H01`, `H02`, … asignado en orden aleatorio;
  - la descripción incluye los criterios de aceptación;
  - los nombres de la institución, de los sistemas, de las personas, las URL
    y las claves de Jira se reemplazan por marcadores como `[SISTEMA]`,
    `[ROL]` o `[URL]`;
  - fuera de eso, el texto no se edita.
- `casos_manuales.csv` (`codigo_historia,n,titulo,gherkin`): un escenario
  por fila, con la misma anonimización.
- `clave_corpus_PRIVADA.csv` (`codigo_historia,hu_key_original`): solo
  sirve para excluir del RAG los casos de la propia historia. **No se
  publica ni se envía a los evaluadores.**

**Control.** La asesora coteja 10 historias elegidas al azar contra la
exportación original. Comprueba que la anonimización no cambió el sentido y
que los casos manuales son los vinculados en Xray.

**Índice vectorial.** El índice pgvector contiene el histórico de casos del
equipo. Antes de generar se registran el número de filas y la fecha de la
última carga. Durante la evaluación no se escribe en el índice.

## 5. Paso 2 — Generación (autor)

```bash
python scripts/evaluacion/01_generar.py \
    --historias datos_evaluacion/corpus_historias.csv \
    --clave-privada datos_evaluacion/clave_corpus_PRIVADA.csv \
    --registro datos_evaluacion/registro_corridas.jsonl
```

- Ejecuta cada historia en las configuraciones C0, C1, C2 y C3, 3 corridas
  por configuración, en orden aleatorio. Si se interrumpe, se relanza y
  retoma donde quedó.
- La primera línea del registro guarda:
  - el hash del corpus y el hash del código;
  - la versión de Ollama y los digests de los modelos;
  - el umbral, Python y el sistema operativo.
- Cada corrida registra:
  - la decisión y el puntaje de Vera;
  - los escenarios, las marcas del verificador y los casos recuperados (id y
    similitud);
  - los casos propios descartados, si el RAG estuvo disponible, y los
    tiempos por etapa.
- El registro está encadenado por SHA-256: editar, borrar o insertar una línea
  rompe la cadena (`verificar_registro.py`).
- **Al terminar, el autor envía a la asesora el hash final que imprime el
  script, ese mismo día.** Así una regeneración posterior de toda la cadena se
  detecta.

Reglas de la ejecución:

| Configuración | Recuperación | Vera | Verificación |
|---|---|---|---|
| C0 (completo) | sí, sin casos propios | sí; si bloquea, no genera | sí |
| C1 | no | sí; si bloquea, no genera | sí |
| C2 | sí, sin casos propios | se ejecuta y se registra, pero **genera siempre** | sí |
| C3 | sí, sin casos propios | sí; si bloquea, no genera | no |

Las corridas que terminan con error quedan registradas como `tipo: error` y se
reintentan al relanzar. Su número se informa.

## 6. Paso 3 — Fase 1 de los evaluadores: criterios y comprobabilidad

Esta fase se hace **antes de que los evaluadores vean un solo escenario**.

```bash
python scripts/evaluacion/02_hoja_criterios.py generar \
    --historias datos_evaluacion/corpus_historias.csv --salida para_evaluadores/
```

1. Cada evaluador recibe su `hoja_criterios_A.xlsx` o `hoja_criterios_B.xlsx`.
2. En cada historia marca si es comprobable tal como está escrita (SI/NO) y
   lista sus criterios comprobables.
3. **Envía el archivo directamente a la asesora.**
4. La asesora arma la plantilla de conciliación:
   ```bash
   python scripts/evaluacion/02_hoja_criterios.py conciliar \
       --hoja-a hoja_criterios_A.xlsx --hoja-b hoja_criterios_B.xlsx \
       --salida conciliacion_fase1.xlsx
   ```
5. Los evaluadores concilian juntos los criterios y el consenso de
   comprobabilidad. Luego se exporta:
   ```bash
   python scripts/evaluacion/02_hoja_criterios.py exportar \
       --conciliacion conciliacion_fase1.xlsx --salida datos_evaluacion/
   ```
   La exportación produce `criterios_conciliados.csv` y
   `comprobabilidad_conciliada.csv`.

El kappa de comprobabilidad se calcula con las hojas independientes, es decir,
con las columnas `evaluador_A` y `evaluador_B`.

## 7. Paso 4 — Fase 2: evaluación ciega

```bash
python scripts/evaluacion/03_hojas_ciegas.py generar \
    --registro datos_evaluacion/registro_corridas.jsonl \
    --historias datos_evaluacion/corpus_historias.csv \
    --manuales datos_evaluacion/casos_manuales.csv \
    --criterios datos_evaluacion/criterios_conciliados.csv \
    --salida para_evaluadores/            # opcional: --submuestra 20
```

**Qué se evalúa.**
- Solo la **corrida 1** de cada configuración (pre-registrado). La estabilidad
  entre las 3 corridas se mide de forma automática.
- Un conjunto es la colección de escenarios de una historia que proviene de
  una sola fuente: M (manual), C0, C1, C2 o C3.
- C0 y M se evalúan en todas las historias.
- C2 se evalúa además en todas las historias que Vera bloqueó.
- C1, C2 y C3 se evalúan en todas las historias o en la submuestra
  pre-registrada.

**Cegamiento.**
- Cada conjunto lleva un código aleatorio (`S-XXXXX`).
- Se omiten los títulos de los escenarios.
- El formato Gherkin se normaliza: sin comentarios, sin etiquetas y con
  sangría uniforme.
- El orden se baraja por separado para cada evaluador.
- Los evaluadores pueden marcar el "origen percibido" (PERSONA, HERRAMIENTA o
  NO_SE) para estimar si el cegamiento funcionó.

**Custodia.**
- `clave_ciega.csv` se envía **solo a la asesora**. Su hash queda en el
  registro; el análisis rechaza una clave distinta.
- El autor borra su copia de la clave después de enviarla.
- Cada evaluador recibe su `hoja_ciega_A.xlsx` o `hoja_ciega_B.xlsx` y la
  devuelve completa **a la asesora**.

**Juicios que se piden.**
- **Cobertura:** para cada criterio conciliado, si el conjunto lo verificaría
  (SI/NO).
- **Sin soporte:** para cada escenario, si afirma algo que no está en la
  historia (SI/NO).
- **Utilidad:** una nota de 1 a 5 por conjunto.

**Desacuerdos.** La asesora genera el archivo:

```bash
python scripts/evaluacion/03_hojas_ciegas.py desacuerdos \
    --hoja-a hoja_ciega_A.xlsx --hoja-b hoja_ciega_B.xlsx --salida desacuerdos.xlsx
```

Los evaluadores concilian solo esas filas, sin acceso a la clave. La
utilidad no se concilia: se promedian las dos notas.

## 8. Paso 5 — Análisis (asesora)

```bash
python scripts/evaluacion/04_analizar.py \
    --registro registro_corridas.jsonl --clave clave_ciega.csv \
    --hoja-a hoja_ciega_A.xlsx --hoja-b hoja_ciega_B.xlsx \
    --desacuerdos desacuerdos.xlsx \
    --comprobabilidad comprobabilidad_conciliada.csv \
    --manuales casos_manuales.csv --salida resultados/
```

El script verifica la cadena del registro y la clave, y luego escribe
`cifras_articulo.json` y `tablas_articulo.md`. Esas son las cifras que van al
artículo, sin retoques.

**Unidad de análisis:** la historia. Población principal: las historias que
Vera aprobó en C0, corrida 1.

| Medida | Definición |
|---|---|
| Cobertura | criterios cubiertos / criterios conciliados (consenso) |
| Escenarios sin soporte | escenarios sin soporte / escenarios (consenso) |
| Utilidad | media de las dos notas 1–5 |
| Validez sintáctica | escenarios aceptados por el parser oficial de Cucumber (`gherkin-official`) / escenarios |
| Estabilidad | DE del n.º de escenarios entre corridas; Jaccard medio de tokens entre pares de corridas |
| Latencia | mediana y RIC del tiempo total por corrida que generó |
| Vera | sensibilidad y especificidad frente al consenso de comprobabilidad (positivo = no comprobable); AUC del puntaje; κ |
| Verificador | sensibilidad y falsas alarmas frente al consenso "sin soporte" (C0) |
| Concordancia | κ de Cohen (cobertura, sin soporte), κ ponderado cuadrático (utilidad), sobre los juicios independientes |

**Comparaciones:**
- C0 frente a M, C1, C2 y C3 en cobertura, escenarios sin soporte y
  utilidad: 12 pruebas;
- Wilcoxon de rangos con signo pareado por historia;
- correlación biserial de rangos;
- IC 95 % por bootstrap de historias (2000 réplicas, semilla fija);
- corrección de Holm sobre las 12 pruebas;
- la hipótesis principal es la cobertura de C0 frente a M; las demás son
  secundarias;
- C2 frente a M se informa aparte en las historias que Vera bloqueó
  (descriptivo).

## 9. Tamaño de muestra

Para detectar un efecto pareado medio (d_z = 0.5) con potencia 0.80 hacen falta
unas 36 historias con α = 0.05 (Wilcoxon, eficiencia relativa 0.955). Con el
α del primer paso de Holm sobre 4 comparaciones (0.0125) hacen falta unas 51.

**Objetivo:** 60 historias en el corpus, para quedar con unas 50 aprobadas
por Vera.

Con submuestra de 20 historias en C1–C3, las ablaciones se informan como
estimaciones con IC y no como pruebas confirmatorias.

Carga aproximada por evaluador:
- 60 × 2 conjuntos (M y C0);
- 20 × 3 conjuntos de la submuestra;
- unos 10 conjuntos C2 de historias bloqueadas;
- en total, unos 190 conjuntos, cerca de 10 horas.

## 10. Qué se publica (Zenodo, con DOI) y qué no

**Se publica:**
- el código v1.1.0;
- `corpus_historias.csv` y `casos_manuales.csv` anonimizados;
- `registro_corridas.jsonl`;
- `clave_ciega.csv`, después del análisis;
- las hojas completadas, con evaluadores identificados como A y B;
- `criterios_conciliados.csv`, `comprobabilidad_conciliada.csv` y
  `desacuerdos.xlsx`;
- `cifras_articulo.json`.

**No se publica:**
- `clave_corpus_PRIVADA.csv`;
- la exportación original de Jira/Xray;
- nombres de la institución ni de personas;
- credenciales.

Antes de subir, buscar en todos los archivos el nombre de la institución, los
dominios de correo y los apellidos del equipo.

## 11. Ética

- La evaluación usa datos de una organización e incluye a dos evaluadores
  humanos. Hace falta:
  - el dictamen del Comité de Ética en Investigación que cubra el uso de los
    datos y la participación de los evaluadores;
  - la autorización escrita de la organización para usar y publicar el
    corpus anonimizado;
  - el consentimiento informado de los evaluadores.
- Los evaluadores no son coautores. Se los menciona en los agradecimientos, si
  aceptan.

## 12. Desviaciones

Toda desviación se anota en `datos_evaluacion/desviaciones.md` con la fecha,
qué cambió, por qué y si ocurrió antes o después de ver datos. El artículo las
informa todas.

Ejemplos de desviación:
- un cambio de umbral;
- una historia excluida después de la selección;
- una corrida repetida a mano.
