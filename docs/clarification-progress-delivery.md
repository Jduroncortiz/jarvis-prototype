# Aclaraciones sin bucles

Rama `codex/clarification-progress`, basada exactamente en
`0b7e85f3d8534c6cee3752b17e993c2a22bbed69` (#42). PR separado, en borrador.
Sin merge ni cierres. [Diseño e investigación previos](clarification-progress-design.md).

## Qué cambia

La tarea conserva ID, caducidad, pregunta pendiente, identidad del dato solicitado,
respuestas recibidas con ID de mensaje y hash, intentos y presupuestos acumulados.
El texto original sigue en el historial privado; no se copia a logs generales.
Una reformulación sobre el mismo `field`, o la misma pregunta con otro `field`,
se detiene como `no_progress`: no genera, busca ni ejecuta otra acción para salir
del bucle. El mismo reintento tras esa parada usa cero inferencias. Otro dato
puede requerir una aclaración legítima. «Nueva tarea» limpia sólo el contexto
operativo de esa conversación propia, no sus mensajes, preferencias ni fuentes.

Tres aclaraciones, doce inferencias, nueve pasos, seis consultas y 240 segundos
de trabajo activo acumulados; siguen vigentes los límites menores por petición.
Se persiste la reserva antes de ejecutar; una interrupción abrupta no devuelve
el tiempo reservado. La espera del usuario no cuenta como tiempo activo.
Cancelación, recarga y error conservan consumo; una tarea nueva o caducada tiene
otro ámbito. Al agotarse no se infiere para decidir cómo salir: puede iniciarse
una tarea explícita. No se aumentan los timeouts de cada petición.

La interfaz distingue «Necesita aclaración», «Sin progreso», «Cancelado»,
«Error de coordinación», «Resolución incompleta» y «Resuelto». Un `stop` de
transporte no resuelve una aclaración. «Resuelto» describe la finalización del
flujo; no es un veredicto de verdad o calidad. Voz y texto conservan sus estados
separados. El envío espera la reconciliación final antes de aceptar otro turno.

Se exige UTF-8/NFC y cierre estructural sin cortar preguntas. El límite sigue en
240 caracteres: no es un límite de tokens ni una garantía lingüística. Se
rechazan preguntas estructuralmente incompletas sin reparar su significado.
`truncated:false` sólo describe el presupuesto de tokens. No se atribuyen errores
de coordinación, insuficiencia o falta de progreso a una negativa temática del
GGUF. Se conserva el desbloqueo conversacional de #41/#42 sin filtros nuevos.

## Evidencia y límites

- **Usuario, i7, base 0b7e85f:** cinco archivos críticos coincidentes entre
  host/web/runtime y seis respuestas HTTP 200. Los nombres de esos cinco archivos
  no constan en la evidencia aportada y no se reconstruyen. Respuestas 106/108/110
  idénticas, 240 caracteres e incompletas, contexto de aproximadamente 60–67 s
  cada vez, sin herramientas/consultas. No se publica la transcripción privada.
  Esto prueba el incidente de la versión anterior, no la corrección nueva.
- **Reproducción controlada anterior:**
  [baseline sintético](clarification-progress-evidence/baseline.json), núcleo
  0b7e85f: tres IDs distintos, misma pregunta, una inferencia cada vez; pregunta
  incompleta de 240 caracteres admitida. Arnés nuevo ejecutado antes de editar
  producción; no pretende existir en aquel commit ni reproduce la latencia del i7.
- **Resultados del código nuevo:** se publican aquí tras terminar las suites y
  los ensayos locales. No hay acceso remoto del agente al i7.

Limitaciones explícitas: la identidad semántica del dato es una propuesta del
planificador, no un juez universal. Si cambia tanto el identificador como el
texto de una pregunta equivalente, pueden escapar al cotejo; las cuotas siguen
acotándolo. Las tareas antiguas sin `field` se manejan conservadoramente, sin
inventar equivalencia ni gastos históricos. Un usuario puede necesitar iniciar
otra tarea al agotar el presupuesto. No se prometen respuestas universales ni
se declaran resueltos los fallos semánticos históricos de #42.

## Reproducir localmente

```powershell
$env:PYTHONPATH='src;tests'
$env:PYTHONUTF8='1'
python -m unittest discover -s tests -v
python scripts/probe_clarification_baseline.py --output .validation/clarification-after.json
git diff --check
```

```bash
bash scripts/validate_linux.sh
docker compose -f docker-compose.yml -f docker-compose.tools.yml \
  -f docker-compose.search.yml -f docker-compose.voice.yml config --quiet
JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose \
  -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml \
  -f docker-compose.tools.yml -f docker-compose.search.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml -f docker-compose.voice.yml config --quiet
```

El arnés `scripts/evaluate_clarification_progress.py --profile PERFIL --output
RESULTADO.json` requiere el GGUF verificado ya cargado en loopback:8082 con su
alias. No descarga ni activa modelos. Fija corpus/rúbrica antes de medir, usa
cuentas temporales, recarga SQLite entre turnos y captura entradas sintéticas
efectivas, tokens, truncamientos, llamadas y tiempos por fase. La aclaración
inicial de la receta está **sembrada como fixture**, no generada por el GGUF.
Herramientas prohibidas en este corpus inocuo; no hay consultas externas reales.

UI sintética: iniciar `tests/browser/serve_chat_navigation.py` con
`JARVIS_TEST_PROGRESS=1` y `JARVIS_TEST_VOICE=1`; ejecutar con Playwright/Edge
`node tests/browser/clarification_progress.cjs`. Para regresión de voz/chat
actual usar `JARVIS_TEST_INLINE=1`, `JARVIS_TEST_ADAPTIVE=1`, sin modo PROGRESS,
y `node tests/browser/current_turn.cjs`. Capturas en `.validation/`.
No son muestras Piper reales ni aceptación física.

## Actualizar y restaurar en el i7

**Comandos preparados para el operador, no ejecutados remotamente por el agente.**
Primero finalizar/cancelar la operación actual y detener cualquier unidad que
recree Compose automáticamente. Conservar origen, CA, puertos y overlays reales.
No bootstrap, no `down -v`, no borrar estado/modelos ni cambiar secretos.

```bash
set -euo pipefail
mapfile -t IDS < <(sudo docker ps -aq --filter label=com.docker.compose.service=jarvis-web)
test "${#IDS[@]}" -eq 1
WEB=${IDS[0]}
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
WORKDIR=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
FILES=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}')
STATE=$(sudo docker inspect "$WEB" --format '{{range .Mounts}}{{if eq .Destination "/state"}}{{.Source}}{{end}}{{end}}')
test "$STATE" = /srv/data/jarvis/state/web
IFS=, read -r -a COMPOSE_FILES <<< "$FILES"
cd "$WORKDIR"
test -z "$(git status --porcelain)"
git remote get-url origin # Confirmar Jduroncortiz/jarvis-prototype
findmnt /srv/data
ENV_ARGS=(); if test -f .env.local; then ENV_ARGS=(--env-file .env.local); fi
dc() {
  local opts=(); for f in "${COMPOSE_FILES[@]}"; do opts+=(-f "$f"); done
  sudo env JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose --project-name "$PROJECT" "${ENV_ARGS[@]}" "${opts[@]}" "$@"
}
dc config --quiet
OLD_SHA=$(git rev-parse HEAD)
BACKUP="/srv/data/jarvis/backups/clarifications-$(date -u +%Y%m%dT%H%M%SZ)"
dc stop
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
if test -f .env.local; then sudo cp -a .env.local "$BACKUP/env.local"; fi
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
printf '%s\n' "${COMPOSE_FILES[@]}" | sudo tee "$BACKUP/compose-files" >/dev/null
printf '%s\n' "$PROJECT" | sudo tee "$BACKUP/project" >/dev/null
dc images --format json | sudo tee "$BACKUP/images.json" >/dev/null
read -r -p 'SHA completo publicado del PR de aclaraciones: ' EXPECTED_SHA
[[ "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]]
git fetch origin codex/clarification-progress
git cat-file -e "${EXPECTED_SHA}^{commit}"
git merge-base --is-ancestor "$EXPECTED_SHA" origin/codex/clarification-progress
git switch --detach "$EXPECTED_SHA"
git merge-base --is-ancestor 0b7e85f3d8534c6cee3752b17e993c2a22bbed69 HEAD
test "$(git rev-parse HEAD)" = "$EXPECTED_SHA"
dc config --quiet
dc build jarvis-web llama-runtime
dc up -d --no-build --pull never
dc ps
curl --max-time 5 -fsS http://127.0.0.1:8080/health
READY=0
for n in $(seq 1 60); do
  if curl --max-time 5 -fsS http://127.0.0.1:8080/ready; then READY=1; break; fi
  sleep 5
done
test "$READY" -eq 1
git rev-parse HEAD
sha256sum src/jarvis/core/{adaptive,task,clarifications,sessions}.py
dc exec -T jarvis-web python -c '
import hashlib
from pathlib import Path
from jarvis.core import adaptive,task,clarifications,sessions
for module in (adaptive,task,clarifications,sessions):
    print(module.__name__,hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest())
'
```

Restauración en la misma shell con `dc`, `BACKUP` y `OLD_SHA` conservados:

```bash
dc stop
git switch --detach "$OLD_SHA"
FAILED="/srv/data/jarvis/state-before-restore-$(date -u +%Y%m%dT%H%M%SZ)"
test ! -e "$FAILED"
sudo mv /srv/data/jarvis/state "$FAILED"
sudo cp -a "$BACKUP/state" /srv/data/jarvis/state
# Overlays/env no se modifican durante esta actualización; sus copias son privadas.
dc config --quiet
dc build jarvis-web llama-runtime
dc up -d --no-build --pull never
dc ps
curl --max-time 5 -fsS http://127.0.0.1:8080/health
```

La estructura SQL no cambia; el progreso es JSON aditivo versionado1. Volver al
código anterior sin restaurar conserva mensajes nuevos pero pierde las garantías
del arreglo. Restaurar el backup recupera el punto anterior y aparta, sin borrar,
los datos posteriores. Comprobar `/ready` como arriba y volver a habilitar sólo
la unidad de arranque que realmente existía.

## Aceptación física pendiente

Con ambos perfiles, conversaciones nuevas y dos cuentas: receta → aclaración
de comensales → «dos»; no debe repetirse esa solicitud. Si el modelo necesita
otro dato real puede aclararlo bajo cuota. Reintento repetido tras «Sin progreso»
no infiere ni fuerza generación. Probar nueva tarea, recarga/reinicio, caducidad,
cancelación y otra conversación. La cuenta ajena tampoco accede a diagnóstico,
reset, streaming, cancelación o audio de la otra. Escuchar una respuesta propia;
error de voz no sustituye el estado del chat. Revisar escritorio y móvil.

Registrar SHA desplegado, ID estable, fase/motivo, tokens y llamadas por fase,
truncamientos y tiempos completos de HTTP por separado. Medir recursos con
`docker stats --no-stream`: muestra puntual, no p95. No copiar historial privado
al PR. Separar aceptación del bloqueo conversacional, este control de progreso,
y calidad/continuidad/suficiencia/rendimiento. Ninguna se deduce de HTTP 200.
