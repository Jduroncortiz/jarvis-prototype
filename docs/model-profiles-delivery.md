# Perfiles CPU y primera prueba Qwen3.5 4B

Rama `codex/cpu-model-profiles`, basada en el head de PR #23
`b11599c9c9a7e2af16d6778952e271f6f4b98ff9`, verificado abierto y en borrador.
El nuevo PR apunta a `codex/local-cpu-inference`; depende de #23 y, a su vez,
de #22. No se hace merge ni se cierran issues/M0. Arbol inicial limpio;
no se encontraron AGENTS.md en el repositorio ni en los ancestros consultados.

## Perfiles y artefactos

[model-profiles.json](../config/model-profiles.json) centraliza identidad,
repositorio/revision, archivo/tamano/SHA-256, arquitectura/plantilla, contexto,
salida/reserva, muestreo, modo de razonamiento y presupuesto de memoria.
`local-cpu-lock.json` conserva runtime, imagen por digest y flags sin actualizar.

| Perfil | Tamano exacto | Memoria runtime propuesta |
|---|---:|---:|
| qwen2.5-1.5b-instruct-q4_k_m | 1117320736 bytes | 4096 MiB |
| qwen35-4b-hauhaucs-q4km | 2707513696 bytes | 6144 MiB |

El 4B usa repositorio `HauhauCS/Qwen3.5-4B-Uncensored-HauhauCS-Aggressive`,
revision `c09cdbcdb1fefad6d335809d445621b5f5ba0c6e`, archivo
`Qwen3.5-4B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf` y SHA-256
`79e28ecacf84e75b6056cf4059636d435aa9eb67795780f7b7dbc7d32a962741`.
Estos valores proceden de la API LFS del archivo real, no de la tabla de la ficha.
Evidencia y URLs en [profile-artifact-evidence.json](../evaluation/profile-artifact-evidence.json).

El agente leyo 32 MiB de cabecera de cada archivo fijado con el lector GGUF
oficial del runtime, sin mapear tensores. Arquitecturas `qwen2`/`qwen35` y hashes
de plantilla registrados. El SHA-256 completo se obtiene al descargar en el i7
y se vuelve a comprobar antes de CADA lanzamiento/recuperacion del hijo.
El descargador requiere --profile, usa temporal unico, verifica y publica sin
sobrescribir. Solo reutiliza archivos completos que coincidan; un archivo
existente incorrecto produce error y debe apartarse explicitamente por el operador.

Un modelo activo, seleccion al arrancar; no hay cambio en caliente. Perfil
desconocido o malformado falla claramente. Alias CLI, peticion y nombre visible
derivan del perfil. Jarvis valida identidad completa del runtime antes de generar;
readiness comprueba alias, contexto y hash de la plantilla cargada via /props.
fake-test sigue explicito en Compose basico, sin fallback ni descarga automatica.

## CPU y respuesta directa

Runtime fijado `8bb3cf0d216a5ae48360179f2931daf284be4d01`: contiene arquitectura
qwen35 y admite enable_thinking, reasoning_effort y opciones --reasoning.
No se actualiza: se mantienen AVX/SSE4.2 y F16C/AVX2/FMA/BMI2/AVX512 OFF.
El perfil 4B usa --reasoning off, --chat-template-kwargs enable_thinking=false
y reasoning_effort=none en las peticiones. Contexto 2048, salida maxima 128,
reserva adicional 16 (Qwen2.5 conserva reserva 0), greedy temperatura 0/semilla 42
para comparar. No se afirma que ese muestreo sea optimo para el modelo.

La plantilla real del 4B fue renderizada por common_chat_templates_apply del
commit fijado, enlazado a las bibliotecas compiladas en WSL: prefijo de pensamiento
cerrado y distinto al modo thinking, exit 0. Esto verifica el mecanismo de
plantilla, no la carga/generacion del GGUF en el i7. Sin proyector de vision.
Respuesta vacia o razonamiento inesperado/truncado devuelve error, nunca se
convierte en respuesta inventada. Una respuesta directa no vacia cortada por
128 tokens se marca truncated y se conserva para evaluacion; no se oculta.
Timeout total, cancelacion, una inferencia y recuperacion acotada se conservan.

El termino "uncensored" es el nombre del autor, no una garantia de respuesta
universal ni de exactitud. Menos rechazos innecesarios y calidad requieren
evaluacion humana; los 20 casos y rubrica existentes no se modifican.

## Memoria

6144 MiB es un limite experimental del runtime 4B: los pesos ocupan unos
2,52 GiB, a los que se suman estado recurrente/KV, buffers, activaciones y
overhead de proceso. No se ha medido ese conjunto. Web 256 MiB + ingress
64 MiB dejan un limite de despliegue combinado de 6464 MiB, inferior a los
16 GiB instalados pero superior al objetivo inicial de 4 GiB. Ese objetivo
se revisa para la prueba 4B, NO se declara cumplido. Registrar pico real,
swap/OOM y carga del resto del servidor antes de aceptar el presupuesto.
profile_env.py genera perfil y limite coherentes; el runtime rechaza un
presupuesto de entorno distinto al perfil. El limite no demuestra consumo.

## Topologia y acceso

```text
Windows 127.0.0.1:18080 -> SSH operator@192.0.2.10 -> host 127.0.0.1:8080
  -> jarvis-ingress (bridge ingress-only + local-only)
  -> jarvis-web:8080 (solo local-only internal:true)
  -> llama-runtime:8081 (solo local-only internal:true)
  -> llama-server 127.0.0.1:8082 dentro de llama-runtime
```

Solo ingress publica el puerto en loopback. Su bridge de entrada tiene ruta
externa, pero el relay solo abre el destino fijado por el operador
JARVIS_RELAY_TARGET_HOST/PORT (por defecto jarvis-web:8080), nunca el destino
de la peticion HTTP. No es un proxy CONNECT ni un gateway IP. No hay socket
Docker, privilegios ni host networking. La red local-only permanece interna;
web/runtime no se conectan al bridge externo. DNS de servicio evita IP efimera.

Compose y un relay TCP real simulado verifican configuracion/forwarding; no
demuestran publicacion Docker ni aislamiento real. Estas pruebas fisicas siguen
pendientes. En la nueva topologia Ports null de jarvis-web es esperado: verificar
el puerto publicado en jarvis-ingress, ademas del curl desde el host.

## Evidencia aportada por el usuario

Dell OptiPlex 7010, i7-3770 4C/8T, 16 GB; AVX/SSE4.2/F16C, sin AVX2/FMA.
Ubuntu Server 24.04.5, SSD 128 GB, HDD 500 GB en /srv/data tras reinicio.
SSH operator@192.0.2.10 (jarvis-host), repo ~/proyectos/jarvis-prototype.
Con SHA b11599c...: build de ambas imagenes correcto, ambos contenedores
healthy, /ready HTTP 200 dentro de web, chat local confirmado en navegador.
Acceso temporal por IP interna 172.19.0.3 y SSH 18080; Docker solicitaba
loopback pero NetworkSettings.Ports era null sobre red exclusivamente interna.
No atribuir esto al agente ni a esta entrega. Rendimiento, calidad, cancelacion
y recuperacion completos siguen pendientes; WOL no se infiere de estas pruebas.

## Primer bloque en el i7

Sustituir COMMIT_EXACTO por el SHA completo entregado con el nuevo PR.
Los comandos de instalacion requieren escritura en /srv/data/jarvis/models.
En este i7 Docker se ejecuta con sudo. La funcion dc pasa explicitamente timeout,
hilos y directorio de modelos a Compose; sudo no conserva necesariamente esas
variables. Perfil y memoria se toman de .env.local, sin overrides heredados.

```bash
cd ~/proyectos/jarvis-prototype
git status --short
git fetch origin codex/cpu-model-profiles
git switch --detach COMMIT_EXACTO
git rev-parse HEAD
findmnt /srv/data
df -h /srv/data
python3 scripts/profile_env.py --profile qwen35-4b-hauhaucs-q4km > .env.local
python3 scripts/download_model.py --profile qwen35-4b-hauhaucs-q4km /srv/data/jarvis/models
sha256sum /srv/data/jarvis/models/Qwen3.5-4B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf
dc() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" \
    LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR="${JARVIS_MODELS_DIR:-/srv/data/jarvis/models}" \
    docker compose --env-file .env.local \
    -f docker-compose.yml -f docker-compose.local.yml "$@"
}
dc config
dc down
dc build
dc up -d
dc ps
curl -i http://127.0.0.1:8080/health
curl -i http://127.0.0.1:8080/ready
curl -sS http://127.0.0.1:8080/api/chat -H 'Content-Type: application/json' -d '{"message":"Responde en espanol: cuanto es 17 + 28?"}'
```

Conservar cambios locales: si git status no esta limpio, revisar antes de
cambiar de commit, sin reset/stash automatico. No continuar si el HDD no esta
montado. Guardar el checksum completo y el perfil de /health y /api/chat.
/ready puede dar 503 mientras carga; si persiste, revisar logs de categorias
del supervisor y /props/template via readiness, sin cambiar a fake-test.

Desde Windows, mantener abierto:

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:8080 operator@192.0.2.10
```

Abrir http://127.0.0.1:18080/. No usar la IP de ningun contenedor.

## Publicacion y aislamiento fisicos

```bash
sudo docker inspect "$(dc ps -q jarvis-ingress)" --format '{{json .NetworkSettings.Ports}}'
sudo docker inspect "$(dc ps -q jarvis-web)" --format '{{json .NetworkSettings.Networks}}'
sudo docker inspect "$(dc ps -q llama-runtime)" --format '{{json .NetworkSettings.Networks}}'
curl -i http://127.0.0.1:8080/ready
curl --max-time 3 http://192.0.2.10:8080/health
dc exec -T jarvis-web python -c 'import socket; socket.create_connection(("1.1.1.1",443),timeout=3)'
dc exec -T llama-runtime python -c 'import socket; socket.create_connection(("1.1.1.1",443),timeout=3)'
```

Esperado: ingress Ports contiene HostIp=127.0.0.1; web/runtime solo local-only;
curl loopback funciona y curl por LAN falla; las dos conexiones externas fallan.
No enviar prompts en la prueba de conectividad. Registrar resultados reales;
un fallo DNS por si solo no demuestra bloqueo de salida. Confirmar tambien
acceso SSH desde Windows y rechazo de acceso LAN directo al puerto 8080.

## Cancelacion, recuperacion y recursos

```bash
dc exec -T llama-runtime python /app/scripts/probe_recovery.py --mode cancel
JARVIS_MODEL_TIMEOUT=0.2 dc up -d --force-recreate jarvis-web
dc exec -T llama-runtime python /app/scripts/probe_recovery.py --mode timeout
JARVIS_MODEL_TIMEOUT=120 dc up -d --force-recreate jarvis-web
curl -i http://127.0.0.1:8080/ready
dc logs --tail=80 llama-runtime
```

Exigir cancelacion del identificador activo, reinicio contado, misma identidad,
readiness posterior y respuesta valida. Si falla, conservar fallo y no aceptar.
Para caida inesperada, el operador puede detener solo el hijo desde el container
con su mismo UID, sin socket Docker ni privilegios. El monitor debe registrar
exit/signal y recuperar tras 2 s, con un maximo de 3 intentos por supervisor.

En otra terminal, con la funcion dc definida como arriba:

```bash
mkdir -p evaluation/results
dc exec -T llama-runtime python /app/scripts/sample_memory.py --seconds 1200 > evaluation/results/4b-memory.jsonl
```

En terminal del host, durante la prueba:

```bash
sudo docker stats --format '{{json .}}' $(dc ps -q) > evaluation/results/4b-docker-stats.jsonl
```

Detener stats con Ctrl-C al acabar. Informar pico combinado de los tres servicios,
RSS, cgroup/cache y cambio de swap; registrar idle/carga e ID de imagen.
La medicion historica fake-test fue docker stats --no-stream, una sola muestra
16,1 MiB/0,01 % CPU; no inferencia ni memoria pico del 4B.

## Evaluacion y resultados

```bash
SHA=$(git rev-parse HEAD)
python3 scripts/evaluate.py --target chat --suite quality --profile qwen35-4b-hauhaucs-q4km --jarvis-sha "$SHA" > evaluation/results/4b-quality.jsonl
dc exec -T llama-runtime python /app/scripts/evaluate.py --target runtime --suite performance --profile qwen35-4b-hauhaucs-q4km --jarvis-sha "$SHA" > evaluation/results/4b-runtime.jsonl
python3 scripts/evaluate.py --target chat --suite performance --profile qwen35-4b-hauhaucs-q4km --jarvis-sha "$SHA" > evaluation/results/4b-chat.jsonl
```

El cliente del host mide /api/chat completo via ingress. El cliente interno mide
TTFT de contenido SSE del hijo, sin contarlo como latencia completa de Jarvis.
JSONL incluye commit, perfil, revision/hash GGUF, runtime, muestreo/contexto,
tokens reales, finish_reason, truncamientos, errores y latencias separadas.
Las salidas sinteticas solo se guardan en evaluacion explicita, no en diagnosticos.
Puntuar los mismos veinte casos con rubric.md; no retirar fallos ni cambiar
casos tras leer resultados. Registrar rechazos innecesarios por separado, sin
reemplazar la medida de exactitud. Metas pendientes: >=96/120, p95 TTFT <=15 s,
p95 respuesta <=90 s. Guardar autor/fecha y medidas de memoria en una copia de
[physical-result-template.json](../evaluation/physical-result-template.json).

## Vuelta explicita a Qwen2.5

```bash
dc down
python3 scripts/profile_env.py --profile qwen2.5-1.5b-instruct-q4_k_m > .env.local
python3 scripts/download_model.py --profile qwen2.5-1.5b-instruct-q4_k_m /srv/data/jarvis/models
dc config
dc up -d
dc ps
curl -i http://127.0.0.1:8080/ready
curl -sS http://127.0.0.1:8080/health
curl -sS http://127.0.0.1:8080/api/chat -H 'Content-Type: application/json' -d '{"message":"Responde solo hola."}'
```

Repetir las tres series con --profile qwen2.5-1.5b-instruct-q4_k_m y archivos
distintos. La seleccion necesita recreacion: no elimina ni sobrescribe el 4B.
Para fake-test explicito: dc down y sudo docker compose up -d --build (sin overlay).

## Evidencia del agente y pendientes

Metadatos y mecanismo de plantilla verificados como arriba; Docker daemon no
disponible localmente. Configuracion Compose y TCP simulado no validan puerto
Docker, egress ni GGUF/inferencia. Build y ejecucion 4B, aislamiento real, acceso
host/tunel, calidad, memoria, latencia, cancelacion/recuperacion completos siguen
pendientes en el i7. El agente ejecuto 51 regresiones correctas en Windows
(12,291 s), Compose basico/local validos y Compose 4B valido con 6144 MiB;
git diff --check correcto (avisos LF/CRLF). Incluye perfiles invalidos,
identidad/contexto/reserva, modo directo, respuesta vacia/razonamiento truncado,
publicacion atomica sin sobrescritura y TCP/half-close del relay. Se conservan
regresiones de integridad antes de cada Popen y recuperacion limitada de #23.
Ninguna de estas pruebas simuladas demuestra carga del GGUF o publicacion Docker.

## Candidatos posteriores

Sin descargar ni integrar en esta entrega: Qwen3.5-9B Heretic v2 de trohrbaugh,
Qwen3.5-9B HauhauCS Aggressive y Qwen3.8-27B RVN de 0bserverx, IQ3_XS
multilingual. Son candidatos, no compatibilidad o artefactos verificados.
Memoria conversacional, voz, herramientas e integraciones siguen independientes.
