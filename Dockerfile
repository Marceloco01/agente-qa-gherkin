# Imagen de la app del agente de QA.
#
# Python 3.13-slim para que coincida con el intérprete donde el proyecto está
# verificado (los .pyc del repo son cpython-313). Cambiar de versión mayor acá
# es un cambio de entorno, no un detalle: hacerlo obliga a volver a probar.
FROM python:3.13-slim

# psycopg[binary] trae su propia libpq, así que no hace falta compilar nada.
# curl queda para el healthcheck; sin él el contenedor arranca "sano" aunque
# Streamlit haya muerto.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Las dependencias van en su propia capa: cambiar el código no reinstala nada.
# requirements-lock.txt es el que manda si existe (versiones exactas, generadas
# desde el venv que funciona). requirements.txt es el respaldo, sin fijar, y
# No conviene usarlo en un entorno productivo: una versión nueva de cualquier
# dependencia es exactamente el problema que un lock evita.
COPY requirements.txt requirements-lock.tx[t] ./
RUN if [ -f requirements-lock.txt ]; then \
        echo ">> instalando desde requirements-lock.txt (versiones fijas)"; \
        pip install --no-cache-dir -r requirements-lock.txt; \
    else \
        echo ">> AVISO: no hay requirements-lock.txt, se instala sin fijar versiones"; \
        pip install --no-cache-dir -r requirements.txt; \
    fi

COPY . .

# Usuario sin privilegios: si alguien alcanza ejecución dentro del contenedor,
# que no sea root.
RUN useradd --create-home --uid 10001 agente \
 && chown -R agente:agente /app
USER agente

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "frontend/streamlit_app.py", \
     "--server.port=8501", "--server.address=0.0.0.0"]
