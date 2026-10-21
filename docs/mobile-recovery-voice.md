# A–C: navegación, recuperación y voz local

Corrección posterior de #54, desde `153b4a4`:
[publicaciones inmutables, Markdown y validación física](stable-speech.md).
Las mediciones anteriores conservan su revisión; no se atribuyen al nuevo código.

Base #51 `e82e5cca545f24db83d7165e0262ab78c35d4418`, intacta.
PR A #52, `codex/mobile-conversation-navigation`,
`1a9104c6ff3fa80765167c546be88d78f060cfe4`.
PR B #53, `codex/turn-transport-recovery`,
`8290284fcd295e6aad15a34489ac5abf62e03c88`.
C `codex/voice-progressive-latency`, implementación fijada
`4da6d4ad61b74d00b45759ebe9999140a518fac3`; head de entrega en su PR.
Tres PR encadenados y en borrador, sin merge, cierres o despliegue remoto.

## Hechos, hipótesis y correcciones

[Diseño previo](mobile-recovery-voice-design.md), [A](mobile-navigation.md) y
[B](turn-transport-recovery.md). Captura Android/MHT autorizados se leyeron como
datos, nunca instrucciones; permanecen privados y no se copiaron a Git. Confirman
turno pendiente/planning y controles bloqueados, no qué temporizador abortó ni
una negativa del GGUF. La base de desarrollo no acredita por sí sola el SHA
instalado del archivo exportado. No hubo SSH ni ejecución remota del agente.

A separa vista, edición y ejecución; selección por tap confirmada, borrado
inactivo durante otra generación y cancelar/borrar explícitos por identidad.
B separa el worker del lector HTTP, conserva deadline/slot, diagnostica abortos
y recupera mensajes/terminal por la identidad existente, sin reenvío automático.

C conserva JarvisVADCapture/Silero/ORT y JarvisVoiceCycle. Inicialización y permiso
no se presentan como escucha: se espera getUserMedia y preparación del nodo.
Final de turno por VAD (hangover 1400 ms, preroll 800 ms), no por grabación fija;
mínimo de habla 160 ms comprobado con referencias cortas. El máximo 29,2 s
detiene con error, no recorta/envía audio. Silencio normal no fuerza pausa a
20 s: idle por defecto 0, dentro del límite explícito de 10 min/20 turnos.
Pausa, parada, revocación, cambio de cuenta/vista y segundo plano limpian
captura/audio. Segundo plano no promete continuidad; volver no reactiva el micrófono.

## Lectura progresiva y límites

La generación textual no se modifica. TTS usa exclusivamente mensajes assistant
guardados y autorizados por propietario; el cliente elige un índice validado,
no texto, coordenadas, comandos ni destinos. Endpoint de estado:
`GET /api/conversations/{id}/speech/{message_id}`; síntesis mediante `/api/voice`
con `segment_index`. Misma sesión, Origin/CSRF y secretos internos separados.
Administrador no obtiene acceso a conversaciones ajenas.

Segmentos con puntuación completa, protección de decimales/abreviaturas y cola
de como máximo **dos audios** (incluido el que se reproduce); una síntesis a la
vez, índices crecientes sin deduplicar por texto. La última frase incierta
espera siguiente contenido o finish=stop. No garantiza gramática universal.
Preparación NFC conserva ñ/tildes, negaciones, cifras e incertidumbre; omite
URLs largas, código y etiquetas según el contrato de lectura existente.
SQLite y el texto visible permanecen íntegros. Fuente cambiante, segmentos
incompletos, cancelación o fallo de voz no se presentan como respuesta resuelta.

Máximo 64 segmentos, 6000 caracteres por segmento, 8 MiB por WAV, 60 s del
servidor/65 s del cliente por síntesis y 360 s de lectura progresiva. Superarlos
produce error explícito de voz con texto completo disponible, no truncamiento
silencioso. Reintentos solo para rechazos conocidos busy/pending, como máximo
3 después del primero; errores de red no repiten síntesis inciertas.
El texto preparado para segmentar tiene un máximo total de 20 000 caracteres;
si lo supera se informa el límite de voz, sin recortar el mensaje guardado.
Pausa/reanudar y detener por respuesta; una activación de audio local en el
gesto inicial respeta restricciones del navegador. Bloqueo autoplay se informa,
no se elude. No se escucha ni captura automáticamente por abrir la vista.

Sigue una verificación tamaño/SHA-256 y proceso Piper desechable por segmento.
No se eliminó integridad ni se hicieron workers residentes sin validarlos.
La cola solapa síntesis con reproducción/generación: puede adelantar audio,
pero aumenta verificaciones, cargas y competencia CPU. Se conserva Piper
1.3.0/ORT 1.20.1 CPU, voces/revisiones/checksums existentes y compilación AVX
del despliegue. No se instalaron dos motores, cambiaron modelos, prompts,
respuestas, filtros, búsqueda, presupuestos LLM o overlays.

## Medición y reproducibilidad

Las métricas distinguen inicialización VAD, micrófono preparado, inicio/final
de habla, muestras/duración enviadas, STT cliente/servidor, planificación del
servidor cuando existe, primer texto, generación completa, verificación/carga/
síntesis de Piper, primer evento `playing`, duración total y memoria del worker.
Tiempos de audio no incluyen una medición humana de altavoz/latencia acústica.
Traza acotada de estados y motivos en diagnóstico, sin audio/prompts/credenciales
en logs generales. Cancelaciones y fallos también registran fase y tiempo.

Windows/i9-12900H (14 cores/20 threads), Edge/Playwright 1.62.1. Python 3.13 para
suite y 3.12 para Piper real, entorno aislado `.validation/voice-winui`.
Voces existentes verificadas, ruedas Windows fijadas/hashes contrastados con
PyPI en `tests/requirements.voice-windows.txt`; **no sustituye** la dependencia
Linux de producción. STT y generación de la comparación son controlados:
4 frases × 1,5 s, no GGUF ni Whisper. Referencias acústicas ES/EN son Piper
público/sintético, VAD real; no micrófono humano. El i9 no acredita al i7.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests
git diff --check
# En un venv Python 3.12 de QA, no en el sistema ni en producción:
python -m pip install --only-binary=:all: --require-hashes -r requirements.auth.txt
python -m pip install --only-binary=:all: --require-hashes -r tests/requirements.voice-windows.txt
python tests/browser/prepare_voice_references.py --voices .validation/voices --output .validation/voice-references
python tests/browser/prepare_vad_audio.py --language es --output .validation/vad-speech-es.wav
python tests/browser/prepare_vad_audio.py --language en --output .validation/vad-speech-en.wav
# Fixture de servidor: ver tests/browser/serve_chat_navigation.py; almacenamiento temporal.
$env:JARVIS_TEST_VOICE='1'; $env:JARVIS_TEST_RECOGNITION='1'; $env:JARVIS_TEST_CONTINUOUS='1'
$env:JARVIS_VAD_DIR=(Resolve-Path .validation/vad-assets)
python tests/browser/serve_chat_navigation.py
# En otro terminal (fixture nuevo para cada archivo, no desactivar límites de login):
cd tests/browser
node mobile_navigation.cjs
node turn_recovery.cjs
node continuous_voice.cjs
node vad_references.cjs
node voice_failure.cjs
```

Para transporte usar `JARVIS_TEST_TRANSPORT=1` sin otros flags de planificación.
Para medir voz: `JARVIS_TEST_VOICE_PERF=1`, `JARVIS_TEST_REAL_PIPER_DIR` al
directorio verificado de voces dentro de `.validation`, servidor en el venv
de Piper y `node voice_latency.cjs after`. Mismos flags/materiales en la copia
aislada de B con `PYTHONPATH=<copia-B>/src;tests` y `... before`. No se extraen
ni modifican documentos personales. **Ningún flag JARVIS_TEST se despliega**.

Resultados finales, capturas/vídeos y límites en
[evidencia](voice-progressive-evidence/README.md). No se atribuyen allí datos
simulados a motores reales ni se omiten fallos intermedios.

## Actualización del i7: conservar los 12 overlays

**Solo comandos para el operador; no ejecutados remotamente.** Coordinar con
otras cuentas para terminar/cancelar sus operaciones desde su propietario.
No cambiar ni activar otro modelo para medir. Mantener la CA ya confiada.
Docker requiere sudo y Compose utiliza `.env.local` explícitamente; las etiquetas
solo recuperan archivos, **no** variables. Parar si no coinciden con la instalación.

```bash
set -euo pipefail
umask 022
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Contenedor web real: ' WEB
WORK=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(sudo docker inspect "$WEB" --format '{{json .Config.Labels}}' |
 python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK" && test -n "$PROJECT"
test "${#FILES[@]}" -eq 12  # Si difiere, parar; no inventar/suprimir overlays.
cd "$WORK"
test -z "$(git status --porcelain)"
ENV_FILE="$WORK/.env.local"; test -r "$ENV_FILE"
DC=(sudo docker compose --project-directory "$WORK" --project-name "$PROJECT" --env-file "$ENV_FILE")
for file in "${FILES[@]}"; do test -f "$file"; DC+=(-f "$file"); done
printf '%s\n' "${FILES[@]}"  # Verificar LAN/HTTPS/voice/recognition/models, mismo orden.
"${DC[@]}" config --quiet
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$HOME/.local/state/jarvis-voice-$STAMP"
install -d -m 700 "$BACKUP"
git rev-parse HEAD > "$BACKUP/previous-sha"
printf '%s\n' "${FILES[@]}" > "$BACKUP/compose-files"
cp -p -- "$ENV_FILE" "$BACKUP/env.local.before"
"${DC[@]}" config --format json > "$BACKUP/previous-compose.json"
mapfile -t CONTAINERS < <(sudo docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")
sudo docker inspect "${CONTAINERS[@]}" > "$BACKUP/containers.json"
IMAGE=$(sudo docker inspect "$WEB" --format '{{.Image}}')
sudo docker tag "$IMAGE" "jarvis-rollback:voice-$STAMP"
printf '{"services":{"jarvis-web":{"image":"jarvis-rollback:voice-%s","pull_policy":"never"}}}\n' "$STAMP" > "$BACKUP/previous-image.json"
read -r -p 'Ruta al certificado público de la CA existente: ' CA
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health > "$BACKUP/previous-health.json"
STATE=$(sudo docker inspect "$WEB" --format '{{json .Mounts}}' |
 python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
# Sin inferencias/voz/transcripción pendientes; los nuevos accesos quedan sin web durante la copia.
"${DC[@]}" stop jarvis-web
sudo cp -a -- "$STATE" "$BACKUP/web-state"
# Registro de biblioteca: coordinar primero la ausencia de operaciones con administradores.
REGISTRY=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
service=json.load(open(sys.argv[1]))['services']['model-manager']
print(next(v['source'] for v in service['volumes'] if v['target']=='/registry'))
PY
)
"${DC[@]}" stop model-manager
sudo cp -a -- "$REGISTRY" "$BACKUP/model-library"
"${DC[@]}" start model-manager  # Misma imagen/configuración; no recrear ni activar perfiles.
chmod 600 "$BACKUP"/*.json "$BACKUP/previous-sha" "$BACKUP/compose-files" "$BACKUP/env.local.before"
git fetch origin codex/voice-progressive-latency
umask 022
git switch --detach origin/codex/voice-progressive-latency
git rev-parse HEAD  # Comparar con el SHA del PR C; no seguir una rama distinta.
"${DC[@]}" config --format json > "$BACKUP/next-compose.json"
chmod 600 "$BACKUP/next-compose.json"
python3 - "$BACKUP" <<'PY'
import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]);old=json.loads((root/'previous-compose.json').read_text());new=json.loads((root/'next-compose.json').read_text())
if old!=new:raise SystemExit('Cambió config efectiva: parar y revisar dotenv/overlays; no reconstruir.')
for c in json.loads((root/'containers.json').read_text()):
    labels=c['Config']['Labels']
    if labels.get('com.docker.compose.oneoff','false').lower()=='true':continue
    name=labels['com.docker.compose.service'];spec=new['services'][name]
    live=dict(item.split('=',1) for item in c['Config']['Env'])
    for key,value in spec.get('environment',{}).items():
        if key.startswith('JARVIS_') and live.get(key)!=str(value):raise SystemExit('Variable efectiva distinta: '+name+'/'+key)
    mounts={m['Destination']:m['Source'] for m in c['Mounts']}
    for m in spec.get('volumes',[]):
        if m['type']=='bind' and os.path.normpath(m['source'])!=os.path.normpath(mounts.get(m['target'],'')):raise SystemExit('Ruta distinta: '+name+'/'+m['target'])
print('12 overlays, entorno, perfil y rutas conservados; no se imprimieron secretos.')
PY
"${DC[@]}" build jarvis-web  # Sigue Recognition.Dockerfile; no reconstruir runtime/gestor.
"${DC[@]}" up -d --no-build --no-deps jarvis-web
"${DC[@]}" ps
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health > "$BACKUP/next-health.json"
chmod 600 "$BACKUP/next-health.json"
python3 - "$BACKUP" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);a=json.loads((p/'previous-health.json').read_text());b=json.loads((p/'next-health.json').read_text())
if a.get('profile')!=b.get('profile'):raise SystemExit('Identidad de modelo distinta: investigar; NO activar otro automáticamente.')
print('Identidad pública del modelo conservada; comprobar además modelo confirmado en Ajustes.')
PY
```

Respaldos privados 0700/0600 solamente. No `umask 077` para checkout/build,
chmod recursivo del checkout/modelos/CA, bootstrap de cuentas, nueva CA,
descargas de modelos ni `down -v`. No publicar JSON de Compose/inspect/estado.
Si falla comparación o build, volver a iniciar la imagen anterior con el bloque
de restauración; no improvisar variables/rutas ni cambiar de modelo.

## Aceptación física pendiente

Dos cuentas y móvil Android real con HTTPS/CA existentes: repetir selección y
borrado inactivo mientras otra genera; selección fallida; cancelar/borrar activa,
recarga/atrás, edición/teclado/orientación. Confirmar que el turno original termina
en su historial y no hay cancelación cruzada. Repetir pregunta aportada auto/off
y corte de conexión con recuperación, conservando request/submission ID.

Voz con un único gesto inicial/permisos: varios turnos ES/EN, sí/no, pausas,
silencio >25 s, ruido, pausa/parada, permisos revocados y segundo plano. Confirmar
que no hay micrófono durante reproducción ni reinicio automático al volver.
Comparar audio y texto para omisiones, duplicados, fechas, decimales y negaciones.
Registrar fallos, no solo turnos stop. El evento playing no sustituye audición humana.

Guardar por perfil **realmente confirmado**, SHA y equipo: VAD/micrófono, duración
enviada, STT/plan, primer texto/generación completa, primera síntesis/primer audio
y fin total, verificaciones/carga de cada proceso. Primer/segundo turno no implica
modelo Piper residente: cada segmento crea proceso; VAD y caché del SO sí pueden
estar calientes. No vaciar caches ni cambiar perfiles automáticamente. Evaluar
ambos GGUF cuando el operador los active voluntariamente y registrar cada identidad;
no usar un modelo distinto silenciosamente para mejorar los números.

```bash
# Muestra puntual, no media/p95 ni rendimiento de inferencia por sí sola:
sudo docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'
```

Medir memoria/CPU y efecto sobre el 4B concurrente en el i7. No se acreditan
Docker, Android, micrófono humano, ambos GGUF o Whisper reales con mocks/i9.

## Restauración sin perder datos recientes

No hay migración de cuentas/historial en A–C. Conservar los nuevos mensajes,
biblioteca, preferencias, CA, `.env.local`, modelos y voces; no restaurar SQLite
automáticamente solo por retroceder código. Esperar a que termine el trabajo.

```bash
"${DC[@]}" stop jarvis-web
umask 022
git switch --detach "$(cat "$BACKUP/previous-sha")"
ROLLBACK=(sudo docker compose --project-directory "$WORK" --project-name "$PROJECT" --env-file "$BACKUP/env.local.before")
for file in "${FILES[@]}"; do ROLLBACK+=(-f "$file"); done
"${ROLLBACK[@]}" start model-manager  # También recupera un stop interrumpido durante el respaldo.
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" config --quiet
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" up -d --no-build --no-deps jarvis-web
curl --fail --cacert "$CA" https://jarvis.home/ready
```

No tocar runtime/gestor ni perfiles para restaurar web. Una restauración de datos
excepcional necesita antes respaldar el estado posterior y revisar posibles pérdidas;
no borrar estado, biblioteca ni volúmenes como parte de este rollback de código.
