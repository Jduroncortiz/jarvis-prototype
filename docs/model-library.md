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
Usar Bash, misma sesión y entorno de despliegue existente. En este servidor
Docker requiere **sudo** y Compose usa **`--env-file .env.local`**. Las etiquetas
recuperan archivos/orden/proyecto, **no recuperan las variables**. No sustituir
`.env.local` por defaults, no hacer `source` de un dotenv ni exportar un perfil
nuevo para reconstruir el comando. El sudo del operador no hace root a Jarvis:
los servicios conservan UID 10001. No bootstrap, no
regenerar CA/certificados, no borrar volúmenes. La confirmación física del
usuario corresponde a #47, no a A/B/C. Ver [idiomas](per-user-languages.md) y
[voz continua](continuous-voice.md) para sus pruebas y artefactos.

### 1. Descubrir y respaldar

```bash
set -euo pipefail
umask 077
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Nombre del contenedor web real: ' WEB
WORK=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(sudo docker inspect "$WEB" --format '{{json .Config.Labels}}' |
  python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK" && test -n "$PROJECT" && test "${#FILES[@]}" -gt 0
cd "$WORK"
ENV_FILE="$WORK/.env.local"
test -r "$ENV_FILE"  # Si falta: parar y recuperar el archivo real, no crearlo vacío.
OLD_DC=(sudo docker compose --project-name "$PROJECT" --env-file "$ENV_FILE")
for file in "${FILES[@]}"; do test -f "$file"; OLD_DC+=(-f "$file"); done
"${OLD_DC[@]}" config --quiet
test -z "$(git status --porcelain)"  # Si hay cambios: parar, conservarlos, no reset.
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$HOME/.local/state/jarvis-update-$STAMP"
mkdir -p "$BACKUP"
chmod 700 "$BACKUP"
git rev-parse HEAD > "$BACKUP/previous-sha"
cp -p -- "$ENV_FILE" "$BACKUP/env.local.before"
chmod 600 "$BACKUP/env.local.before"
printf '%s\n' "${FILES[@]}" > "$BACKUP/compose-files"
printf '%s\n' "$PROJECT" > "$BACKUP/project"
"${OLD_DC[@]}" config --format json > "$BACKUP/previous-compose.json"
mapfile -t CONTAINERS < <(sudo docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")
test "${#CONTAINERS[@]}" -gt 0
sudo docker inspect "${CONTAINERS[@]}" > "$BACKUP/containers.json"
# Verificar el entorno resuelto contra el despliegue, ANTES de detenerlo.
python3 - "$BACKUP" <<'PY'
import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]); configured=json.loads((root/'previous-compose.json').read_text())['services']
for c in json.loads((root/'containers.json').read_text()):
    labels=c['Config']['Labels']
    if labels.get('com.docker.compose.oneoff','false').lower()=='true': continue
    service=labels['com.docker.compose.service']; spec=configured[service]
    live=dict(item.split('=',1) for item in c['Config']['Env'])
    for key,value in spec.get('environment',{}).items():
        if key.startswith('JARVIS_') and live.get(key)!=str(value):
            raise SystemExit('Entorno distinto al instalado: '+service+'/'+key+'; parar y recuperar las variables originales.')
    mounts={m['Destination']:m['Source'] for m in c['Mounts']}
    for mount in spec.get('volumes',[]):
        if mount['type']=='bind' and os.path.normpath(mount['source'])!=os.path.normpath(mounts.get(mount['target'],'')):
            raise SystemExit('Ruta distinta a la instalada: '+service+'/'+mount['target']+'; no reconstruir.')
print('Variables JARVIS y rutas bind coinciden con los contenedores; no se imprimieron valores sensibles.')
PY
# Guardar las imágenes exactas antes de que build reutilice sus etiquetas.
python3 - "$BACKUP" "$STAMP" <<'PY'
import json,pathlib,subprocess,sys
root=pathlib.Path(sys.argv[1]); services={}
for c in json.loads((root/'containers.json').read_text()):
    service=c['Config']['Labels']['com.docker.compose.service']
    image='jarvis-rollback:'+sys.argv[2]+'-'+service
    subprocess.run(['sudo','docker','tag',c['Image'],image],check=True)
    services[service]={'image':image,'pull_policy':'never'}
(root/'rollback-images.json').write_text(json.dumps({'services':services}))
PY
RUNTIME=$(sudo docker ps -q --filter "label=com.docker.compose.project=$PROJECT" --filter label=com.docker.compose.service=llama-runtime)
test -n "$RUNTIME"
WEB_STATE=$(sudo docker inspect "$WEB" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
RUNTIME_STATE=$(sudo docker inspect "$RUNTIME" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
MODELS=$(sudo docker inspect "$RUNTIME" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/models"))')
printf '%s\n' "$WEB_STATE" "$RUNTIME_STATE" > "$BACKUP/state-paths"
"${OLD_DC[@]}" stop jarvis-web llama-runtime
if "${OLD_DC[@]}" config --services | grep -Fxq model-manager; then
  "${OLD_DC[@]}" stop model-manager  # También detener el escritor si C ya está instalada.
fi
sudo cp -a -- "$WEB_STATE" "$BACKUP/web-state"
sudo cp -a -- "$RUNTIME_STATE" "$BACKUP/runtime-state"
REGISTRY=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
service=json.load(open(sys.argv[1]))['services'].get('model-manager',{})
print(next((m['source'] for m in service.get('volumes',[]) if m['target']=='/registry'),'/srv/data/jarvis/model-library'))
PY
)
if test -d "$REGISTRY"; then
  sudo cp -a -- "$REGISTRY" "$BACKUP/model-library"
fi
# No podar imágenes ni borrar este respaldo durante la aceptación.
```

El respaldo incluye el `.env.local` original; conservar además cualquier
variable adicional del entorno del operador. Si la comprobación no coincide,
parar: no deducir perfil/rutas desde defaults ni del último modelo activo.
El JSON renderizado es respaldo, no reemplazo de los overlays o del dotenv. No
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
if "${OLD_DC[@]}" config --services | grep -Fxq model-manager; then
  printf '%s\n' 'Biblioteca ya configurada: conservar almacén, registro, secretos y variables existentes.'
else
  # Solo primera instalación C. MODELS procede del montaje real, no de un default.
  sudo env PYTHONPATH="$WORK/src" python3 -m jarvis.model_library.prepare \
    --models "$MODELS" --registry /srv/data/jarvis/model-library \
    --secrets /srv/data/jarvis/model-library-secrets --expected-mount /srv/data
  python3 - "$ENV_FILE" "$MODELS" <<'PY'
import json,pathlib,re,sys
path=pathlib.Path(sys.argv[1]); original=path.read_text()
store=json.loads((pathlib.Path(sys.argv[2])/'.jarvis-model-store.json').read_text())['store_id']
updates={'JARVIS_MODEL_REGISTRY_DIR':'/srv/data/jarvis/model-library',
         'JARVIS_LIBRARY_KEY_PATH':'/srv/data/jarvis/model-library-secrets/library-token',
         'JARVIS_MODEL_CONTROL_KEY_PATH':'/srv/data/jarvis/model-library-secrets/model-control-token',
         'JARVIS_MODEL_STORE_ID':store}
present=set(re.findall(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=',original,re.M))
if present.intersection(updates):
    raise SystemExit('Ya hay variables de biblioteca: no se sobrescribieron. Revisar su configuración antes de continuar.')
with path.open('a') as output:
    output.write('\n# Biblioteca C: solo rutas e identidad, no valores de secretos.\n')
    for key,value in updates.items(): output.write(key+'='+value+'\n')
PY
fi
# No exportar un perfil ni JARVIS_MODELS_DIR. El dotenv original conserva
# TODOS sus valores; solo la primera instalación añade cuatro claves nuevas.
DC=("${OLD_DC[@]}")
if ! printf '%s\n' "${FILES[@]}" | grep -Fxq "$WORK/docker-compose.models.yml"; then
  DC+=(-f "$WORK/docker-compose.models.yml")
fi
"${DC[@]}" config --quiet
"${DC[@]}" config --format json > "$BACKUP/next-compose.json"
python3 - "$BACKUP" <<'PY'
import json,pathlib,sys
root=pathlib.Path(sys.argv[1]); old=json.loads((root/'previous-compose.json').read_text())['services']
new=json.loads((root/'next-compose.json').read_text())['services']
for name,service in old.items():
    for key,value in service.get('environment',{}).items():
        if new[name].get('environment',{}).get(key)!=value:
            raise SystemExit('Cambió una variable existente: '+name+'/'+key+'; no construir.')
    mounts={m['target']:m for m in new[name].get('volumes',[])}
    for mount in service.get('volumes',[]):
        current=mounts.get(mount['target'],{})
        if any(current.get(k)!=mount.get(k) for k in ('source','type','read_only')):
            raise SystemExit('Cambió un montaje existente: '+name+'/'+mount['target']+'; no construir.')
print('Perfil, variables y montajes anteriores conservados.')
PY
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
sudo docker inspect "$WEB" --format '{{json .Mounts}}'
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

Comprobar **web → model-manager por el nombre real del servicio**, no solo
`config` ni el healthcheck local del gestor:

```bash
"${DC[@]}" exec -T jarvis-web python - <<'PY'
import json,os
from jarvis.model_library.client import LibraryClient
client=LibraryClient(os.environ['JARVIS_LIBRARY_KEY_FILE'])
assert (client.host,client.port)==('model-manager',8092)
# Propietario sintético solo para diagnóstico: no crea cuentas ni operaciones.
state=client.state('operator-connectivity-check')
print(json.dumps({'host':client.host,'port':client.port,'registry_version':state['version'],
                  'catalogue_entries':len(state['entries'])}))
PY
```

Debe terminar con código 0 y un catálogo; un gestor `healthy` por sí solo no
valida esta ruta. Después, en la UI autenticada, cargar Modelos, comprobar que
`/api/model-library` devuelve 200 y probar una instalación/cancelación propia.
El diagnóstico anterior comprueba DNS/conexión/autenticación interna desde
web, no reemplaza la prueba de sesión/Origin/CSRF del navegador. Esta integración
Docker y la aceptación física siguen pendientes hasta que las ejecute el operador.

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
`sudo docker stats --no-stream` es **una muestra puntual**, no pico ni p95.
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
# Recuperar también el entorno original, no solo los nombres de overlays.
ROLLBACK_DC=(sudo docker compose --project-name "$PROJECT" --env-file "$BACKUP/env.local.before")
for file in "${FILES[@]}"; do ROLLBACK_DC+=(-f "$file"); done
"${ROLLBACK_DC[@]}" -f "$BACKUP/rollback-images.json" config --quiet
"${ROLLBACK_DC[@]}" -f "$BACKUP/rollback-images.json" up -d --no-build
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
