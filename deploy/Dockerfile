FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    JARVIS_HOST=0.0.0.0 \
    JARVIS_PORT=8080 \
    JARVIS_MODEL_PROVIDER=fake-test \
    JARVIS_MODE=test \
    JARVIS_LOG_LEVEL=INFO

WORKDIR /app

COPY requirements.auth.txt /app/requirements.auth.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.auth.txt
RUN mkdir /state && chown 10001:10001 /state && chmod 700 /state

COPY src/ /app/src/
COPY config/ /app/config/

USER 10001:10001

EXPOSE 8080

CMD ["python", "-m", "jarvis"]
