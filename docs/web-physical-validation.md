# Validación física de #55–#57: guía única

Esta guía sustituye las instrucciones fragmentadas de `web-efficiency.md` y
`web-resolution-delivery.md`. **No ejecutada por el agente en el i7.** PR separados
y en borrador; sin merge/cierres. #51–#54 intactos. Baseline físico anterior:
`bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c` (#54). Las capturas MHT posteriores
no certifican una revisión: comprobar la instalada antes de una nueva tanda.

## 1. Extraer el evaluador corregido, sin actualizar Jarvis

### Terminal persistente antes de las tandas

En la sesión SSH del i7, ejecutar `command -v tmux`. Si no está instalado,
el operador puede instalarlo con `sudo apt-get install tmux` (no es una
dependencia de Jarvis). Entrar con `tmux new -As jarvis-validation` y ejecutar
los bloques siguientes **dentro**. Para desconectar sin interrumpir: Ctrl+B,
después D. Tras reconectar por SSH: `tmux attach -t jarvis-validation`.
Anotar las rutas BUNDLE/BACKUP y la CA; no guardar contraseñas en comandos o
transcripciones. `sudo -v` puede solicitarse de nuevo: tmux no preserva permisos
sudo indefinidamente. Una desconexión SSH no equivale a cancelar el runner.
Si el servidor reinicia, tmux tampoco conserva procesos: recuperar los archivos
ya escritos y comenzar una tanda nueva, sin sobrescribir la evidencia anterior.

En el i7, desde el checkout real de Jarvis. Se necesita Python 3 estándar, Git,
tar y la CA pública existente; no instalar paquetes ni descargar modelos.
`git fetch` sólo obtiene objetos/refs: no cambia checkout ni reinicia servicios.
Usar el SHA completo aprobado de #57 corregido o de su dependiente de producción, no e47d66d
(ese evaluador falla con `web_mode=off`).

```bash
set -euo pipefail
read -r -p 'SHA completo realmente instalado y comprobado para esta baseline: ' BASE
[[ "$BASE" =~ ^[0-9a-f]{40}$ ]]
test "$(git rev-parse HEAD)" = "$BASE"
test -z "$(git status --porcelain)"
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Contenedor web actual para contrastar código (no deducirlo del MHT): ' BASE_WEB
for FILE in src/jarvis/core/adaptive.py src/jarvis/core/sessions.py src/jarvis/core/conversation_flow.py src/jarvis/interfaces/chat_page.py src/jarvis/interfaces/workspace.css; do
  HOST_HASH=$(sha256sum "$FILE" | cut -d ' ' -f 1)
  LIVE_HASH=$(sudo docker exec "$BASE_WEB" python -c 'import hashlib,sys;print(hashlib.sha256(open("/app/"+sys.argv[1],"rb").read()).hexdigest())' "$FILE")
  test "$HOST_HASH" = "$LIVE_HASH"
done
read -r -p 'Rama aprobada de la integración y sus correcciones: ' BRANCH
case "$BRANCH" in codex/web-resolution-efficiency|codex/source-obligations-recovery|codex/weather-country-contract|codex/turn-visibility-recovery|codex/search-engine-task-recovery|codex/voice-failure-child-metrics|codex/coordinator-evaluation-reliability) ;; *) exit 1;; esac
git fetch origin "$BRANCH"
read -r -p 'SHA completo aprobado de esa rama: ' TARGET
test "$(git rev-parse "origin/$BRANCH")" = "$TARGET"
git merge-base --is-ancestor e47d66d5ef008696b3442fbabf98b1906a90cf65 "$TARGET"
umask 077
BUNDLE=$(mktemp -d "$HOME/jarvis-web-validation.XXXXXX")
git archive "$TARGET" scripts/evaluate_web_http.py evaluation/web-corpus.json docs/web-physical-validation.md | tar -x -C "$BUNDLE"
printf '%s\n' "$TARGET" > "$BUNDLE/source-sha"
printf '%s\n' "$BASE" > "$BUNDLE/baseline-sha"
sha256sum "$BUNDLE/scripts/evaluate_web_http.py" "$BUNDLE/evaluation/web-corpus.json" > "$BUNDLE/bundle.sha256"
test "$(git rev-parse HEAD)" = "$BASE"
read -r -p 'Ruta absoluta al certificado público de la CA existente: ' CA
test -r "$CA"
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health > "$BUNDLE/health-baseline.json"
printf 'Bundle aislado (anotar esta ruta): %s\n' "$BUNDLE"
```

Cuenta exclusiva de evaluación, sin historial personal. El script pide usuario y
contraseña interactivamente; nunca en argumentos, logs, JSON o localStorage.
Cookies/CSRF sólo en memoria, TLS validado, sin proxy ambiental ni redirecciones.
No activa modelos, no cambia preferencias globales ni servicios. Crea 11
conversaciones sintéticas por tanda, con opciones propias. Conservarlas hasta
auditar; eliminarlas después por la interfaz del propietario (límite de cuentas).

En Ajustes comprobar el perfil realmente confirmado y `/ready`. Hacer auto y
manual 192 con ese perfil; luego el administrador puede seleccionar el otro
perfil entre tandas. Ese cambio global es explícito del operador, nunca del
runner. Repetir exactamente los mismos perfiles/parámetros después de actualizar.
No comparar tandas que usen modelos distintos por accidente.
El runner mantiene una sola sesión autenticada durante los 20 turnos. Antes de
cada conversación independiente espera `/ready` hasta 30 s (opción
`--readiness-wait`, 0–120 s). Registra intentos y duración en
`sequences[].readiness_wait`, fuera de la latencia del turno. Si no recupera,
envía cada mensaje una sola vez y conserva sus rechazos; no reintenta turnos ni
espera entre seguimientos de la misma conversación. Usar el mismo valor en
baseline y posterior. Readiness no prueba por sí sola que no queden recursos.

```bash
read -r -p 'Etiqueta del perfil (15b o 4b): ' TAG
case "$TAG" in 15b|4b) ;; *) exit 1;; esac
read -r -p 'Identidad exacta del perfil confirmado (para el informe): ' PROFILE
for LENGTH in auto manual; do
  OUT="$BUNDLE/baseline-$TAG-$LENGTH-$(date +%Y%m%d-%H%M%S).json"
  if python3 "$BUNDLE/scripts/evaluate_web_http.py" --corpus "$BUNDLE/evaluation/web-corpus.json" --ca "$CA" --deployed-sha "$BASE" --profile "$PROFILE" --length-mode "$LENGTH" --output "$OUT"; then
    :
  else
    CODE=$?; test "$CODE" -eq 1 || exit "$CODE"
    printf 'Hay fallos registrados. Revisar el JSON privado: %s\n' "$OUT"
  fi
  python3 - "$OUT" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r['state']!='fatal' and len(r['turns'])==20 and r['attempted_streams']==20, 'Tanda incompleta; resolver antes de comparar'
print('20 streams intentados; fallos:',len(r['errors']),'logout:',len(r['cleanup_errors']),'; calidad sin puntuar')
PY
done
sudo docker stats --no-stream  # Muestra puntual, no memoria pico ni p95.
test "$(git rev-parse HEAD)" = "$BASE"
```

Repetir el bloque para el segundo perfil antes de actualizar. Registrar fecha,
caché fría/caliente, carga concurrente, memoria/CPU por servicio, errores y todos
los truncamientos/timeouts. No borrar cachés/estado ni cambiar límites para
favorecer resultados. Puntuar la rúbrica del corpus; `stop` no equivale a calidad.

## 2. Descubrir y respaldar la instalación real

Coordinar ausencia de generación, voz, transcripción y operaciones de biblioteca
con todas las cuentas. Nueva shell: recuperar BUNDLE/CA indicados arriba. Docker
requiere **sudo** y Compose **--env-file .env.local**. Las etiquetas de archivos
no recuperan variables. No inventar ni omitir el duodécimo overlay privado.

```bash
set -euo pipefail
umask 077
read -r -p 'Ruta absoluta del bundle anterior: ' BUNDLE
read -r -p 'Ruta absoluta al certificado público de la CA existente: ' CA
TARGET=$(cat "$BUNDLE/source-sha")
BASE=$(cat "$BUNDLE/baseline-sha")
sha256sum --check "$BUNDLE/bundle.sha256"
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Contenedor jarvis-web real: ' WEB
WORK=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(sudo docker inspect "$WEB" --format '{{json .Config.Labels}}' | python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK"; test -n "$PROJECT"; test "${#FILES[@]}" -eq 12
cd "$WORK"
test "$(git rev-parse HEAD)" = "$BASE"
test -z "$(git status --porcelain)"
ENV_FILE="$WORK/.env.local"; test -r "$ENV_FILE"
DC=(sudo docker compose --project-directory "$WORK" --project-name "$PROJECT" --env-file "$ENV_FILE")
for f in "${FILES[@]}"; do test -f "$f"; DC+=(-f "$f"); done
printf '%s\n' "${FILES[@]}"  # Revisar el orden real, incluidos LAN/HTTPS/voz/recognition/modelos.
"${DC[@]}" config --quiet
BACKUP=$(mktemp -d "$HOME/.jarvis-web-backup.XXXXXX")
printf '%s\n' "$WORK" > "$BACKUP/work"
printf '%s\n' "$PROJECT" > "$BACKUP/project"
printf '%s\n' "${FILES[@]}" > "$BACKUP/compose-files"
git rev-parse HEAD > "$BACKUP/previous-sha"
cp -p -- "$ENV_FILE" "$BACKUP/env.local.before"
"${DC[@]}" config --format json > "$BACKUP/previous-compose.json"
mapfile -t CONTAINERS < <(sudo docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")
sudo docker inspect "${CONTAINERS[@]}" > "$BACKUP/containers.json"
install -d -m 700 "$BACKUP/overlays"
i=0; for f in "${FILES[@]}"; do cp -p -- "$f" "$BACKUP/overlays/$i.yml"; i=$((i+1)); done
STAMP=$(date +%Y%m%d%H%M%S)
for s in jarvis-web jarvis-tools; do
  C=$("${DC[@]}" ps -q "$s"); test -n "$C"
  IMAGE=$(sudo docker inspect "$C" --format '{{.Image}}')
  sudo docker tag "$IMAGE" "jarvis-rollback:$s-$STAMP"
done
python3 - "$STAMP" "$BACKUP/previous-image.json" <<'PY'
import json,sys
with open(sys.argv[2],'w') as f:json.dump({'services':{s:{'image':'jarvis-rollback:'+s+'-'+sys.argv[1],'pull_policy':'never'} for s in ('jarvis-web','jarvis-tools')}},f)
PY
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health > "$BACKUP/previous-health.json"
STATE=$(sudo docker inspect "$WEB" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
REGISTRY=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
print(next(v['source'] for v in json.load(open(sys.argv[1]))['services']['model-manager']['volumes'] if v['target']=='/registry'))
PY
)
TLS_CERT=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
print(json.load(open(sys.argv[1]))['secrets']['jarvis-tls-cert']['file'])
PY
)
TLS_KEY=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
print(json.load(open(sys.argv[1]))['secrets']['jarvis-tls-key']['file'])
PY
)
"${DC[@]}" stop jarvis-web jarvis-tools searxng
sudo cp -a -- "$STATE" "$BACKUP/web-state"
"${DC[@]}" stop model-manager
sudo cp -a -- "$REGISTRY" "$BACKUP/model-library"
"${DC[@]}" start model-manager  # Misma imagen/contenedor, sin reconstruir ni activar perfiles.
install -d -m 700 "$BACKUP/tls"
sudo cp -p -- "$TLS_CERT" "$BACKUP/tls/jarvis.crt"
sudo cp -p -- "$TLS_KEY" "$BACKUP/tls/jarvis.key"
cp -p -- "$CA" "$BACKUP/ca-public.crt"
chmod 600 "$BACKUP"/*.json "$BACKUP/env.local.before" "$BACKUP/overlays/"*.yml
printf 'Respaldo privado (anotar esta ruta): %s\n' "$BACKUP"
```

Si un paso falla después de detener servicios, ejecutar restauración (sección 4).
No continuar con un respaldo incompleto. No copiar los GGUF: no se modifican ni
eliminan; registro, rutas y montajes quedan preservados. No regenerar claves/CA.
Sólo se respaldan los archivos TLS configurados para Jarvis y la CA pública;
no recorrer directorios SSL ajenos ni copiar claves de otros servicios.

## 3. Actualizar sólo web/tools y scripts de SearXNG

Misma shell de la sección 2. El target es el commit aprobado del bundle, no un
head móvil. La comparación siguiente exige configuración efectiva idéntica y
verifica valores contra los contenedores anteriores, incluidos perfiles/rutas.

```bash
git cat-file -e "$TARGET^{commit}"
umask 022  # Checkout/build legibles por el usuario no privilegiado de Docker.
git switch --detach "$TARGET"
"${DC[@]}" config --format json > "$BACKUP/next-compose.json"
chmod 600 "$BACKUP/next-compose.json"
python3 - "$BACKUP" <<'PY'
import json,os,pathlib,sys
p=pathlib.Path(sys.argv[1]);old=json.loads((p/'previous-compose.json').read_text());new=json.loads((p/'next-compose.json').read_text())
assert old==new, 'Cambió config efectiva: parar; no inventar defaults'
for c in json.loads((p/'containers.json').read_text()):
    labels=c['Config']['Labels']
    if labels.get('com.docker.compose.oneoff','false').lower()=='true':continue
    name=labels['com.docker.compose.service'];spec=new['services'][name]
    live=dict(item.split('=',1) for item in c['Config']['Env'])
    for k,v in spec.get('environment',{}).items():
        if v is not None:assert live.get(k)==str(v), 'Entorno distinto: '+name+'/'+k
    mounts={m['Destination']:m['Source'] for m in c['Mounts']}
    for m in spec.get('volumes',[]):
        if m['type']=='bind':assert os.path.normpath(m['source'])==os.path.normpath(mounts.get(m['target'],'')), 'Ruta distinta: '+name+'/'+m['target']
print('Config, entorno y rutas conservados; sin imprimir secretos')
PY
"${DC[@]}" build jarvis-web jarvis-tools
"${DC[@]}" up -d --no-build --no-deps jarvis-tools
"${DC[@]}" up -d --no-build --no-deps --force-recreate searxng
"${DC[@]}" up -d --no-build --no-deps jarvis-web
"${DC[@]}" ps
for s in jarvis-tools searxng jarvis-web; do
  C=$("${DC[@]}" ps -q "$s"); test -n "$C"
  for n in $(seq 1 60); do
    STATUS=$(sudo docker inspect "$C" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}')
    test "$STATUS" = healthy && break
    test "$STATUS" != unhealthy; test "$STATUS" != missing
    sleep 2
  done
  test "$STATUS" = healthy
done
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health > "$BACKUP/next-health.json"
chmod 600 "$BACKUP/next-health.json"
python3 - "$BACKUP" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);a=json.loads((p/'previous-health.json').read_text());b=json.loads((p/'next-health.json').read_text())
for k in ('profile','last_confirmed_profile'):assert a.get(k)==b.get(k), 'Cambió identidad del modelo: investigar, no activar otro'
print('Identidad pública conservada; confirmar además readiness/perfil en Ajustes')
PY
sudo docker stats --no-stream
```

Se verificó en los overlays del repositorio: web conserva Recognition.Dockerfile
al aplicar voz y reconocimiento en su orden real; tools usa Tools.Dockerfile;
SearXNG es imagen fijada con scripts/config bind-mounted, por eso **recrear**,
no sólo restart. No construir runtime, model-manager, ingress, Piper ni Whisper
por separado. No modificar los 12 overlays, dotenv o sus secretos. Validación
local de `compose config` no acredita el overlay privado ni Docker/i7 físicos.

Medición posterior, mismo bundle/corpus y parámetros. Ejecutar para cada uno de
los dos perfiles, seleccionado y confirmado por el administrador:

```bash
test "$(git rev-parse HEAD)" = "$TARGET"
sha256sum --check "$BUNDLE/bundle.sha256"
read -r -p 'Etiqueta del perfil confirmado (15b o 4b): ' TAG
case "$TAG" in 15b|4b) ;; *) exit 1;; esac
read -r -p 'Identidad exacta confirmada, igual que en baseline: ' PROFILE
for LENGTH in auto manual; do
  OUT="$BUNDLE/after-$TAG-$LENGTH-$(date +%Y%m%d-%H%M%S).json"
  if python3 "$BUNDLE/scripts/evaluate_web_http.py" --corpus "$BUNDLE/evaluation/web-corpus.json" --ca "$CA" --deployed-sha "$TARGET" --profile "$PROFILE" --length-mode "$LENGTH" --output "$OUT"; then
    :
  else
    CODE=$?; test "$CODE" -eq 1 || exit "$CODE"
    printf 'Hay fallos registrados. Revisar el JSON privado: %s\n' "$OUT"
  fi
  python3 - "$OUT" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r['state']!='fatal' and len(r['turns'])==20 and r['attempted_streams']==20, 'Tanda incompleta; no comparar latencias como si hubiera resuelto todo'
print('20 streams intentados; fallos:',len(r['errors']),'logout:',len(r['cleanup_errors']),'; calidad sin puntuar')
PY
done
sudo docker stats --no-stream
```

No mezclar perfiles ni borrar resultados anteriores. Comparar fallos/calidad antes
que latencia. No llamar aceleración a terminar antes porque faltan datos, se truncó
la respuesta o el coordinador falló.

## 4. Restaurar código e imágenes sin perder mensajes nuevos

Shell nueva o tras un error. No restaurar SQLite vieja automáticamente: conserva
mensajes/cuentas/preferencias creados después. El respaldo de datos es para una
restauración excepcional revisada, después de respaldar también el estado nuevo.

```bash
set -euo pipefail
read -r -p 'Ruta absoluta del respaldo privado: ' BACKUP
read -r -p 'Ruta absoluta al certificado público de la CA existente: ' CA
WORK=$(cat "$BACKUP/work"); PROJECT=$(cat "$BACKUP/project")
mapfile -t FILES < "$BACKUP/compose-files"
test "${#FILES[@]}" -eq 12
cd "$WORK"
test -z "$(git status --porcelain)"
ROLLBACK=(sudo docker compose --project-directory "$WORK" --project-name "$PROJECT" --env-file "$BACKUP/env.local.before")
for f in "${FILES[@]}"; do test -f "$f"; ROLLBACK+=(-f "$f"); done
"${ROLLBACK[@]}" stop jarvis-web jarvis-tools searxng
umask 022
git switch --detach "$(cat "$BACKUP/previous-sha")"
# Archivos originales, mismo orden; no sobrescribir cambios externos inadvertidos.
i=0; for f in "${FILES[@]}"; do cmp -- "$f" "$BACKUP/overlays/$i.yml"; i=$((i+1)); done
"${ROLLBACK[@]}" config --format json > "$BACKUP/rollback-compose.json"
chmod 600 "$BACKUP/rollback-compose.json"
python3 - "$BACKUP" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);assert json.loads((p/'previous-compose.json').read_text())==json.loads((p/'rollback-compose.json').read_text()), 'Entorno/overlay distinto: parar y revisar'
PY
"${ROLLBACK[@]}" start model-manager  # Recupera también un respaldo interrumpido.
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" up -d --no-build --no-deps jarvis-tools
"${ROLLBACK[@]}" up -d --no-build --no-deps --force-recreate searxng
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" up -d --no-build --no-deps jarvis-web
for s in jarvis-tools searxng jarvis-web; do
  C=$("${ROLLBACK[@]}" ps -q "$s"); test -n "$C"
  for n in $(seq 1 60); do
    STATUS=$(sudo docker inspect "$C" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}')
    test "$STATUS" = healthy && break
    test "$STATUS" != unhealthy; test "$STATUS" != missing
    sleep 2
  done
  test "$STATUS" = healthy
done
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health
```

Nunca `down -v`, bootstrap de cuentas, cambio automático de modelo, descarga de
GGUF, nueva CA o chmod recursivo del checkout/modelos. Ante discrepancias de
overlays/env, parar y revisar las copias privadas; no sobrescribir trabajo reciente.

## Esquema 3: tiempos y fallos del evaluador

`stream.timing` usa `time.monotonic()`. Origen inmediatamente antes de abrir la
petición: incluye resolución, conexión, TLS, envío y espera/cola del servidor;
no pretende medir el instante físico del primer byte enviado.

| Campo | Final de la medida, desde ese origen |
|---|---|
| request_to_headers_seconds | Cabeceras recibidas, también para HTTP rechazado |
| request_to_first_text_seconds | Primer delta no vacío observado, no primer heartbeat |
| request_to_stream_end_seconds | EOF completo del stream; null si transporte interrumpido |
| request_to_response_end_seconds | Fin de lectura/decodificación completa de esa respuesta |
| attempt_end_seconds | Salida por error de esa petición, no éxito ni stream completo |

`history_recovery_seconds` empieza JUSTO antes del GET posterior de conversación
y termina tras recibir/decodificar o fallar ese GET. No está incluido en las tres
latencias del stream. Se retiran los campos ambiguos `client_total_seconds` y
`body_seconds`. No comparar directamente su significado con informes antiguos.
La observación cliente incluye planificación del proceso, parseo SSE y checkpoints
privados (como máximo periódicos + primer texto/done); no es TTFT del runtime ni
latencia del navegador/altavoz. Las métricas del servidor permanecen en `saved`/
eventos; audio/VAD/STT siguen en su diagnóstico separado. No sumar relojes/fases
solapadas ni restar de un reloj la marca absoluta de otro.

Valida los 20 turnos y todos los modos/rúbrica/IDs/UTF-8 antes de pedir credenciales.
No amplía los modos de producción. Informe privado con reemplazo atómico y sin
sobrescribir un baseline existente; guarda parciales ante error HTTP/transporte,
configuración por secuencia y fallos del servidor aunque HTTP sea 200. Una secuencia
mal configurada se omite explícitamente, no se envía con defaults. Conserva error
primario y errores de logout por separado. Salida 0: sin errores técnicos; 1:
informe con fallos; 2: argumentos/corpus inválidos o salida ya existente, antes de conectarse. Ninguna
salida acredita calidad; los scores siguen pendientes de evaluación humana.

El primer `done` se conserva en `stream.terminal` y `server_result` aunque haya
heartbeat posterior. `protocol_errors` distingue evento posterior, terminal
duplicado/contradictorio y EOF normal sin terminal. Una interrupción de transporte
no se etiqueta como EOF sin done. Un timeout sigue siendo fallo del servidor,
además de cualquier anomalía de protocolo; stop con anomalía tampoco es éxito.
No reinterpreta ni sobrescribe informes previos: repetir en un archivo nuevo.

## Comprobaciones locales de esta corrección

- Reproducción contra API HTTPS real de prueba: `web_mode=off` devuelve 400;
  `disabled` es válido. No se modifican los modos de producción ni `src/`.
- CLI extraído a un bundle aislado, sin PYTHONPATH del proyecto: los 20 turnos
  llegan a la API en sus 11 secuencias y conservan historial/orden. Sesiones,
  cookies Secure, Origin, CSRF y validación de certificado TLS reales;
  proveedor y herramientas controlados. No acredita calidad de respuestas.
- Configuración fallida en la segunda secuencia: se conservan los tres turnos
  anteriores, se omiten explícitamente dos y se miden los restantes (18 streams).
  Logout 503 no sustituye al error de configuración 400 original.
- Transporte SSE interrumpido y GET de historial 503: ambos errores quedan
  registrados, junto con texto parcial y mediciones previas. Continúan los
  turnos posteriores. Corpus inválido y salida existente se rechazan antes
  de credenciales; no se sobrescribe un baseline.
- Cabeceras y primer delta retrasados deliberadamente: sus latencias tienen
  el mismo origen; el GET posterior tiene una medida independiente.
- Suite completa: **451 pruebas, 450 correctas y 1 omitida, 302,382 s**.
  Omisión: symlink Windows sin privilegios. Focalizadas: **7 correctas,
  30,587 s**. Reproducir desde el repositorio con `PYTHONPATH=src:tests
  python3 -m unittest test_web_evaluator test_web_physical_guide`; suite completa:
  `PYTHONPATH=src:tests python3 -m unittest discover -s tests`.
- Antes de corregir el harness, dos ejecuciones focalizadas agotaron sus 60 s
  esperando la consola Windows de `getpass` del CLI hijo (TimeoutExpired).
  Se adaptó únicamente la entrada interactiva sintética del test; sin aumentar
  timeout, modificar producción, relajar TLS/Origin/CSRF ni ocultar fallos.
- Todos los bloques Bash pasan `bash -n`. Compose config real del cliente con
  los 11 overlays del repositorio verifica Dockerfiles, healthchecks y montajes
  de SearXNG. El overlay LAN privado número 12 sólo puede comprobarse en el i7;
  los comandos operativos exigen su existencia y conservan su orden.

No hay daemon Docker ejecutable en este entorno (pipe docker_engine ausente):
build, arranque e integración entre contenedores no probados. No se ejecutó este
corpus con GGUF, Piper, buscadores externos ni navegador real como parte de esta
corrección. Quedan pendientes baseline y posterior con ambos perfiles en el i7,
auto/manual 192, rúbrica, fallos, recursos y tiempos comparables. Se conservan las
limitaciones e intermitencias previas documentadas; esta suite verde no resuelve
por sí sola el antecedente HTTP Windows 10053 ni acredita aceleración o calidad.
