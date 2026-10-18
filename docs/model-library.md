# C: biblioteca de modelos y actualización integrada

Rama `codex/model-library`, basada en B/#49 `ec2fce7c00f7338c67e164784261a186c952b4c3`,
que depende de A/#48 y #47. Los tres PR permanecen separados y en borrador.
Diseño previo: [límites de confianza](model-library-design.md).

## Uso y límites

En **Modelos**, cualquier cuenta autenticada ve catálogo, modelo global y
disponibilidad actual. Solo administradores registran, instalan, activan y
eliminan. Las preferencias de idioma/voz siguen siendo personales. Instalar
no activa; activar no cancela el chat de otra cuenta. Una activación histórica
correcta no prueba que el runtime siga disponible: se muestra su sonda actual.

El catálogo inicial incorpora Qwen2.5 0.5B Instruct Q4_K_M además de los dos
perfiles originales. El formulario permite añadir repositorio HF público,
revisión de 40 hex, nombre de archivo GGUF, identificador, nombre y RAM
estimada; no requiere editar Python ni reconstruir por cada entrada.
Metadatos fijados por revisión, tamaño, SHA y licencia se obtienen de HF;
el contenido se verifica antes de publicar. La licencia del modelo no
modifica las licencias de Jarvis o llama.cpp; revisar sus condiciones.

No es un cargador universal: GGUF v3, Q4_K_M, familias qwen2/qwen35 y plantillas
exactas ya admitidas, contexto de entrenamiento de al menos 2048. Una entrada
incompatible no se publica como instalada. Sin Jinja nuevo, scripts remotos,
tokens HF, nube ni GPU. Una coincidencia de familia/plantilla **no confirma
el binario en Ivy Bridge ni la calidad del modelo**. La RAM indicada es una
estimación y no un benchmark; no se rellena el campo medido con estimaciones.

El gestor es el único escritor de GGUF/registro, UID 10001, raíz de contenedor
de solo lectura, sin puertos, privilegios o socket Docker. Web y runtime leen
el mismo registro; runtime conserva GGUF de solo lectura y red interna.
Dos secretos nuevos separan web→gestor y gestor→activación. Web no recibe el
segundo. El lector público conserva SSRF; HF usa transporte separado HTTPS,
DNS público fijado, validación TLS y destinos de redirección enumerados.

Una mutación global, máximo 32 entradas, cuatro instalaciones/hora, descarga
máxima 6 GiB, reserva de 1 GiB, plazo de 900 s (activación 300 s). Cada operación
tiene UUID y propietario derivado de sesión, no del cliente; reintentos con el
mismo ID se reconcilian. Cancelar descarga/registro limpia su parcial; una
activación ya aceptada termina o revierte sin interrumpir rollback. Al reiniciar
se verifican artefactos y se reinician limpiamente descargas interrumpidas,
sin reusar bytes parciales sin validar. El diario retiene 64 operaciones.
Una respuesta perdida no crea una activación nueva. El estado persiste en
`registry.json` v1 con publicación atómica y bloqueo de escritor; un fallo de
escritura congela mutaciones y mantiene la última vista confirmada.

La eliminación confirma nombre y bytes que realmente se liberarían, protege
activo/configurado/carga/rollback, conserva artefactos compartidos y el perfil
histórico. No elimina conversaciones. Se puede reinstalar después. Parciales
administrados se limpian; archivos ajenos no se borran. No hay caché HF oculta.

## Actualización física, sin ejecutar remotamente

Estos bloques son para el operador en el i7; el agente no los ha ejecutado.
Usar Bash, misma sesión y entorno de despliegue existente. No bootstrap, no
regenerar CA/certificados, no borrar volúmenes. La confirmación física del
usuario corresponde a #47, no a A/B/C. Ver [idiomas](per-user-languages.md) y
[voz continua](continuous-voice.md) para sus pruebas y artefactos.

### 1. Descubrir y respaldar

```bash
set -euo pipefail
umask 077
docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Nombre del contenedor web real: ' WEB
WORK=$(docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(docker inspect "$WEB" --format '{{json .Config.Labels}}' |
  python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK" && test -n "$PROJECT" && test "${#FILES[@]}" -gt 0
cd "$WORK"
OLD_DC=(docker compose --project-name "$PROJECT")
for file in "${FILES[@]}"; do test -f "$file"; OLD_DC+=(-f "$file"); done
"${OLD_DC[@]}" config --quiet
test -z "$(git status --porcelain)"  # Si hay cambios: parar, conservarlos, no reset.
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$HOME/.local/state/jarvis-update-$STAMP"
mkdir -p "$BACKUP"
chmod 700 "$BACKUP"
git rev-parse HEAD > "$BACKUP/previous-sha"
printf '%s\n' "${FILES[@]}" > "$BACKUP/compose-files"
printf '%s\n' "$PROJECT" > "$BACKUP/project"
"${OLD_DC[@]}" config --format json > "$BACKUP/previous-compose.json"
mapfile -t CONTAINERS < <(docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")
test "${#CONTAINERS[@]}" -gt 0
docker inspect "${CONTAINERS[@]}" > "$BACKUP/containers.json"
# Guardar las imágenes exactas antes de que build reutilice sus etiquetas.
python3 - "$BACKUP" "$STAMP" <<'PY'
import json,pathlib,subprocess,sys
root=pathlib.Path(sys.argv[1]); services={}
for c in json.loads((root/'containers.json').read_text()):
    service=c['Config']['Labels']['com.docker.compose.service']
    image='jarvis-rollback:'+sys.argv[2]+'-'+service
    subprocess.run(['docker','tag',c['Image'],image],check=True)
    services[service]={'image':image,'pull_policy':'never'}
(root/'rollback-images.json').write_text(json.dumps({'services':services}))
PY
RUNTIME=$(docker ps -q --filter "label=com.docker.compose.project=$PROJECT" --filter label=com.docker.compose.service=llama-runtime)
test -n "$RUNTIME"
WEB_STATE=$(docker inspect "$WEB" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
RUNTIME_STATE=$(docker inspect "$RUNTIME" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
printf '%s\n' "$WEB_STATE" "$RUNTIME_STATE" > "$BACKUP/state-paths"
"${OLD_DC[@]}" stop jarvis-web llama-runtime
sudo cp -a -- "$WEB_STATE" "$BACKUP/web-state"
sudo cp -a -- "$RUNTIME_STATE" "$BACKUP/runtime-state"
if test -d /srv/data/jarvis/model-library; then
  sudo cp -a /srv/data/jarvis/model-library "$BACKUP/model-library"
fi
# No podar imágenes ni borrar este respaldo durante la aceptación.
```

Guardar también el archivo/entorno de variables que usa el operador, de forma
privada. El JSON renderizado es respaldo, no reemplazo de los overlays. No
publicarlo: puede contener configuración sensible. Si algún overlay reside
dentro del repositorio, el SHA anterior lo conserva; respaldar separadamente
los overlays externos y no modificarlos. Comprobar que `/srv/data` sigue
montado ext4 rw antes de continuar.

### 2. Preparar almacenamiento y construir

```bash
git fetch origin codex/model-library
git switch --detach origin/codex/model-library
git rev-parse HEAD  # Contrastar con el SHA publicado en el PR C.
findmnt -T /srv/data/jarvis/models
# Preparación local explícita: sudo solo aquí, nunca para el servicio.
sudo env PYTHONPATH="$WORK/src" python3 -m jarvis.model_library.prepare \
  --models /srv/data/jarvis/models \
  --registry /srv/data/jarvis/model-library \
  --secrets /srv/data/jarvis/model-library-secrets --expected-mount /srv/data
export JARVIS_MODELS_DIR=/srv/data/jarvis/models
export JARVIS_MODEL_REGISTRY_DIR=/srv/data/jarvis/model-library
export JARVIS_LIBRARY_KEY_PATH=/srv/data/jarvis/model-library-secrets/library-token
export JARVIS_MODEL_CONTROL_KEY_PATH=/srv/data/jarvis/model-library-secrets/model-control-token
export JARVIS_MODEL_STORE_ID=$(python3 -c 'import json; print(json.load(open("/srv/data/jarvis/models/.jarvis-model-store.json"))["store_id"])')
# Guardar estas cinco variables NO secretas en el entorno persistente que usa
# este despliegue. Conservar todas sus variables anteriores, especialmente
# rutas de secretos, TLS, voces y reconocimiento. No copiar valores de tokens.
DC=("${OLD_DC[@]}")
if ! printf '%s\n' "${FILES[@]}" | grep -Fxq "$WORK/docker-compose.models.yml"; then
  DC+=(-f "$WORK/docker-compose.models.yml")
fi
"${DC[@]}" config --quiet
"${DC[@]}" config --format json > "$BACKUP/next-compose.json"
```

Revisar el JSON privado antes de arrancar: la imagen/build **efectiva** de
`jarvis-web` debe seguir siendo Recognition, con VAD/STT/Piper; si el overlay
real la cambia, corregir su orden conservándolo, no reemplazarlo por Voice.
Conservar LAN, HTTPS y certificados existentes. Web/runtime sin puertos ni
egreso; gestor sin puertos y UID 10001, runtime `/models` y ambos `/registry`
de solo lectura. Solo gestor escribe. El preparador no cambia recursivamente
los GGUF ni lee/reemplaza secretos anteriores. Los bind mounts deben existir.

```bash
# Instalar explícitamente la voz inglesa en el directorio de voces REAL:
docker inspect "$WEB" --format '{{json .Mounts}}'
read -r -p 'Directorio host de voces mostrado arriba: ' VOICES
python3 scripts/prepare_voice.py --directory "$VOICES" --language en
"${DC[@]}" build jarvis-web jarvis-tools llama-runtime model-manager
"${DC[@]}" up -d
"${DC[@]}" ps
"${DC[@]}" logs --tail 40 model-manager llama-runtime
# CA que YA confía este equipo; no generar otra ni usar curl -k.
read -r -p 'Ruta del certificado público de la CA existente: ' CA
curl --fail --cacert "$CA" https://jarvis.home/health
curl --fail --cacert "$CA" https://jarvis.home/ready
```

La verificación de varios GiB al iniciar puede tardar; conservar diagnóstico
de integridad/sonda sin dar por fallida o validada la carga por una espera.
Guardar los archivos Compose nuevos y variables en el mecanismo persistente
que ya usa el operador para futuras recreaciones. `restart: unless-stopped`
conserva configuración de contenedores al reiniciar, no reconstruye variables.

### 3. Aceptación pendiente en el i7

En `https://jarvis.home`, dos cuentas ES/ES y EN/EN; comprobar persistencia,
herramientas, ambos GGUF, voces instaladas/ausentes, Whisper humano ES/EN,
historial antiguo y preferencias ajenas intactos. En `/conversation`, varios
turnos automáticos, pausas, ruido/silencio sin mensajes, interrupción, cambio
de conversación/logout y errores sin reenvíos. Probar Android real con
micrófono y altavoz; las capturas móviles son solo emulación.

En Modelos: instalar el 0,5B, comprobar que **no activa**, activar y esperar
disponibilidad confirmada; generar un saludo y reproducirlo; volver al 4B,
eliminar el 0,5B confirmando bytes y reinstalarlo. Comprobar recarga/reinicio,
operación cancelada, usuario no administrador solo lectura y no lectura ni
cancelación de operaciones ajenas. Los ensayos de disco/hash erróneos se
hacen en almacén controlado, no corrompiendo modelos de producción.

Medir por separado descarga/hash/carga, fin de voz, STT, generación, primer
audio y total. Registrar modelo, idioma, tokens y fallos, no solo HTTP 200.
`docker stats --no-stream` es **una muestra puntual**, no pico ni p95.
Reiniciar el i7 y comprobar montaje, healthy, CA/HTTPS, disponibilidad,
cuentas y estado; esta iteración aún no se ha probado allí. WOL no queda
validado por estas comprobaciones.

### 4. Restaurar sin perder datos

Primero, **con esta versión activa**, volver desde Modelos a uno de los dos
perfiles originales (4B o 1,5B) y confirmar ready. Versiones anteriores no
conocen el identificador nuevo del 0,5B. Después:

```bash
"${DC[@]}" stop jarvis-web llama-runtime model-manager
git switch --detach "$(cat "$BACKUP/previous-sha")"
# OLD_DC conserva exactamente los archivos originales, sin models.yml.
"${OLD_DC[@]}" -f "$BACKUP/rollback-images.json" config --quiet
"${OLD_DC[@]}" -f "$BACKUP/rollback-images.json" up -d --no-build
```

Si esta versión no permite recuperar un perfil original, detener runtime y
restaurar **solo** su estado respaldado antes de arrancar la imagen antigua:
comparar las rutas de `state-paths`, guardar otra copia del estado actual y
usar `sudo cp -a "$BACKUP/runtime-state/." "$RUNTIME_STATE/"` con el destino
verificado. No restaurar SQLite de cuentas/historial por un cambio de modelo.
La migración de idiomas es aditiva. Si fuese imprescindible restaurar SQLite,
detener web y hacer antes otro respaldo completo: volver al anterior pierde
escrituras posteriores. No borrar cuentas, volúmenes, CA, voces, Whisper,
modelos originales, nuevo registro o secretos; pueden quedar sin uso hasta
reintentar. No ejecutar `down -v`, bootstrap o limpieza de imágenes.

## Validación reproducible

```bash
PYTHONPATH=src:tests python -m unittest test_model_library test_library_api
PYTHONPATH=src python -m unittest discover -s tests
git diff --check
# Con la lista efectiva del operador y las variables anteriores:
"${DC[@]}" config --quiet
```

QA de biblioteca, solo en un checkout de desarrollo con dependencias de tests:

```bash
# Terminal 1: cuentas y almacenamiento temporales; sin GGUF ni red HF reales.
JARVIS_TEST_LIBRARY=1 PYTHONPATH=src:tests python tests/browser/serve_chat_navigation.py
# Terminal 2, fixture nuevo para cada archivo (no acumular intentos de login):
npm ci --prefix tests/browser
(cd tests/browser && node model_library.cjs)
```

El fixture escucha únicamente en `127.0.0.1:8093`. No configurar estas
variables de QA en producción. Las pruebas de idiomas/voz requieren además
sus flags y assets locales descritos en las guías A/B; no se sustituyen por
el fixture al evaluar precisión o latencia real.

El ensayo `scripts/probe_model_library.py` es **solo de desarrollo aislado**:
acepta modelos/salidas únicamente bajo `.validation` de este checkout,
omitiendo exclusivamente la exigencia de bind mount en ese ensayo. No se
ejecuta junto al runtime de producción ni sobre `/srv/data`.

```bash
PYTHONPATH=src .validation/voice-venv-linux/bin/python scripts/probe_model_library.py \
  --models .validation/models --binary .validation/build/bin/llama-server \
  --initial-profile qwen35-4b-hauhaucs-q4km \
  --output .validation/library-final-nuevo
```

Resultados completos, capturas y límites: [evidencia](model-library-evidence/README.md).
Los incidentes históricos Windows HTTP `10053` y Whisper small `-9` siguen
registrados; no se les asigna una causa sin evidencia ni se relajan Origin/CSRF.
