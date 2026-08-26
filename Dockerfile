# Dockerfile del servicio `web` (Django) — ProDent
# Ver docker.md para las reglas generales de infraestructura del proyecto.

FROM python:3.12-slim

# Evita .pyc y fuerza salida sin buffer (logs legibles en `docker compose logs`)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencias del sistema necesarias para compilar psycopg2-binary y similares
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Instala dependencias de Python primero para aprovechar la caché de capas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia el resto del código (en desarrollo esto queda "tapado" por el
# volumen montado en docker-compose.yml, que habilita hot-reload)
COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
