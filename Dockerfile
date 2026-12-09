FROM python:3.12-slim
# DejaVu Sans Mono = server.py's fallback font; tzdata so the date and time are local
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core tzdata \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pillow
ENV TZ=Europe/Madrid PYTHONUNBUFFERED=1
WORKDIR /app
COPY dashboard dashboard
COPY web web
RUN python3 dashboard/test_server.py
EXPOSE 8000
CMD ["python3", "dashboard/server.py", "8000"]
