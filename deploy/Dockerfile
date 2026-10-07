FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    JARVIS_HOST=0.0.0.0 \
    JARVIS_PORT=8080 \
    JARVIS_MODEL_PROVIDER=fake-test \
    JARVIS_MODE=test \
    JARVIS_LOG_LEVEL=INFO

WORKDIR /app

COPY src/ /app/src/

EXPOSE 8080

CMD ["python", "-m", "jarvis"]
