FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY src/jarvis/coding /app/src/jarvis/coding
COPY src/jarvis/__init__.py /app/src/jarvis/__init__.py
COPY scripts/telegram_tasks.py scripts/openclaw_dispatch.py /app/scripts/
RUN mkdir /bridge-state && chown 10001:10001 /bridge-state && chmod 700 /bridge-state
USER 10001:10001
CMD ["python", "scripts/telegram_tasks.py"]
