# Thermal Vital Sign Analyzer: generic container image (any Docker host with >= 2 GB RAM).
FROM python:3.10-slim

# System libraries OpenCV and MediaPipe need at runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    MAX_UPLOAD_MB=100

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a non-root user; uploads go to the system temp folder and are deleted after each analysis.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
# One worker (the models and MediaPipe are memory-heavy); long timeout because video analysis is slow.
CMD gunicorn --workers 1 --threads 2 --timeout 300 --bind 0.0.0.0:${PORT} app:app
