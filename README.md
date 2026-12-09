# Jarvis Prototype — Bounded-Latency Local CPU Voice & Web Assistant

[![CI](https://github.com/Jduroncortiz/jarvis-prototype/actions/workflows/ci.yml/badge.svg)](https://github.com/Jduroncortiz/jarvis-prototype/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![Docker Compose](https://img.shields.io/badge/Architecture-12%20Modular%20Compose%20Overlays-2496ED.svg)](docker-compose.yml)
[![Hardware: CPU-Only](https://img.shields.io/badge/Inference-100%25%20Local%20CPU%20(0%20EUR%20Cloud)-10b981.svg)](docs/architecture.md)

**Jarvis Prototype** is a self-hosted, privacy-preserving conversational and voice AI platform engineered to run **100% locally on consumer CPU hardware** (validated on an Intel Core i7-3770 with 16 GB RAM, zero discrete GPU, and zero paid cloud API dependencies).

It combines a multi-user web & SSE streaming workspace, an **adaptive bounded-deadline turn coordinator**, isolated **GGUF / `llama.cpp` CPU inference**, offline **VAD + Faster-Whisper STT + Piper neural TTS**, and **SSRF-hardened web retrieval** via a private **SearXNG** instance and structured Open-Meteo geocoding/weather tools.

---

## System Architecture

```mermaid
flowchart LR
    Client["Browser / Mobile PWA<br/>Text SSE + Half-Duplex Voice (VAD)"] <-->|"Loopback :8080 or<br/>Opt-in LAN TLS :443"| Ingress["jarvis-ingress<br/>TLS Termination & Relay"]

    subgraph InternalNet["Internal Docker Network (local-only: internal=true)"]
        Ingress --> Web["jarvis-web<br/>Multi-User Auth · CSRF/Origin<br/>Adaptive Turn Coordinator"]
        Web <-->|"Bounded Deadline"| LLM["llama-runtime<br/>llama.cpp GGUF Supervisor<br/>Persistent Model Library"]
        Web <-->|"Offline Audio"| Speech["Voice Workers<br/>Local VAD · Faster-Whisper STT<br/>Piper Neural TTS (ES/EN)"]
        Web <-->|"Scoped Jobs"| Tools["jarvis-tools<br/>SSRF-Guarded HTML Reader<br/>Prompt-Injection Sanitizer"]
    end

    subgraph EgressNet["Isolated Tool Egress"]
        Tools <--> SearXNG["Private SearXNG<br/>Self-Hosted Meta-Search"]
        Tools <--> Meteo["Open-Meteo API<br/>Country-Scoped Forecast"]
    end

    Ops["jarvis-ops (Opt-in :8444)<br/>FastAPI Ops & Quota Telemetry"] -.->|"Read-Only Metrics"| InternalNet
```

### Key Engineering Pillars

1. **Zero-Trust Network & Container Isolation (`docker-compose*.yml`)**
   - By default, only `jarvis-ingress` binds `127.0.0.1:8080`. Application logic (`jarvis-web`) and model runtimes (`llama-runtime`) reside exclusively on an `internal: true` Docker bridge with no direct internet egress.
   - 12 composable overlays (`local`, `models`, `voice`, `recognition`, `tools`, `search`, `app`, `home`, `https`, `ops`, etc.) enable capabilities incrementally without mutating base invariants.
2. **Bounded-Latency Coordinator & Turn Recovery (`src/jarvis/`)**
   - Enforces absolute wall-clock request ceilings across clarification turns, tool execution, and progressive continuations.
   - Decouples accepted turn execution from transient mobile HTTP/SSE disconnects so clients seamlessly recover in-flight or completed turns by owned turn identity.
3. **100% Local CPU Speech & LLM Pipeline**
   - Supports operator-managed GGUF profiles (e.g., Qwen2.5 CPU profiles) with hash verification, plus per-user UI/response language settings (ES/EN), browser VAD pre-warming, offline Faster-Whisper speech recognition, and low-latency Piper neural speech synthesis.
4. **SSRF-Hardened Web Retrieval & Provenance Contracts**
   - Blocks loopback, RFC 1918 private subnets, link-local/cloud metadata (`169.254.169.254`), IPv6/IPv4-mapped bypasses, and DNS rebinding (`tests/test_web_tools.py`), while tracking explicit source provenance per turn.

---

## Measured Local CPU & Validation Evidence

All runtime footprints, container limits, and timing benchmarks below are reproduced directly from the repository's delivery evidence without extrapolation across CPU microarchitectures:

- **Target Deployment Host ([`docs/model-profiles-delivery.md`](docs/model-profiles-delivery.md)):** Dell OptiPlex 7010 — **Intel Core i7-3770** (4C / 8T, 16 GB RAM, Ubuntu Server 24.04.5 LTS, AVX / SSE4.2, **no AVX2/FMA, no discrete GPU**, 0 EUR cloud budget).
- **Progressive Voice CPU Harness ([`docs/voice-progressive-evidence/README.md`](docs/voice-progressive-evidence/README.md)):** **Intel Core i9-12900H** (`CPUExecutionProvider` only, no GPU), running **real Silero VAD v5** + **real Piper 1.3.0 / ONNX Runtime 1.20.1** (ES `davefx` & EN `ljspeech`) against a controlled 4-segment STT/LLM fixture to isolate speech-pipeline overlap.

| Subsystem / Profile | Pinned Artifact & Size | Container / Process Budget | Verified Evidence & Source |
| :--- | :--- | :--- | :--- |
| **LLM Profile — `qwen2.5-1.5b-instruct-q4_k_m`** | GGUF `Q4_K_M` (`1,117,320,736` B / ~1.04 GiB, SHA-256 verified) | `4096 MiB` (`llama-runtime`, `LLAMA_THREADS=4`, `ctx=2048`) | Containers healthy, `/ready` HTTP 200 & browser chat verified on **i7-3770** ([`docs/model-profiles-delivery.md`](docs/model-profiles-delivery.md)) |
| **LLM Profile — `qwen35-4b-hauhaucs-q4km`** | GGUF `Q4_K_M` (`2,707,513,696` B / ~2.52 GiB, `--reasoning off`) | `6144 MiB` (`6464 MiB` combined with `jarvis-web` `256 MiB` + `jarvis-ingress` `64 MiB`) | Pinned `llama.cpp` (`8bb3cf0d`, AVX/SSE4.2 only, AVX2/FMA OFF) template & profile lock verified ([`docs/model-profiles-delivery.md`](docs/model-profiles-delivery.md)) |
| **Offline STT — `whisper.cpp` `v1.7.6`** | `ggml-base.bin` (`147,951,465` B / ~141 MiB, multilingual ES/EN) | `1536 MiB` container cap; `60 s` hard deadline, `2` threads, `2 GiB` POSIX `RLIMIT_AS` | Built with `-march=x86-64 -mtune=generic`; disassembly audited free of VEX/AVX2/FMA/BMI2 ([`docs/voice-conversation.md`](docs/voice-conversation.md)) |
| **Progressive Neural TTS — Piper `1.3.0` + Silero VAD v5** | ONNX Runtime `1.20.1` (`CPUExecutionProvider`, ES `davefx` / EN `ljspeech`) | **155.5–179.1 MiB** measured peak worker RSS per segment (16 segments) | Time-to-first-audio (`playing` post-VAD) cut from **8,744–8,992 ms** → **5,384–5,912 ms** (worker synth **1.19–1.52 s**/segment on i9 CPU harness; [`docs/voice-progressive-evidence/`](docs/voice-progressive-evidence/README.md)) |
| **Private Search & Reader — `SearXNG` + `jarvis-tools`** | Self-hosted SearXNG + SSRF-guarded HTML reader & Meteo client | `512 MiB` / `0.5` CPU (`searxng`) + `192 MiB` (`jarvis-tools`) | **417 passed / 1 skipped** in integrated Windows regression suite (`257.6 s`) + **444/445** in Linux coordinator suite ([`docs/coordinator-context-validation.md`](docs/coordinator-context-validation.md)) |

---

## AI-Assisted Engineering & Verification Workflow

This repository was developed using a structured, **evidence-gated AI-assisted engineering workflow** designed to keep autonomous and pair-programmed iterations deterministic, auditable, and regression-free:

- **Specification-First Milestones & ADRs:** Every capability starts as a scoped design & delivery contract in [`docs/`](docs/) (e.g., [`docs/architecture.md`](docs/architecture.md), [`docs/roadmap.md`](docs/roadmap.md), [`docs/decisions/`](docs/decisions/)), separating design assumptions, rollback procedures, and physical hardware acceptance gates.
- **Deterministic Offline Doubles (`fake-test`):** The base stack ships a deterministic model/tool double so full-stack coordination, authentication, CSRF/Origin checks, SSE streaming, and turn recovery run in milliseconds in CI without downloading multi-gigabyte GGUF weights.
- **Frozen Evaluation Corpora & Quantitative Comparison Runners:** [`evaluation/web-corpus.json`](evaluation/web-corpus.json), [`scripts/evaluate_context_recovery.py`](scripts/evaluate_context_recovery.py), and [`scripts/compare_generation_context.py`](scripts/compare_generation_context.py) benchmark multi-turn context retention, geographic disambiguation, and web-tool latency across candidate GGUF models.
- **Multi-Layer Automated Regression Gates:**
  - **Compose Topology Parser Tests ([`tests/test_home_compose.py`](tests/test_home_compose.py)):** Executes `docker compose config --format json` across overlay combinations to mathematically assert port bindings, `internal: true` network isolation, and non-privileged containers.
  - **Security & Coordinator Unit Suite (`tests/test_*.py`):** Covers SSRF filtering, prompt-injection stripping, session/CSRF auth, deadline enforcement, and owned-turn state machines.
  - **Real Browser & Ops Telemetry (`tests/browser/*.cjs` & `jarvis-ops`):** Playwright end-to-end UI/voice workspace checks paired with an optional local agentic ops dashboard (`docker-compose.ops.yml`).

---

## Quick Start (Loopback Sandbox — No GPU or GGUF Required)

```bash
# 1. Configure environment (defaults to loopback-only http://127.0.0.1:8080)
cp .env.example .env
export JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080

# 2. Build core containers & bootstrap initial admin account interactively
docker compose build jarvis-web jarvis-ingress
docker compose run --rm --no-deps jarvis-web python -m jarvis.bootstrap

# 3. Launch stack and verify health
docker compose up -d
curl http://127.0.0.1:8080/health
# Open http://127.0.0.1:8080/login in your browser
```

### Running the Automated Test Suite

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.auth.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements.tools-local.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements.reader.txt

PYTHONPATH=src python -m unittest discover -s tests
```

---

## Documentation & Milestone Index (Español)

<details>
<summary><strong>Desplegar registro detallado de entregas, guías de validación física y documentación M0–M6</strong></summary>

### Entregas recientes y guías de validación

- Antes de medir #54 o actualizar #55–#57: [guía física única, runner corregido, tiempos y restauración](docs/web-physical-validation.md).
- [Procedencia de fuentes, cierre tras limpieza y recuperación: alcance y pruebas](docs/source-obligations-recovery.md).
- [País y nombre geográfico: contrato, consultas externas y seguimiento](docs/weather-country-contract.md).
- [Cometido y procedencia por turno](docs/turn-intent-recovery.md); [recuperación visible y voz, pruebas y guía física](docs/turn-visibility-recovery.md).
- Iteración sobre #54: [métricas, búsqueda y coordinación; referencia y límites](docs/web-efficiency.md) · [Entrega integrada C](docs/web-resolution-delivery.md).
- Correcciones sobre #51: [navegación móvil, recuperación de turnos y voz progresiva; guía de 12 overlays](docs/mobile-recovery-voice.md).
- Reorganización UI/UX sobre #50: [Conversación y Ajustes por rol](docs/ui-workspace.md).
- Idiomas, biblioteca GGUF y voz continua (#47+): [diseño](docs/language-voice-library-design.md) · [idiomas por cuenta](docs/per-user-languages.md) · [voz semidúplex con VAD local](docs/continuous-voice.md) · [biblioteca de modelos](docs/model-library.md).
- Lectura, presupuestos de respuesta y voz local: [entrega A](docs/response-reading.md) · [entrega B](docs/response-budgets.md) · [entrega C](docs/voice-conversation.md) · [muestras Piper](docs/voice-samples/README.md).
- Plazos, aclaraciones y coordinación (#39–#43): [completitud](docs/conversation-completion-delivery.md) · [plazo original](docs/task-deadline-correction.md) · [progreso de aclaraciones](docs/clarification-progress-delivery.md) · [contexto y suficiencia](docs/coordinator-context-validation.md) · [validación P0](docs/coordinator-p0-validation.md) · [turno actual](docs/current-turn-coordination.md) · [neutralidad](docs/content-neutrality.md) · [aclaraciones geográficas](docs/geographic-clarifications.md).
- Herramientas de Internet y búsqueda privada: [meteorología Open-Meteo](docs/internet-weather.md) · [SearXNG privado](docs/internet-search.md) · [entrega integrada](docs/internet-delivery.md) · [coordinación adaptativa](docs/adaptive-design.md) ([entrega](docs/adaptive-delivery.md)) · [continuidad](docs/continuity-delivery.md).

### Documentación base y arquitectura

- [Alcance y primera demostración](docs/scope.md)
- [Arquitectura y estructura propuesta](docs/architecture.md)
- [Hoja de ruta M0–M6 y 21 tareas](docs/roadmap.md)
- [Decisiones y cuestiones pendientes](docs/decisions/README.md)
- [Despliegue previsto](docs/deployment.md) y [Evaluación y aceptación](docs/evaluation.md)
- [Primera entrega ejecutable](docs/first-executable-delivery.md)
- [Conversación local por CPU](docs/local-cpu-proposal.md) · [Entrega CPU](docs/local-cpu-delivery.md) · [Perfiles CPU y prueba 4B](docs/model-profiles-delivery.md)
- [Acceso LAN optativo (`jarvis.home`, `JARVIS_LAN_IP`) y restauración](docs/lan-home.md)
- [Etapas A / B / C](docs/next-stage-plan.md): [Etapa A](docs/stage-a.md) · [Etapa B](docs/stage-b.md) · [Etapa C](docs/stage-c.md)
- [Autenticación multiusuario y HTTPS optativo](docs/multiuser-auth.md) · [Chat progresivo](docs/chat-navigation-fixes.md) · [Buscador general autohospedado](docs/general-search-proposal.md)
- [Activación asíncrona](docs/model-activation-state.md) · [Reloj local y pertinencia](docs/local-tools-relevance.md) · [Interfaz coherente y QA](docs/coherent-interface.md)

</details>

---

## License

Released under the [MIT License](LICENSE). Bundled third-party runtime notices are preserved in [`config/LICENSE-onnxruntime.txt`](config/LICENSE-onnxruntime.txt).
