FROM python:3.12-slim
# DejaVu Sans Mono = la fuente de reserva de server.py; tzdata para que la fecha y la hora sean las de aquí
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core tzdata \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pillow
ENV TZ=Europe/Madrid PYTHONUNBUFFERED=1
WORKDIR /app
COPY dashboard dashboard
COPY web web
RUN python3 dashboard/test_server.py
EXPOSE 8000
CMD ["python3", "dashboard/server.py", "8000"]
