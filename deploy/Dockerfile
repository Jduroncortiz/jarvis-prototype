FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    JARVIS_HOST=0.0.0.0 \
    JARVIS_PORT=8080 \
    JARVIS_MODEL_PROVIDER=fake-test \
    JARVIS_MODE=test \
    JARVIS_LOG_LEVEL=INFO \
    PYTHONTZPATH=""

WORKDIR /app

COPY requirements.auth.txt /app/requirements.auth.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.auth.txt
COPY requirements.tools-local.txt /app/requirements.tools-local.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.tools-local.txt \
    && python -c "from zoneinfo import ZoneInfo; from datetime import datetime; z=ZoneInfo('Europe/Brussels'); assert datetime(2026,1,15,tzinfo=z).utcoffset().total_seconds()==3600; assert datetime(2026,7,15,tzinfo=z).utcoffset().total_seconds()==7200"
RUN mkdir /state && chown 10001:10001 /state && chmod 700 /state

COPY src/ /app/src/
COPY config/ /app/config/

USER 10001:10001

EXPOSE 8080

CMD ["python", "-m", "jarvis"]
