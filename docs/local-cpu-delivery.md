# Entrega de proveedor local CPU

Esta guia describe la entrega base de PR #23. La seleccion actual por perfiles
y la topologia ingress estan en [la guia nueva](model-profiles-delivery.md).
El usuario aporto despues build/healthy, readiness interno y chat Qwen2.5
con SHA b11599c9c9a7e2af16d6778952e271f6f4b98ff9; la publicacion estable
de loopback no funciono entonces. Rendimiento/calidad/recuperacion pendientes.

Implementacion en `codex/local-cpu-inference`, basada en el head de PR
[#22](https://github.com/Jduroncortiz/jarvis-prototype/pull/22), SHA
`aebeb6c312c21da440ba895584f6e53d86b78f8b`, todavia sin integrar al iniciar
esta entrega. El nuevo PR apunta a esa rama para mostrar solo esta entrega.
Reorientar a main despues de integrar #22; este trabajo no hace merge.

## Artefactos fijados

La fuente de verdad es [local-cpu-lock.json](../config/local-cpu-lock.json).

| Artefacto | Valor |
|---|---|
| llama.cpp | `8bb3cf0d216a5ae48360179f2931daf284be4d01` |
| Imagen base | `python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258` |
| Modelo | `Qwen/Qwen2.5-1.5B-Instruct-GGUF` / `qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| Revision | `91cad51170dc346986eccefdc2dd33a9da36ead9` |
| SHA-256 GGUF | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| Tamano GGUF | 1117320736 bytes |

Metadatos consultados por el agente en el registro oficial Docker, API GitHub
y API del repositorio oficial Qwen. Descargar no forma parte de los tests.
[Commit](https://github.com/ggml-org/llama.cpp/commit/8bb3cf0d216a5ae48360179f2931daf284be4d01),
[revision del modelo](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9).

`build_runtime.py` rechaza commit incorrecto/fuentes modificadas, opciones
ausentes o `UNINITIALIZED` en CMakeCache y flags incompatibles en todos los
comandos de compilacion. Exige `-mavx` y `-msse4.2`; no usa `-march=native`.
En este commit, las condiciones GCC de ggml-cpu aplican cada flag segun su
opcion, por lo que F16C/FMA/AVX2/BMI2 desactivados no se agregan.
El build exporta CMakeCache, compile_commands y cpu-audit.json. UI precompilada,
HTTPS y subprocess del runtime C++ desactivados; no hay herramientas activadas.
Los paquetes apt se resuelven al construir: registrar versiones e ID de imagen
final, sin prometer builds bit a bit identicos entre fechas.

## Comportamiento

Interfaz -> coordinador -> proveedor `llama-cpp-local`. Mensajes independientes,
sin historial. Plantilla del modelo, instruccion en espanol, temperatura 0,
semilla 42, contexto 2048, salida 128 tokens, 4 hilos, cero capas GPU.
Se cuentan tokens reales con la plantilla antes de generar; exceso devuelve 400.
Respuesta incluye `usage`, `finish_reason` y `truncated`, visibles en evaluacion.
`fake-test` sigue siendo el proveedor por defecto del Compose basico, nunca
un fallback. Sin pagos, voz, agentes, herramientas ni documentos personales.

`/health` es liveness; `/ready` devuelve 503 si no esta disponible el modelo.
`provider_status` en /health es el ultimo estado observado, inicialmente
`unknown`; /ready hace la comprobacion activa, sin bloquear liveness.
El proveedor limita concurrencia a una solicitud (429), conecta en hasta 2 s
y aplica plazo total de 120 s al conteo y generacion (504). Caida/carga del
modelo: 503; respuesta upstream malformada: 502. No reintenta generacion.

Todos los lanzamientos del hijo pasan por una unica ruta que comprueba tamano
y SHA-256 antes de Popen: arranque, cancelacion, watchdog y recuperacion.
Modelo ausente/alterado bloquea cualquier lanzamiento y mantiene 503; requiere
restaurar el archivo verificado y reiniciar el supervisor desde el host.
El supervisor reinicia su hijo ante cancelacion del identificador y generacion
activos; reap/kill acotados y recarga del mismo modelo. Un
watchdog independiente de 122 s evita generaciones colgadas si Jarvis no
puede enviar cancelacion. Al recargar, readiness es 503 hasta completar carga.
Cancelar otra solicitud o una ya terminada no reinicia nada. No se usa el
socket Docker, privilegios ni shell arbitrario. El runtime no publica puertos;
su proceso C++ escucha loopback interno y el proxy en red Compose interna.
El proxy solo permite salud, conteo, generacion y cancelacion; no tools/router.

Un monitor detecta salidas inesperadas y registra codigo de salida o senal.
Espera 2 segundos antes de cada recuperacion, con un maximo de 3 intentos en
toda la vida del supervisor (no se reinicia el presupuesto despues de un
arranque correcto). Tras agotarlo queda `exhausted`/503, sin salir el supervisor
ni provocar un bucle por la politica restart de Docker. Los fallos de Popen
tienen el mismo limite; checksum invalido no se reintenta automaticamente.
Cancelacion y monitor serializan transiciones; una cancelacion antigua nunca
mata la generacion nueva ni duplica una recuperacion ya programada por caida.

Diagnostico JSON: motivo de lanzamiento, generacion, PID, commit, intentos,
verificacion fallida/errno, salida intencional o inesperada y agotamiento.
La salida del hijo se drena pero no se guarda ni reproduce: solo se permiten
categorias fijas de fallo de memoria, carga de modelo o argumentos, una vez
por generacion. No se registran prompts, respuestas ni texto arbitrario del hijo.

## Evidencia fisica aportada por el usuario

Primera entrega, no runtime/modelo de esta entrega:

- i7-3770, 4 cores/8 threads, 16 GB RAM, sin GPU util.
- Flags presentes: sse4_1, sse4_2, avx, f16c; ausentes: avx2, fma, bmi2, avx512.
  La compilacion inicial conserva F16C OFF. Detectar flags no valida el binario.
- Ubuntu Server 24.04.5 LTS, kernel 6.8.0-146-generic, amd64;
  Docker 29.9.0 y Compose 5.6.0, segun informe del usuario.
- SSD Samsung 128 GB nominales; HDD Seagate 500 GB, ext4 rw en `/srv/data`,
  453 GiB disponibles. El usuario confirma montaje automatico tras reiniciar.
- Tras reinicio Jarvis de la primera entrega vuelve a arrancar healthy y
  publicado exclusivamente en `127.0.0.1:8080`.
- Medicion previa: `docker stats --no-stream`, muestra puntual con fake-test,
  16,1 MiB RAM y 0,01 % CPU; no mide inferencia ni pico de memoria.
- WOL desde apagado no validado. No se cierran T02/T03 ni M0 automaticamente.

## Arranque y validacion en Ubuntu Server

Prerrequisitos: Docker/Compose, git y Python 3.12, acceso SSH. El usuario
ejecuta los comandos en el i7; estos comandos no son evidencia de ejecucion.

```bash
git fetch origin
git switch codex/local-cpu-inference
git rev-parse HEAD
lscpu
grep -m1 '^flags' /proc/cpuinfo
findmnt /srv/data
df -h /srv/data
mkdir -p /srv/data/jarvis/models
python3 scripts/download_model.py --profile qwen2.5-1.5b-instruct-q4_k_m /srv/data/jarvis/models
chmod 755 /srv/data/jarvis /srv/data/jarvis/models
chmod 644 /srv/data/jarvis/models/qwen2.5-1.5b-instruct-q4_k_m.gguf
sha256sum /srv/data/jarvis/models/qwen2.5-1.5b-instruct-q4_k_m.gguf
docker compose -f docker-compose.yml -f docker-compose.local.yml config
docker compose -f docker-compose.yml -f docker-compose.local.yml build
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d
docker compose -f docker-compose.yml -f docker-compose.local.yml ps
curl -i http://127.0.0.1:8080/health
curl -i http://127.0.0.1:8080/ready
curl -sS http://127.0.0.1:8080/api/chat -H 'Content-Type: application/json' \
  -d '{"message":"Explica en espanol que es una bicicleta."}'
```

Si /ready devuelve 503, esperar carga y revisar logs; nunca cambiar a fake
para ocultarlo. No iniciar si /srv/data no esta montado. El mount no se crea
automaticamente en Compose; archivos ausentes/checksum incorrecto dejan 503.

Desde Windows: `ssh -N -L 18080:127.0.0.1:8080 usuario@servidor`, abrir
`http://127.0.0.1:18080/`. Recopilar evidencia sin publicar datos personales.

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime cat /opt/evidence/cpu-audit.json
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime /opt/llama/llama-server --version
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime /opt/llama/llama-bench -m /models/qwen2.5-1.5b-instruct-q4_k_m.gguf -p 128,512 -n 128 -t 4 -ngl 0
docker compose -f docker-compose.yml -f docker-compose.local.yml logs --tail=50
```

Comprobar UID no root, `cap_drop: ALL`, read_only y red `internal: true` en
config. El operador puede usar `docker inspect` desde el host; no se monta
el socket en Jarvis. Intentar salida externa desde ambos contenedores debe
fallar y el chat debe seguir funcionando; registrar resultado real.

## Cancelacion y recuperacion fisica

Primero probar cancelacion activa y recarga; el probe comprueba aumento de
contador de reinicios, readiness y una respuesta posterior con el mismo modelo.

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime python /app/scripts/probe_recovery.py --mode cancel
JARVIS_MODEL_TIMEOUT=0.2 docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate jarvis-web
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime python /app/scripts/probe_recovery.py --mode timeout
JARVIS_MODEL_TIMEOUT=120 docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate jarvis-web
curl -i http://127.0.0.1:8080/ready
curl -sS http://127.0.0.1:8080/api/chat -H 'Content-Type: application/json' -d '{"message":"Responde solo hola."}'
```

El timeout corto es inyeccion de fallo para prueba; el valor normal es 120 s.
Si no se obtiene 504/reinicio/recuperacion, conservar fallo y no aceptar entrega.
Probar tambien caida y archivo ausente con directorio separado:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml stop llama-runtime
curl -i http://127.0.0.1:8080/health
curl -i http://127.0.0.1:8080/ready
curl -i http://127.0.0.1:8080/api/chat -H 'Content-Type: application/json' -d '{"message":"Hola"}'
docker compose -f docker-compose.yml -f docker-compose.local.yml start llama-runtime
mkdir -p /srv/data/jarvis/test-empty
JARVIS_MODELS_DIR=/srv/data/jarvis/test-empty docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate llama-runtime
curl -i http://127.0.0.1:8080/ready
printf 'modelo ficticio incorrecto' > /srv/data/jarvis/test-empty/qwen2.5-1.5b-instruct-q4_k_m.gguf
JARVIS_MODELS_DIR=/srv/data/jarvis/test-empty docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate llama-runtime
curl -i http://127.0.0.1:8080/ready
JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate llama-runtime
```

Caida/archivo ausente/checksum invalido deben dar /ready y chat 503 mientras
/health sigue 200. Esperar readiness tras restaurar y confirmar chat correcto.
Estas son acciones del operador; no se habilitan capacidades en Jarvis.
El archivo incorrecto se crea solo en test-empty, nunca sobre el GGUF validado.

## Evaluacion congelada y mediciones separadas

20 casos fijados en [spanish-cases.json](../evaluation/spanish-cases.json),
5 por grupo; [rubrica v1](../evaluation/rubric.md), maximo 120 y umbral 96.
No se han evaluado con el modelo. Salidas, tokens reales y truncamientos
quedan en JSONL junto a los hashes de casos y rubrica. Puntuar manualmente
con evaluador/fecha, incluir fallos; no descartar salidas truncadas.

```bash
mkdir -p evaluation/results
SHA=$(git rev-parse HEAD)
python3 scripts/evaluate.py --target chat --suite quality --jarvis-sha "$SHA" > evaluation/results/quality-chat.jsonl
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime python /app/scripts/evaluate.py --target runtime --suite performance --jarvis-sha "$SHA" > evaluation/results/performance-runtime-4.jsonl
python3 scripts/evaluate.py --target chat --suite performance --jarvis-sha "$SHA" > evaluation/results/performance-chat-4.jsonl
```

Runtime: SSE directo al hijo en loopback interno 8082, primer contenido no
vacio; TTFT y tiempo total del runtime. Chat: tiempo completo de /api/chat,
incluido conteo de tokens, coordinador y proxy, sin llamar a eso TTFT.
Tres calentamientos por serie y 20 muestras de rendimiento (10 textos cortos,
10 largos, orientativos de 128/512 tokens; informar conteos reales).
Registrar cold-start desde up hasta readiness por separado, sin limpiar cache
del sistema; no mezclarlo con warm. Para 8 hilos repetir tras:

```bash
LLAMA_THREADS=8 docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate llama-runtime
```

Esperar readiness, usar archivos nuevos y `--threads 8` en evaluate.py; restaurar
4 hilos al terminar. Los tokens/s deben calcularse con completion_tokens reales
y duracion de decode; no con caracteres ni con la latencia total del chat.

Memoria/CPU: en otra terminal, durante las series:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T llama-runtime python /app/scripts/sample_memory.py --seconds 600 > evaluation/results/memory.jsonl
```

Desde el host, usar el stream de stats en otra terminal y detenerlo al terminar:

```bash
docker stats --format '{{json .}}' $(docker compose -f docker-compose.yml -f docker-compose.local.yml ps -q) > evaluation/results/docker-stats.jsonl
```

El sampler de memoria toma una muestra por segundo; el stream de Docker depende
de la cadencia del motor. Informar pico del conjunto web+
runtime, RSS, cache/cgroup, memoria disponible/swap y espacio de modelo/imagen.
Objetivos sin confirmar: p95 TTFT <=15 s, p95 /api/chat <=90 s, pico conjunto
<=4 GiB sin OOM ni aumento de swap. Mem_limit no demuestra ese pico.

## Pruebas automatizadas y pendientes

`PYTHONPATH=src python3 -m unittest discover -s tests` no descarga modelos.
Regresiones, contrato local con runtime simulado, timeout total frente a goteo,
cancelacion/slot y errores HTTP; auditoria CMake rechaza opciones ignoradas.
Docker build/arranque y binario+GGUF en el i7 siguen pendientes hasta
aportar evidencia. No se confirma rendimiento ni compatibilidad fisica.

### Evidencia del agente

Revision del supervisor del PR #23 (12 de octubre de 2026): 41 tests correctos
en Windows/Python (12,086 s). Comprueban recarga con GGUF alterado/eliminado
sin nuevo Popen, watchdog y recuperacion con nueva verificacion, espera y limite
de intentos, cancelacion concurrente con salida y descarte de cancelaciones de
generaciones anteriores. Incluyen procesos reales de prueba que salen con
codigo 7 (no llama-server/modelo), monitor automatico y 503 sin upstream.
Ambos Compose y git diff --check correctos, con avisos LF/CRLF.
La compilacion WSL siguiente es evidencia de la revision anterior; esta correccion
no cambia commit, flags ni binario C++, y no repite inferencia ni pruebas fisicas.

- Revision inicial: Windows/Python, 31 tests correctos (10,816 s). Incluye regresiones de fake-test,
  HTTP, plazo total con respuesta por goteo, cancelacion real por HTTP sobre
  upstream simulado, liberacion del slot y recuperacion; tests de proceso hijo
  con Popen simulado, modelo ausente/checksum incorrecto y rubrica/casos.
  Tambien comprueba que UTF-8 no se expande antes del conteo del runtime.
- Compose basico y overlay local: configuracion correcta; diff --check correcto
  con avisos LF/CRLF de Windows.
- Linux WSL Ubuntu 24.04, GCC 13.3.0, CMake 3.31.6 temporal: commit verificado,
  fuentes sin cambios; CMakeCache valido para todas las opciones fijadas;
  225 comandos auditados, flags CPU exclusivamente `-mavx` y `-msse4.2`.
  Build de llama-server y llama-bench final correcto, UI embebida con 0 assets.
  --version y opciones de arranque comprobadas sin cargar modelo.
- CMake/GNU Make avisaron de clock skew por timestamps en el filesystem Windows;
  el build termino con codigo 0. La validacion en Docker sigue siendo distinta.
- Docker daemon local no disponible (`docker_engine` no existe); no se ha
  ejecutado build/arranque/healthcheck/chat de estos contenedores.
- No se descargaron pesos para validar; no se ha ejecutado GGUF ni benchmark
  de inferencia. WSL no es el i7: no confirma su compatibilidad ni rendimiento.

Parada: `docker compose -f docker-compose.yml -f docker-compose.local.yml down`.
