FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src PYTHONTZPATH=""
WORKDIR /app
COPY requirements.auth.txt requirements.tools-local.txt requirements.voice.txt /app/
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.auth.txt -r requirements.tools-local.txt -r requirements.voice.txt
RUN mkdir /state && chown 10001:10001 /state && chmod 700 /state
COPY src/ /app/src/
COPY config/ /app/config/
USER 10001:10001
CMD ["python", "-m", "jarvis"]
