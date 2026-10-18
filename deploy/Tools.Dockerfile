FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src PYTHONTZPATH=""
WORKDIR /app
COPY requirements.tools-local.txt /app/requirements.tools-local.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.tools-local.txt
COPY requirements.reader.txt /app/requirements.reader.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.reader.txt
COPY src/ /app/src/
COPY config/i18n-en.json /app/config/i18n-en.json
USER 10001:10001
CMD ["python", "-m", "jarvis.tools.service"]
