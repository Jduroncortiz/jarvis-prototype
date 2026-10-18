FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS build
RUN apt-get update && apt-get install -y --no-install-recommends git cmake make g++ binutils ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /source && git -C /source remote add origin https://github.com/ggml-org/whisper.cpp.git && git -C /source fetch --depth=1 origin a8d002cfd879315632a579e73f0148d06959de36 && git -C /source checkout --detach FETCH_HEAD
COPY config/recognition.json /app/config/recognition.json
COPY deploy/build_recognition.py /app/deploy/build_recognition.py
RUN python /app/deploy/build_recognition.py

FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src PYTHONTZPATH=""
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY requirements.auth.txt requirements.tools-local.txt requirements.voice.txt /app/
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.auth.txt -r requirements.tools-local.txt -r requirements.voice.txt
COPY --from=build /build/bin/whisper-cli /build/cpu-audit.json /opt/whisper/
COPY --from=build /source/LICENSE /opt/whisper/LICENSE-engine
COPY --from=build /build/CMakeCache.txt /build/compile_commands.json /opt/whisper/evidence/
RUN mkdir /state && chown 10001:10001 /state && chmod 700 /state
COPY src/ /app/src/
COPY config/ /app/config/
COPY scripts/prepare_vad.py /app/scripts/prepare_vad.py
RUN python /app/scripts/prepare_vad.py --directory /opt/jarvis-vad
USER 10001:10001
CMD ["python", "-m", "jarvis"]
