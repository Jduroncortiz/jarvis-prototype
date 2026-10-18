# Interfaz unificada, entrega sobre #50

Rama `codex/ui-workspace`, base exacta
`cc9504de711c4f6a2655806b0ce755a41b371136`. PR nuevo en borrador; no modifica
#48/#49/#50, no merge, cierres o despliegue remoto. Diseño e investigación
previos en [ui-workspace-design.md](ui-workspace-design.md).

## Alcance

Cabecera: Conversación y menú de usuario → Ajustes. `/` y `/conversation`
son modos texto/voz de la misma vista; cambiar de modo no recrea historial ni
conversación. Historial lateral plegable y bajo demanda en móvil; editor
separado del scroll, con altura visual del navegador. Opciones por conversación
en diálogo, fuentes compactas y diagnósticos cerrados inicialmente.

Ajustes: Preferencias (idiomas independientes, conversación, voz), Cuenta
(identidad/contraseña/salir), Información (modelo confirmado, disponibilidad y
capacidades). Solo administradores: Modelos (catálogo y activación juntos),
Usuarios, Sistema (valores/límites/herramientas). Parámetros avanzados plegados.
Sin formularios administrativos en las páginas enviadas a usuarios normales.
Ocultación y redirecciones de presentación no sustituyen la autorización API.

Las rutas `/account`, `/models`, `/admin`, `/settings`, `/index.html` redirigen
una vez a su destino canónico por rol, sin bucles. Recarga y enlaces directos
conservan la sesión del servidor; atrás/adelante entre modos usa History API,
entre ajustes usa documentos normales. BFCache y cambios de cuenta ocultan
la vista anterior antes de recargar. No se guardan credenciales en storage.

El servidor determina rol e idioma antes de mostrar el shell y entrega el
catálogo local junto a él. Se elimina la inserción tardía de Idiomas y enlaces.
Sesión única con reintento, GET simultáneos compartidos y plazos acotados;
secciones de preferencias/sistema cargan y fallan independientemente.
Formularios tienen su lugar desde el principio; nunca se rellenan por polling.
Modelos se actualiza por identidad sin reconstruir filas, controles o detalles.
Los diagnósticos abiertos son una instantánea actualizable explícitamente.

Polling de vistas suspendido al ocultar/salir, sin timers duplicados; volver
reconcilia operaciones existentes, no las reenvía. Carga VAD/ORT diferida hasta
voz, sin iniciar captura al entrar o volver. Cambiar a texto/salir detiene
captura, STT, audio/ciclo pertinentes mediante sus contratos existentes.
Revisión manual y voz continua conservadas. Historial, APIs, coordinador,
prompts, inferencia, presupuestos, STT/TTS, supervisor/modelos y Compose no se
modifican. No hay framework nuevo, CDN ni recursos visuales externos.

## Pruebas reproducibles

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests
git diff --check
npm ci --prefix tests/browser
# Terminal 1, solo desarrollo: cuentas y almacenamiento TEMPORALES.
JARVIS_TEST_LIBRARY=1 JARVIS_TEST_LIBRARY_SLOW=1 JARVIS_TEST_VOICE=1 \
JARVIS_TEST_RECOGNITION=1 JARVIS_TEST_CONTINUOUS=1 \
JARVIS_VAD_DIR=/ruta/de/assets/VAD/verificados PYTHONPATH=src:tests \
python tests/browser/serve_chat_navigation.py
# Terminal 2: ejecutar cada archivo con un fixture nuevo, sin desactivar login.
(cd tests/browser && node ui_workspace.cjs)
(cd tests/browser && node ui_workspace_behaviour.cjs)
(cd tests/browser && node ui_workspace_accessibility.cjs)
(cd tests/browser && node ui_comparison.cjs after)
# Audio sintético preparado con prepare_vad_audio.py, según la guía de B:
(cd tests/browser && node continuous_voice.cjs)
```

Los flags de fixture nunca se añaden al despliegue. Sus GGUF, runtime, STT,
LLM y TTS son controlados. VAD y navegador sí son reales. No confundir estos
ensayos con micrófono humano, GGUF/Piper/Whisper reales, Docker o i7.
Estos scripts se ejecutaron en Windows con Edge instalado (Playwright
`channel: msedge`), no en el Ubuntu del i7. En PowerShell usar `PYTHONPATH=src;tests`
mediante `$env:PYTHONPATH` y asignar los flags mediante `$env:...`; los ejemplos
anteriores muestran sintaxis Bash. Preparación de VAD y los tres WAV en
[Voz continua, reproducir](continuous-voice.md#reproducir-y-actualizar).
Resultados, capturas y vídeos: [evidencia](ui-workspace-evidence/README.md).

## Actualización física sin perder configuración

Solo para el operador en el i7; **no ejecutado por el agente**. Requiere base
#50 ya preparada o resolver primero su guía, sin bootstrap ni nueva CA. Docker
requiere sudo; conservar exactamente `.env.local` y todos los overlays reales,
incluidos LAN/HTTPS/voz/Recognition/biblioteca. No deducir variables de etiquetas.

**Checkout con umask 022.** Los permisos 0700/0600 se limitan al respaldo y a
secretos. No ejecutar git/build bajo un umask 077 heredado ni hacer chmod
recursivo del checkout, `/srv/data`, modelos o certificados.

```bash
set -euo pipefail
umask 022
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
read -r -p 'Contenedor web real: ' WEB
WORK=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(sudo docker inspect "$WEB" --format '{{json .Config.Labels}}' |
  python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK" && test -n "$PROJECT" && test "${#FILES[@]}" -gt 0
cd "$WORK"
test -z "$(git status --porcelain)"  # Si hay trabajo local, parar y conservarlo.
ENV_FILE="$WORK/.env.local"
test -r "$ENV_FILE"
DC=(sudo docker compose --project-name "$PROJECT" --env-file "$ENV_FILE")
for file in "${FILES[@]}"; do test -f "$file"; DC+=(-f "$file"); done
"${DC[@]}" config --quiet
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$HOME/.local/state/jarvis-ui-$STAMP"
install -d -m 700 "$BACKUP"
git rev-parse HEAD > "$BACKUP/previous-sha"
printf '%s\n' "${FILES[@]}" > "$BACKUP/compose-files"
cp -p -- "$ENV_FILE" "$BACKUP/env.local.before"
"${DC[@]}" config --format json > "$BACKUP/previous-compose.json"
mapfile -t CONTAINERS < <(sudo docker ps -aq --filter "label=com.docker.compose.project=$PROJECT")
sudo docker inspect "${CONTAINERS[@]}" > "$BACKUP/containers.json"
IMAGE=$(sudo docker inspect "$WEB" --format '{{.Image}}')
sudo docker tag "$IMAGE" "jarvis-rollback:ui-$STAMP"
printf '{"services":{"jarvis-web":{"image":"jarvis-rollback:ui-%s","pull_policy":"never"}}}\n' "$STAMP" > "$BACKUP/web-image.json"
chmod 600 "$BACKUP"/*
```

Antes de detener: esperar a que no haya descarga/activación pendiente (o
cancelarla desde su cuenta). No cancelar operaciones ajenas. Para respaldo
consistente de cuentas/historial, detener web; si existe gestor, detener su
escritor después de terminar operaciones y copiar registro real. No copiar
todos los GGUF ni restaurarlos automáticamente por un cambio de UI.

```bash
STATE=$(sudo docker inspect "$WEB" --format '{{json .Mounts}}' | python3 -c 'import json,sys; print(next(m["Source"] for m in json.load(sys.stdin) if m["Destination"]=="/state"))')
"${DC[@]}" stop jarvis-web
sudo cp -a -- "$STATE" "$BACKUP/web-state"
if "${DC[@]}" config --services | grep -Fxq model-manager; then
  "${DC[@]}" stop model-manager
  REGISTRY=$(python3 - "$BACKUP/previous-compose.json" <<'PY'
import json,sys
service=json.load(open(sys.argv[1]))['services']['model-manager']
print(next(m['source'] for m in service['volumes'] if m['target']=='/registry'))
PY
)
  sudo cp -a -- "$REGISTRY" "$BACKUP/model-library"
fi
git fetch origin codex/ui-workspace
umask 022
git switch --detach origin/codex/ui-workspace
git rev-parse HEAD  # Contrastar con el SHA publicado del nuevo PR.
"${DC[@]}" config --format json > "$BACKUP/next-compose.json"
chmod 600 "$BACKUP/next-compose.json"
python3 - "$BACKUP" <<'PY'
import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1])
old=json.loads((root/'previous-compose.json').read_text())
new=json.loads((root/'next-compose.json').read_text())
if old!=new: raise SystemExit('Cambió la configuración efectiva: no construir; revisar dotenv y overlays.')
for c in json.loads((root/'containers.json').read_text()):
    labels=c['Config']['Labels']
    if labels.get('com.docker.compose.oneoff','false').lower()=='true': continue
    name=labels['com.docker.compose.service']; spec=new['services'][name]
    live=dict(item.split('=',1) for item in c['Config']['Env'])
    for key,value in spec.get('environment',{}).items():
        if key.startswith('JARVIS_') and live.get(key)!=str(value):
            raise SystemExit('Variable distinta a la instalada: '+name+'/'+key)
    mounts={m['Destination']:m['Source'] for m in c['Mounts']}
    for m in spec.get('volumes',[]):
        if m['type']=='bind' and os.path.normpath(m['source'])!=os.path.normpath(mounts.get(m['target'],'')):
            raise SystemExit('Ruta distinta a la instalada: '+name+'/'+m['target'])
print('Configuración, perfil y rutas conservados; no se imprimieron valores sensibles.')
PY
# Revisar que build.dockerfile/imagen efectivos de web siguen siendo Recognition.
"${DC[@]}" build jarvis-web
"${DC[@]}" up -d --no-build
"${DC[@]}" ps
read -r -p 'Certificado público de la CA existente: ' CA
curl --fail --cacert "$CA" https://jarvis.home/health
curl --fail --cacert "$CA" https://jarvis.home/ready
```

No se reconstruyen runtime/gestor ni se cambia de modelo; `up` conserva sus
imágenes/configuración. No modificar variables, rutas ni orden de archivos
para arreglar un problema de presentación. Los respaldos contienen información
privada: no publicarlos. El comparador se detiene ante diferencias, no las corrige.

Validar con dos cuentas ES/EN: recarga, enlaces antiguos, atrás/adelante,
preferencias editándose, chat/streaming/cancelación/continuación/fuentes/lectura;
texto↔voz con mismo historial, revisión manual, varios turnos automáticos,
salida y permisos revocados. Modelos: operación propia continúa al navegar y
se reconcilia sin duplicar. Confirmar modelo activo/estado no cambian por
abrir Ajustes. Android real: teclado, orientación, zoom, micrófono/altavoz,
segundo plano. Registrar errores y métricas reales sin atribuirles las de QA.

## Restauración

UI no migra cuentas ni cambia perfiles; conservar datos escritos después del
respaldo. No restaurar SQLite/registro por defecto ni activar otro modelo para
volver solo a la UI de #50. Si se restaura una versión anterior a biblioteca,
seguir primero su [procedimiento de perfil original](model-library.md).

```bash
"${DC[@]}" stop jarvis-web
umask 022
git switch --detach "$(cat "$BACKUP/previous-sha")"
ROLLBACK=(sudo docker compose --project-name "$PROJECT" --env-file "$BACKUP/env.local.before")
for file in "${FILES[@]}"; do ROLLBACK+=(-f "$file"); done
"${ROLLBACK[@]}" -f "$BACKUP/web-image.json" config --quiet
"${ROLLBACK[@]}" -f "$BACKUP/web-image.json" up -d --no-build
```

Mantener `.env.local`, biblioteca, estado, CA, TLS, Piper/Whisper y GGUF.
No `down -v`, bootstrap, regeneración de certificados, limpieza de imágenes ni
chmod restrictivo general. Ante restauración de datos imprescindible, detener
escritores y respaldar primero el estado posterior; documentar posibles pérdidas.
