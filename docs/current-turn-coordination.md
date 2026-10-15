# Coordinación del turno actual

Base actual: PR #41, `4ae91f0128db14db22a61c8f6674ad6ab3faf622`, sobre
#40 `03607cfc81bd683fc1545eb338e74b0dfb729a66`.
Rama: `codex/current-turn-coordination`; PR separado en borrador, sin merge ni
cierres. Se conservan cuentas, historial, modelos, Piper, secretos y overlays.
Se conserva íntegro el arreglo de SafeSearch de #41 (`0`, `kp=-2`) y sus
controles conversacionales. No se añaden filtros temáticos ni sustituciones de
respuestas; Aggressive no cambia. #41 y esta corrección siguen separados.

## Evidencia del usuario, no ejecución del agente

- Mensaje 62: pide Leuven, ejecuta Bruselas y acepta `structured_data`;
  contexto 42,9257 s.
- Mensajes 66/68: extrae `location="mañana en Leuven, Belgium"`.
- Mensajes 78/80: consejo de ropa devuelve sólo previsión.
- Mensaje 82: «Gracias» vuelve a consultar meteorología.
- Mensajes 84/88: petición creativa/clarificación acaba en `tool_incompatible`;
  el primero tarda 81,8255 s tras búsqueda/CAPTCHA y reclasificación.
- Estado `need="resolved need"`, literal del ejemplo del protocolo.

Piper audible fue confirmado anteriormente por el usuario, no aceptado como
benchmark o naturalidad. La evidencia anterior de HDD/arranque tras reinicio
no valida esta corrección ni WOL. No se atribuyen pruebas remotas al agente.

## Contrato y coste CPU

`answer` es terminal para cualquier objetivo, incluido `weather` cuando ya hay
datos. La continuación P0 retira la respuesta visible del JSON de routing:
`response` debe ser null. La generación conversacional separada usa el muestreo
y presupuesto de contenido efectivos, sin imponer una o dos frases. El protocolo
tiene su propio límite, pero comparte contexto, cuota y deadline con el contenido.
Sessions no vuelve a meteorología/búsqueda heredadas. Automático y la casilla
son permisos, no una obligación de enviar el turno al buscador.

El texto literal del usuario es autoritativo; nunca se sustituye por el resumen
`need` del modelo. Estado privado: solicitud original y actual, correcciones
acotadas, hipótesis revisable y procedencia `explicit`/`inherited`/`resolved`.
Las restricciones intermedias llegan como citas literales con ID de mensajes
propios de SQLite. La respuesta anterior del asistente no las sustituye. Si no
caben en el protocolo se intenta la generación normal; si tampoco caben allí,
se devuelve un error controlado, sin recortarlas silenciosamente.

Se separan spans de lugar/tiempo, sin tabla especial Leuven/Lovaina. Ediciones
que sólo contienen argumentos y conectores gramaticales no requieren inferencia;
el resto conserva planificación portable. Selección estructurada de #40 sigue
sin inferencia. Los argumentos mal formados se rechazan antes de reconciliar.
Ciudad/fecha explícitas prevalecen sobre contexto y propuestas equivocadas;
si sólo cambia ciudad, se conserva la restricción temporal.

El resultado debe corresponder también a identidad/alias y calificadores
geográficos validados, no sólo repetir los argumentos. Se comprueba día local.
Evidencia reutilizable: misma identidad/día y como máximo 600 s desde consulta
real, nunca renovados por reutilizar. Se guarda por conversación/propietario;
tarea expira en 30 min/cuatro turnos. Permisos se verifican antes de ejecutar
incluso con caché; cuotas, SSRF, TLS y cancelación no se relajan.

El plan distingue entrega `data` (previsión/corrección) de `compose` (consejo),
sin reemplazar la solicitud literal. Esa clasificación sigue siendo falible;
se evalúa en el corpus, no se considera prueba de cumplimiento.
La entrega sólo de datos no se habilita por tener un resultado previo: requiere
una previsión simple completamente reconocida, su edición de argumentos o
una selección validada de esa tarea. **Ciudad/fecha explícitas no bastan** para
autorizar `data`: también pueden formar parte de un consejo o una creación.
Es un límite conservador, no un detector infalible de intención; no añade una
lista de frases sobre ropa o agradecimientos.
Éxito de API no completa automáticamente un consejo. La generación recibe
solicitud actual, contexto mínimo y datos/fuentes acotados; se distinguen datos
e interpretación. Previsiones obsoletas se excluyen de esa inferencia sin borrar
el historial. La [continuación de contexto](coordinator-context-validation.md)
conserva los mensajes propios de la tarea en orden y con sus roles, no un último
asistente incondicional de otro tema. Al omitir un cuerpo obsoleto se conserva
su posición con un metadato explícito, nunca sus cifras como evidencia vigente.
La generación normal conserva streaming progresivo, cancelación y el mensaje
del usuario guardado. No cambia la autorización ni la lectura por voz. Los planes
sin texto y la evaluación mantienen muestreo determinista. Una recuperación
conversacional acotada puede evitar que una clasificación inválida bloquee una
respuesta antes de ejecutar; no elude permisos, opciones pendientes, cuotas,
destinos prohibidos, cancelación ni plazo. No se añaden filtros temáticos ni
respuestas sustitutivas.

No se promete que un plan válido detecte toda necesidad de información: el
corpus real encuentra propuestas `answer` sin datos actuales suficientes y
respuestas con cifras/horas no respaldadas. Son fallos pendientes, no éxitos
por haber producido texto. Un límite de tokens se registra como truncamiento.
Se mantienen plazo de 120 s y límites existentes, no se aumentan timeouts.
Decisiones aún pueden fallar o ser insuficientes: HTTP 200 no acepta calidad.

Para planificación/contexto/revisión, el proveedor local recibe un esquema JSON
del coordinador (`response_format`, no tool calling nativo). El soporte está
comprobado en `tools/server/server-common.cpp:1306` del commit llama.cpp fijado
`8bb3cf0d216a5ae48360179f2931daf284be4d01`: se usa
`response_format={type:"json_object",schema:...}`. En ese parser, `json_schema`
requiere otro envoltorio; un `schema` al nivel equivocado sólo permite JSON libre.
El esquema acota
estructura, herramientas y combinaciones; no demuestra pertinencia ni concede
permisos. Se mantienen validación posterior, controles de red y pruebas con
decisiones formalmente válidas pero semánticamente erróneas. Chat normal no
recibe esa restricción. No hay otra inferencia para «reparar» texto generado.
El esquema elige primero necesidad de información (`request_kind`) y después
herramienta/dominio; `ambiguous` sólo permite
aclarar, y fecha absoluta y día de semana son alternativas excluyentes. El
protocolo compacto está separado del evaluador de fuentes y del contenido.
Estas restricciones evitan combinaciones inválidas, no una clasificación
semánticamente equivocada. [Resultados P0 y comparaciones directas con ambos
GGUF](coordinator-p0-validation.md) reemplazan las conclusiones de la vía breve
histórica. El formato del coordinador contribuye a algunos fallos: no se
atribuyen todos al 1,5B. La aceptación semántica y física sigue pendiente.

## Pruebas

Resultados de esta continuación en [contexto y suficiencia](coordinator-context-validation.md);
la [validación P0](coordinator-p0-validation.md) conserva su revisión y ensayos;
la [validación anterior](current-turn-validation.md) se conserva como histórica.
`tests/fixtures/current-turn-corpus.json` fija antes de evaluar dos conversaciones
reconstruidas/anonimizadas, 14 turnos y rúbrica 0/1/2 (enrutamiento, hechos,
continuidad y controles). No es una exportación literal de historiales privados.
P0 añade cuatro turnos de restricciones literales y petición compuesta en
`tests/fixtures/coordinator-p0-corpus.json`, antes de evaluar ambos GGUF.
Regresiones incluyen decisiones válidas pero equivocadas, ciudad/fecha vieja,
placeholder, `weather/answer`, búsqueda vacía seguida de `answer`, consejo,
caducidad, recarga, entrada real de `stream`, selección y aislamiento.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests -q
git diff --check
```

```bash
bash scripts/validate_linux.sh
```

`scripts/evaluate_current_turn.py --profile PERFIL --output RESULTADO.json`
requiere un llama-server ya cargado en **loopback:8082** con alias del perfil.
No descarga/activa modelos; usa autenticación/estado sintéticos temporales y
herramientas controladas, no previsiones reales. Captura los mensajes sintéticos
efectivamente enviados, tokens, truncamientos, acciones, fallos y tiempos, sin
guardar credenciales ni logs de producción. Recarga SQLite entre cada turno.
No sustituye el ensayo sobre el despliegue real. Los mocks no aceptan calidad.

## Actualizar en el i7

Usar shell interactiva y detener antes cualquier unidad que recree Compose.
No bootstrap, no `down -v`, no cambiar origen, CA, secretos, modelo ni voz.

```bash
set -euo pipefail
mapfile -t IDS < <(sudo docker ps -aq --filter label=com.docker.compose.service=jarvis-web)
test "${#IDS[@]}" -eq 1
WEB=${IDS[0]}
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
WORKDIR=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
FILES=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}')
IFS=, read -r -a COMPOSE_FILES <<< "$FILES"
STATE=$(sudo docker inspect "$WEB" --format '{{range .Mounts}}{{if eq .Destination "/state"}}{{.Source}}{{end}}{{end}}')
test "$STATE" = /srv/data/jarvis/state/web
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
BACKUP="/srv/data/jarvis/backups/current-turn-$(date -u +%Y%m%dT%H%M%SZ)"
dc stop jarvis-web jarvis-tools llama-runtime searxng
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
if test -f .env.local; then sudo cp -a .env.local "$BACKUP/env.local"; fi
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
printf '%s\n' "${COMPOSE_FILES[@]}" | sudo tee "$BACKUP/compose-files" >/dev/null
printf '%s\n' "$PROJECT" | sudo tee "$BACKUP/project" >/dev/null
read -r -p 'SHA completo publicado y revisado de #42: ' EXPECTED_SHA
[[ "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]]
git fetch origin codex/current-turn-coordination
git cat-file -e "${EXPECTED_SHA}^{commit}"
git merge-base --is-ancestor "$EXPECTED_SHA" origin/codex/current-turn-coordination
git switch --detach "$EXPECTED_SHA"
test "$(git rev-parse HEAD)" = "$EXPECTED_SHA"
git rev-parse HEAD
git merge-base --is-ancestor 4ae91f0128db14db22a61c8f6674ad6ab3faf622 HEAD
dc config --quiet
dc build jarvis-web jarvis-tools llama-runtime
dc up -d --no-build --pull never --force-recreate jarvis-web jarvis-tools llama-runtime searxng
dc ps
curl -fsS http://127.0.0.1:8080/health
READY=0
for n in $(seq 1 60); do
  if curl --max-time 5 -fsS http://127.0.0.1:8080/ready; then READY=1; break; fi
  sleep 5
done
test "$READY" -eq 1
```

Si servicios, bind o env son distintos, parar y revisar el despliegue real, no
imponer defaults. Actualizar web y tools juntos: la evidencia añade identidad.

## Ensayo físico pendiente

Entrar en el origen actual. Resolución adaptativa habilitada por administrador;
navegación según preferencias/permisos. Repetir ambas conversaciones del corpus
con cada GGUF en conversaciones nuevas, escritorio y móvil. Puntuar todos los
turnos, incluidos fallos, con la rúbrica fijada; comparar con #40 en la misma
configuración, tres repeticiones frío/caliente. Registrar argumentos/procedencia,
entidad/día, fuentes realmente obtenidas, calidad humana, pasos/consultas/
inferencias, tokens y truncamientos. No aceptar sólo por las simulaciones.

Comprobar Leuven ≠ Bruselas, mañana conservada, consejo sin datos horarios
inventados, agradecimiento sin herramientas, creación/clarificación sin búsqueda
forzada ni ruta heredada, opciones tras recarga y segunda cuenta sin acceso.
Cancelar y hacer otra consulta. Escuchar modelos/herramientas, texto intacto si
falla voz; reiniciar y comprobar cuentas, historial, preferencias y overlays.

Separar latencia de herramienta, inferencias por fase, TTFT runtime, primer
contenido de stream, tiempo total y TTS/inicio audible. La etiqueta inicial de
respuesta no es el primer token del GGUF.
El tiempo del script de corpus es del coordinador en proceso, no `/api/chat`
completo. Para una sonda HTTP autenticada del streaming real, desde el equipo
confiado, usar la cuenta propia y el origen actual (no desactivar TLS):

```bash
python3 scripts/probe_conversation.py --base https://jarvis.home --user NOMBRE
# La contraseña se pide interactivamente. Crea una conversación sintética.
```

Esa sonda envía una pregunta fija RAM/SSD, no sustituye las dos conversaciones
del corpus ni mide TTFT puro. Si el despliegue aún usa HTTP, conservar su origen
actual y tener presente el transporte sin cifrar. No imprimir cookies/contraseñas.
La medición completa de `/api/chat`, y no sólo del streaming, sigue pendiente.
En otra shell con `dc` configurado, para muestras de recursos:

```bash
for n in $(seq 1 60); do
  date -u +%FT%TZ
  sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' $(dc ps -q)
  sleep 1
done
```

Muestras puntuales, no picos ni p95. Compatibilidad/rendimiento del i7 no se
deducen del i9/WSL, de flags CPU ni de esta entrega de código.

## Restaurar

Misma shell/backup. Conservar escrituras posteriores, no fusionarlas ni borrarlas
automáticamente; no estarán en el estado activo restaurado. Overlays/env/CA no
cambian al actualizar. Si el operador los cambió, respaldarlos y restaurar
explícitamente la copia revisada. No hay cambio destructivo de esquema.

```bash
dc stop jarvis-web jarvis-tools llama-runtime searxng
test "$(realpath /srv/data/jarvis/state)" = /srv/data/jarvis/state
sudo test -d "$BACKUP/state"
sudo mv -- /srv/data/jarvis/state "/srv/data/jarvis/state-after-current-turn-$(date -u +%Y%m%dT%H%M%SZ)"
sudo cp -a -- "$BACKUP/state" /srv/data/jarvis/state
git switch --detach "$OLD_SHA"
dc config --quiet
dc build jarvis-web jarvis-tools llama-runtime
dc up -d --no-build --pull never --force-recreate jarvis-web jarvis-tools llama-runtime searxng
dc ps
curl -fsS http://127.0.0.1:8080/health
```

Fuera de la shell, recuperar previous-sha/project/compose-files del backup antes
de actuar, no adivinar rutas ni perder el comando real de arranque del operador.
