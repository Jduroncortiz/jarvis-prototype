# Aclaraciones sin bucles

Corrección posterior de plazos, desde47ad611: [deadline de petición/tarea,
investigación HTTP Windows y prueba física](task-deadline-correction.md).
Las mediciones GGUF de este documento son históricas, no validan ese arreglo.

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
- **Resultados del código nuevo:** las comprobaciones siguientes son locales.
  No hay acceso remoto del agente al i7 ni aceptación física nueva.

Limitaciones explícitas: la identidad semántica del dato es una propuesta del
planificador, no un juez universal. Si cambia tanto el identificador como el
texto de una pregunta equivalente, pueden escapar al cotejo; las cuotas siguen
acotándolo. Las tareas antiguas sin `field` se manejan conservadoramente, sin
inventar equivalencia ni gastos históricos. Un usuario puede necesitar iniciar
otra tarea al agotar el presupuesto. No se prometen respuestas universales ni
se declaran resueltos los fallos semánticos históricos de #42.

## Comprobaciones automatizadas

[Resumen estructurado](clarification-progress-evidence/checks.json).

Código de producción final: `36b3512e05813b4c3047eaaf7d5702aa017aa56e`.
El commit `18d62747080f64f9640fedbae52039684cb8458e` cambia sólo el arnés de
evidencia, no el código de producción. La publicación posterior añade documentación
y elimina una línea vacía final de una prueba, sin cambios funcionales.

- Ubuntu 24.04 WSL/Python 3.12: **329 ejecutadas, 322 correctas, 7 omitidas**,
  187,631 s. Omisiones: CLI Compose ausente en WSL; no equivalen a pruebas Docker.
- Windows/Python 3.13: **329 ejecutadas, 328 correctas, 1 error**, 242,390 s.
  `test_owner_saved_response_csrf_origin_and_no_text_mutation` recibió
  `ConnectionAbortedError: WinError 10053` durante el rechazo de Origin.
  Después pasó 4/4 repeticiones aisladas (6,840 s). No se declara suite verde.
  Intentos anteriores registraron el mismo tipo de aborto en pruebas de
  servicios/migración: esos dos casos pasaron 8/8 repeticiones (11,164 s).
  La causa del aborto Windows no queda establecida; no se altera la validación
  de origen ni se leen cuerpos no autorizados para evitarlo.
- 51 regresiones focalizadas correctas (52,266 s); tras el último ajuste de
  presupuesto, las 17 nuevas regresiones correctas (24,808 s). La suite Linux
  final incluye todas. Se conservan límites de red y la aserción de 0,8 s del
  lector lento; no se aumenta ninguna tolerancia para obtener verde.
- Ambos conjuntos Compose: `config --quiet` correcto. Daemon Docker ausente:
  build, arranque, healthchecks y chat de las imágenes **pendientes**.
- Playwright/Edge: 1280×900 y 390×844, aclaración → parada → reintento sin
  inferencia, recarga, nueva tarea con historial intacto, sin errores JS ni
  desbordamiento. Regresión de chat/voz también correcta en ambos tamaños.
  Proveedor y audio sintéticos; no es Piper ni GGUF en el navegador.
  [Escritorio](clarification-progress-evidence/desktop.png) y
  [móvil](clarification-progress-evidence/mobile.png).
- `git diff --check` correcto. No cambia ningún overlay, dependencia, peso,
  plantilla, muestreo de producción, autenticación ni control de red.

Tras reanudar la publicación: 17 regresiones correctas (10,094 s), ambos
Compose revalidados y diff completo contra la base sin errores de formato.
El código de producción coincide con el ya ensayado; no se repiten ni se
reetiquetan las mediciones GGUF anteriores. Docker continúa sin daemon.

La reproducción del mismo arnés anterior sobre el núcleo `3c5d9b0` conserva
[tres IDs iguales y llamadas 1/1/0](clarification-progress-evidence/controlled-after.json),
frente a tres IDs distintos y 1/1/1 de la base. La segunda propuesta repetida
se detiene; la tercera no llega al modelo. El mismo input incompleto de
240 caracteres ahora falla con `clarification_incomplete`. En ese JSON `chars`
es la longitud de la respuesta visible del coordinador, no de la pregunta
rechazada. Es reproducción controlada, no reducción medida de los 60–67 s físicos.

## GGUF reales locales

Ambos ensayos usan el arnés `18d6274`, i9-12900H (no i7), Windows → Ubuntu WSL,
llama.cpp `8bb3cf0d216a5ae48360179f2931daf284be4d01`, binario SHA-256
`b38861840476e1985f32faee45790e6ad393f9f761d78aca57d97ce1009ede64`.
Artefactos ya presentes verificados por tamaño/SHA antes de cargar; una sola
carga, CPU/cuatro hilos, contexto 2048, un slot, sin GPU ni caché RAM. Los hashes
y revisiones GGUF son los de `config/model-profiles.json`, sin modificaciones.
Temperatura0, semilla42, top_p1, top_k40, min_p0; contenido manual192 tokens,
protocolo separado hasta192 y plazo total120 s. 4B: reasoning desactivado,
formato deepseek, `enable_thinking:false`. No se ejecutan suites durante la
inferencia medida. Son muestras únicas, no benchmark ni p95.

Corpus/rúbrica fijados en el arnés antes de evaluar: receta con selección
estructurada de comensales sembrada → «dos» → dieta → cambio a poema; cuento
para siete años sin animales → abreviar → agradecer. Seis turnos por perfil,
SQLite recargado entre turnos. No son exportaciones privadas. Los informes
conservan entrada efectiva sintética, salida, propuestas, tokens, truncamientos,
plazos, llamadas y tiempo por fase. Un timeout sin usage final tiene tokens
desconocidos, **no cero ni 192 deducidos**.

**4B:** cuatro timeouts a 120,167/120,2089/120,2074/120,2128 s. En los cuatro
casos se elige `answer` y se llega a generación, sin herramientas, consultas ni
repetición de la aclaración de comensales. Los dos terceros turnos se detienen
por presupuesto acumulado con cero llamadas, en 0,1983/0,2216 s: ni el cambio
a poema ni el agradecimiento reciben contenido generado. Eso no satisface su
intención; la salida es una limitación explícita, no una solución forzada.
Protocolos: contexto845/80 tokens, 87,9835 s; contexto854/81, 96,0504 s;
plan605/71, 69,2762 s; contexto692/79, 76,7720 s (entrada/salida reales).
La generación consume el tiempo restante y conserva parciales. Ningún
`length` observado en esos cuatro casos: no se reclasifican como truncamientos
por192 tokens. Hipótesis equivocadas `read`/`clock` siguen apareciendo aunque
la decisión terminal `answer` no ejecuta esas herramientas. El primer cuento
incluye peces pese a «sin animales»: incumplimiento semántico, no codificación.
Calidad, continuidad y rendimiento **no aceptados** por estos resultados.

**1,5B:** seis decisiones terminales `answer`, doce inferencias (dos por turno),
sin herramientas ni consultas. No vuelve a preguntar comensales. Tres salidas
`length192`, sin timeout; no se presentan como completas. El poema y el
agradecimiento responden al turno actual, pero el planificador clasifica el
cambio de receta a poema como `continue`: no reinicia la identidad de tarea.
Es un fallo de continuidad pendiente, no se oculta porque el poema sea pertinente.
El cuento repite un párrafo y omite la tilde de «tocó»; el abreviado deja una
resolución narrativa pobre. No se atribuye a UTF-8 ni se repara la salida.

| Perfil/turno | Tiempo completo del arnés | Protocolo entrada/salida | Contenido entrada/salida | Finalización |
| --- | --- | --- | --- | --- |
| 1,5B receta1 | 62,2302 s | 881/70 | 231/192 | length |
| 1,5B receta2 | 76,2535 s | 897/69 | 455/192 | length |
| 1,5B poema | 76,0578 s | 927/68 | 682/128 | stop, cambio de tarea mal clasificado |
| 1,5B cuento | 55,0329 s | 651/59 | 221/192 | length |
| 1,5B abreviar | 60,3409 s | 733/50 | 439/151 | stop, calidad pendiente |
| 1,5B agradecer | 51,7156 s | 746/67 | 613/23 | stop, agradece sin herramientas |

El arnés mide el coordinador en proceso, incluyendo persistencia; **no** es
latencia HTTP completa de `/api/chat`. Los informes separan además tiempo de
protocolo y generación, y TTFT del runtime cuando llega texto. Ni `stop`, ni
JSON válido, ni ausencia de bucles aceptan calidad. En el 4B no se evalúan poema
y agradecimiento generados porque no se generaron; la parada no es una negativa.

Informes íntegros sintéticos: [1,5B](clarification-progress-evidence/real-15b.json)
y [4B](clarification-progress-evidence/real-4b.json), misma revisión `18d6274`.
Humor y las repeticiones equivalentes forzadas están cubiertos por regresiones
controladas; este corpus GGUF no es la reproducción privada del incidente físico.
Muestras puntuales `/proc/PID/status` durante cada ensayo: RSS 3052840 KiB
(4B) y 1307816 KiB (1,5B). No son consumo total del despliegue, percentiles ni
medidas del i7. Ambos procesos de prueba se detuvieron al terminar.

**Aceptaciones separadas:** control de progreso con proveedores controlados
verificado; ambos GGUF ensayados con los fallos anteriores; bloqueo conversacional
físico, calidad/continuidad/suficiencia/rendimiento y despliegue Docker/i7 siguen
pendientes de sus propias comprobaciones. El PR permanece en borrador.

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
Si el despliegue usa otro env-file, proyecto o servicios, parar y adaptar la
función `dc` al inventario real; no imponer los defaults de una instalación nueva.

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
