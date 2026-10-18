FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS build
RUN apt-get update && apt-get install -y --no-install-recommends git cmake make g++ ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /source && git -C /source remote add origin https://github.com/ggml-org/llama.cpp.git && git -C /source fetch --depth=1 origin 8bb3cf0d216a5ae48360179f2931daf284be4d01 && git -C /source checkout --detach FETCH_HEAD
COPY config/local-cpu-lock.json /app/config/local-cpu-lock.json
COPY deploy/build_runtime.py /app/build_runtime.py
RUN python /app/build_runtime.py

FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=build /build/bin/llama-server /build/bin/llama-bench /opt/llama/
COPY --from=build /build/cpu-audit.json /build/CMakeCache.txt /build/compile_commands.json /opt/evidence/
COPY config/local-cpu-lock.json /app/config/local-cpu-lock.json
COPY deploy/runtime.py /app/runtime.py
COPY config/model-profiles.json /app/config/model-profiles.json
COPY config/runtime-template-hashes.json /app/config/runtime-template-hashes.json
COPY src /app/src
COPY evaluation /app/evaluation
COPY scripts /app/scripts
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
USER 10001:10001
CMD ["python", "/app/runtime.py"]
