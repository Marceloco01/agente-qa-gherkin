# Agente de IA para diseño de pruebas de software

Sistema que genera casos de prueba en formato Gherkin a partir de historias de
usuario de Jira, los somete a revisión humana y los publica en Xray vinculados
al Test Plan correspondiente. Incorpora recuperación aumentada (RAG) sobre el
histórico de casos del equipo, verificación de alucinación y tableros de
seguimiento del proceso de pruebas.

Incluye `application/evaluacion/`, el arnés de la evaluación
técnica que respalda el artículo de tipo *Technology and Code*
(ver `docs/EVALUACION_TECNICA.md`).

La inferencia corre de forma local sobre Ollama (`llama3.1:8b`). No se envían
datos a servicios externos de modelos.

---

## Arquitectura

Arquitectura hexagonal (puertos y adaptadores). La regla que la sostiene es una
sola: **las dependencias apuntan hacia adentro**. El dominio y los casos de uso
no conocen Jira, ni Xray, ni PostgreSQL, ni Streamlit; conocen interfaces.

| Capa | Carpeta | Responsabilidad |
|---|---|---|
| Dominio | `domain/` | Entidades y reglas propias del problema. Sin dependencias externas. |
| Puertos | `ports/` | Contratos que el núcleo necesita del exterior. |
| Casos de uso | `application/` | Orquestación. Acá vive todo el cálculo. |
| Adaptadores | `adapters/` | Implementaciones concretas de cada puerto. |
| Infraestructura | `infrastructure/` | Configuración, base de datos, migraciones, generación de reportes. |
| Interfaz | `frontend/` | Streamlit. Declarativa: no calcula indicadores. |

Dos consecuencias prácticas de este diseño:

- **Sustituir un proveedor de LLM es escribir un adaptador.** El resto del
  sistema depende de `ports/llm_provider.py`, nunca de una implementación.
  `infrastructure/fabrica_llm.py` es el único punto donde se resuelve cuál se
  usa.
- **Las pantallas no calculan.** Los indicadores se computan en
  `application/` y viajan resueltos hacia la vista. Esto evita la clase de
  error en que un tablero muestra un agregado obtenido sobre un conjunto
  distinto del que dice mostrar.

### Puertos definidos

| Puerto | Qué abstrae | Adaptador incluido |
|---|---|---|
| `issue_tracker` | Lectura y escritura de incidencias | Jira Cloud |
| `test_management` | Gestión de casos y planes de prueba | Xray Cloud |
| `llm_provider` | Inferencia y embeddings | Ollama |
| `repository` | Persistencia del flujo operativo | SQLAlchemy / PostgreSQL |
| `vector_store` | Búsqueda por similitud | pgvector |
| `tesis_repository` | Corpus del estudio comparativo | CSV |
| `resultados_documento` | Resultados por ciclo de prueba | CSV |

---

## Estructura

```
agente_qa/
├── domain/              Entidades y reglas de negocio
├── ports/               Contratos (interfaces abstractas)
├── application/         Casos de uso
│   ├── seguimiento/     Motor de métricas por historia
│   ├── tesis/           Cálculo de los indicadores del estudio
│   └── impacto/         Análisis comparativo agente vs. histórico
├── adapters/            Implementaciones de los puertos
│   ├── issue_tracker/   Jira Cloud, Xray Cloud
│   ├── llm/             Ollama
│   ├── repository/      SQLAlchemy
│   ├── vector_store/    pgvector
│   └── tesis/           Lectura del corpus
├── infrastructure/      Configuración, base de datos, reportes
│   ├── db/              Modelos ORM y migraciones Alembic
│   └── reportes/        Construcción de los libros de resultados
├── frontend/            Aplicación Streamlit
│   ├── pages/           Pantallas
│   └── comun/           Estilo institucional y gráficos SVG
├── scripts/             Extracción, ETL y generación de reportes
└── tests/               Pruebas unitarias y verificación de pantallas
```

---

## Puesta en marcha

### Requisitos

- Python 3.13
- PostgreSQL 16 o superior con la extensión `pgvector`
- Ollama con los modelos `llama3.1:8b` y `nomic-embed-text`

### Instalación

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

# requirements-lock.txt fija las versiones exactas con las que el sistema
# fue verificado. Es el que se instala. `requirements.txt` solo declara las
# dependencias sin versión, para regenerar el lock cuando corresponda.
pip install -r requirements-lock.txt

copy env.example .env          # Windows
# cp env.example .env          # Linux / macOS
```

Completar `.env` con las credenciales de Jira y Xray y la contraseña de la
base de datos. **El archivo `.env` no se versiona** (ver `.gitignore`).

### Base de datos

```bash
alembic upgrade head
```

### Ejecución

```bash
streamlit run frontend/streamlit_app.py
```

Para despliegue con Docker, ver `DESPLIEGUE.md`.

---

## Pruebas

```bash
pytest tests/
```

Las pruebas cubren los casos de uso, los adaptadores de Jira y Xray, y el
proveedor de LLM, todos contra dobles de prueba: ninguna requiere red ni
credenciales.

`tests/verificar_pagina_resultados_documento.py` es una verificación aparte.
Ejecuta una pantalla completa contra un Streamlit simulado y compara cada
indicador, celda por celda, contra la fuente de resultados publicada. Sirve
para detectar la discrepancia entre lo que el tablero muestra y lo que la
fuente dice, que es un error silencioso y difícil de ver a ojo.

```bash
python tests/verificar_pagina_resultados_documento.py
```

---

## Evaluación técnica (artículo)

El artículo describe el diseño del agente y una evaluación **técnica
automática** de los escenarios que genera: validez con el parser oficial de
Cucumber, decisiones de Vera, escenarios marcados por la verificación,
solapamiento léxico con los casos manuales, estabilidad, latencia y ablación
C0–C3. No usa evaluadores humanos y no afirma efectos sobre el proceso de
pruebas de la organización. Protocolo: `docs/EVALUACION_TECNICA.md`
(sección 0).

| Paso | Script | Quién |
|---|---|---|
| 1. Generar escenarios C0–C3 × 3 corridas | `scripts/evaluacion/01_generar.py` | Autor |
| 2. Análisis automático, tablas y Figura 4 | `scripts/evaluacion/05_analizar_automatico.py` | Asesora |
| Ejemplo de uso (historia sintética, Data Sheet 4) | `scripts/evaluacion/06_exportar_ejemplo.py` | Autor |
| Verificar el registro | `scripts/evaluacion/verificar_registro.py` | Cualquiera |

La evaluación ciega con dos analistas de QA (`02_hoja_criterios.py`,
`03_hojas_ciegas.py`, `04_analizar.py`) queda implementada y probada para una
fase posterior; sus resultados no forman parte del artículo enviado.

Configuraciones: **C0** agente completo; **C1** sin recuperación (RAG);
**C2** sin la compuerta de calidad Vera (genera aunque Vera bloquee);
**C3** sin verificación de alucinación. En todas, la recuperación excluye los
casos históricos de la propia historia evaluada.

**Módulos de la tesis que no respaldan el artículo.** `application/tesis/`,
las pantallas "Pre-Test / Post-Test", "Resultados" y "Punto 12" y los scripts
de indicadores pertenecen al trabajo de tesis. Sus cifras no forman parte de la evaluación técnica presentada en el artículo.

---

## Archivos de datos

Este paquete contiene código fuente, documentación técnica, plantillas y ejemplos sintéticos. Los archivos de datos del
corpus (CSV y libros de cálculo) no se incluyen, por tratarse de información
de un entorno productivo.

Las pantallas que dependen de un archivo ausente lo informan en pantalla en
lugar de fallar. Las que operan contra Jira, Xray y PostgreSQL funcionan con
normalidad una vez configuradas las credenciales.
