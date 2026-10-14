# Identidades geográficas, aclaraciones y español

Corrección separada de #39, basada en `e3756b621253d3ecb11824b3d2322018de3e7f23`.
Rama: `codex/geographic-clarifications`. No integra, cierra ni modifica los PR anteriores.
Mantiene cuentas, historial, GGUF, locks CPU, Piper, secretos y overlays LAN/HTTPS.

## Evidencia aportada por el usuario

Piper se escucha correctamente en el i7. Esto no acepta naturalidad, rendimiento
ni concurrencia con inferencia. La pregunta «Qué tiempó hará mañana en Leuven,
Bélgica?» ofrecía Lovaina, Wilsele y Leuvenstraat. «Lovaina, Bélgica» falló.

Turno físico `28bc565f-86c7-476d-a948-c501dd104389`: fase `context`, 0 pasos,
0 consultas, 1 inferencia; 1362 tokens de entrada, 85 de salida, sin truncamiento;
88,7986 s de inferencia y 88,9774 s totales; `invalid_decision`.
Voz del mismo turno: `tts=2608.497 ms`, `audio_start_ms=2900`. Son muestras
puntuales del usuario, no ejecuciones del agente, benchmark ni p95.

## Criterios y límites

- Identidad GeoNames, país, coordenadas validadas, zona IANA y tipo de lugar.
  Se excluyen carreteras, edificios y lugares históricos; PPLX se distingue como
  localidad subordinada. No se elige por orden, población o capitalidad.
- Coincidencia exacta por nombre o alias contrastado español/inglés de la MISMA
  identidad, país, coordenadas y tipo. Una coincidencia única resuelve; varias
  exactas o sólo aproximadas requieren aclaración. No hay una tabla Leuven/Lovaina.
- País/región se contrasta con etiquetas y código del proveedor, también en
  inglés cuando hace falta. La búsqueda recibe el calificador original. Si el
  proveedor no devuelve un alias comprobable, se aclara; no se inventan alias.
- Open-Meteo clasifica Leuvenstraat como PPL, no como calle. Su sufijo no prueba
  el tipo; es aproximado frente a Leuven. Lovaina/Leuven comparten `2792482`.
  Referencias: [API de geocodificación](https://open-meteo.com/en/docs/geocoding-api),
  [tipos GeoNames](https://www.geonames.org/export/codes.html).
- Aclaración privada persistida en la conversación: tarea UUID, opciones UUID
  estables y acciones validadas. La autorización se resuelve por propietario y
  conversación antes de seleccionar. El cliente sólo manda `task_id/option_id`;
  no coordenadas, acciones, ID GeoNames ni destinos. El modelo tampoco puede
  proponer `place_id`. Tools consulta la identidad seleccionada en un endpoint
  fijo de Open-Meteo, con los mismos controles de red, cuota y plazo.
- Texto inequívoco contra nombres/alias/calificadores ofrecidos o botón: vía
  común de opciones estructuradas antes del modelo, sin inferencia de contexto.
  No son reglas por frase. Las opciones pueden llevar una acción de cualquier
  herramienta del catálogo; se vuelve a validar intención, argumentos y permiso.
  Para meteorología, la identidad procede del servidor. Selección antigua sin
  ID: texto inequívoco usa geocodificación nueva, sin inventar identidad ni llamar
  al modelo. Un botón antiguo sin identidad no se convierte en permiso.
- Se conservan necesidad y restricciones. Con zona conocida, la fecha relativa
  se fija al día local de creación de la aclaración, incluso cruzando medianoche.
  Cambiar de tarea invalida las opciones; caducan a los 30 minutos o cuatro turnos.
  Los fallos de decisión conservan opciones; éxito consume la aclaración. Una
  selección caducada/manipulada se rechaza antes de SSE y sin crear medio turno.
- Diagnóstico privado: `phase` y motivos `json_invalid`, `schema_invalid`,
  `relation_invalid`, `need_invalid`, `goal_invalid`, `tool_incompatible`,
  `arguments_invalid`, `clarification_invalid`, `unauthorized_destination`,
  `truncation`, `context`, `budget`, `timeout`, `capability_unavailable`.
  Otras validaciones: `provider_error`, `unsupported_quote`,
  `unattributed_inference_citation`, `json_duplicate_key`, `json_non_finite`,
  `document_complexity`, `document_size_or_type`.
  No se persiste la salida bruta ni razonamientos. Los logs HTTP no contienen
  consultas, respuestas, cookies o tokens. Un turno finalizado con error sigue
  siendo «No completado» / «Resolución incompleta», no éxito.
- El contexto inferido envía únicamente necesidad, hipótesis, argumentos con
  restricciones, etiquetas pendientes y argumentos/disponibilidad de capacidades.
  Omite otros protocolos, resultados, historial, IDs y permisos como autoridad.
  Sigue bajo el mismo presupuesto y cancelación. Un modelo puede decidir mal.
- Textos estáticos revisados en todas las páginas y respuestas deterministas.
  NFC en mensajes, resúmenes, tareas, fuentes, JSON/SSE y DOM; UTF-8 y SQLite.
  Las contraseñas/tokens no se normalizan ni alteran. La comparación sin tildes
  nunca se reutiliza para mostrar o hablar. TTS conserva ñ, cifras, unidades y
  negaciones. No existe un corrector indiscriminado de respuestas del modelo:
  se indica español correcto en su contrato, sin garantizar ortografía universal.
- Audio tiene su propio estado: preparar, leer, pausar, terminar y fallar no
  sustituyen el aviso/progreso/error del chat. El texto permanece disponible.

## Validación del agente

Regresiones: nombres/alias exactos frente a aproximados/subordinados/carreteras,
identidad conflictiva y países homónimos; texto/botón sin inferencias; recarga,
replay idempotente, fecha, opciones obsoletas/manipuladas, dos propietarios y
administrador sin acceso ajeno; decisiones inválidas recuperables en ambos
perfiles simulados; NFC compuesto/descompuesto y SSE partido dentro de ñ.

4B REAL: WSL Ubuntu 24.04/Python 3.12.3, **i9-12900H local, no i7**; llama.cpp
`8bb3cf0d216a5ae48360179f2931daf284be4d01`, CPU/4 hilos/contexto 2048/mode direct.
GGUF `79e28ecacf84e75b6056cf4059636d435aa9eb67795780f7b7dbc7d32a962741`,
2707513696 bytes, revisión fijada en model-profiles.json; descarga explícita y
verificada. No inferencia externa. Dos reconstrucciones controladas con protocolo
#39 reprodujeron `invalid_decision`; la última identificó `schema_invalid`.
No son una reproducción byte a byte del prompt físico ni una medida del i7.

| Muestra local final | Entrada / salida | Inferencia / total s | Resultado |
| --- | --- | --- | --- |
| Protocolo #39 | 1378 / 80 | 54,8072 / 54,8127 | Esquema inválido, 0 pasos/consultas |
| Contexto reducido | 589 / 82 | 28,9186 / 28,9227 | Pidió aclaración; no resolvió por sí solo |
| Selección validada + API real | Sin inferencia | Herramienta 0,5147 | Lovaina, 2026-10-15 |

Primera reconstrucción: 1379/98 tokens, 57,1817 s; contexto intermedio 588/66,
27,8155 s, herramienta incompatible. Se conservan ambos resultados, no sólo el
favorable. La vía correcta para una opción ofrecida NO es el contexto reducido:
es la selección determinista, con cero llamadas de contexto. Mediciones puntuales,
sin p95, calidad universal ni mejora garantizada de rendimiento.

Consultas externas reales: geocodificación español/inglés, get por identidad y
previsión de Open-Meteo. No nuevas consultas SearXNG. Piper REAL generó las cuatro
[muestras](voice-samples/clarifications/README.md) con voz/ruedas fijadas, localmente.
No se acepta su pronunciación/naturalidad por haber generado WAV. Regresiones de
Piper/permisos/cancelación usan además un hijo controlado; el navegador usa PCM
de prueba, no audio Piper real. Ambos perfiles se prueban con adaptadores
controlados; el GGUF 1.5B real y ambos GGUF/Piper actualizados en i7 quedan pendientes.

Playwright Edge: escritorio 1280×900 y móvil 390×844, texto/botón tras recarga,
error concreto recuperable, chat/audio simultáneos, sin errores JS ni desbordamiento.
Compose fake y CPU+LAN+HTTPS+voice configurables. Daemon Docker no disponible en
esta máquina: **build, arranque, healthcheck y pruebas Docker/i7 pendientes**.
Resultados completos de suite/Compose/diff y SHA se publican en el PR.

Comprobaciones finales del árbol publicado:

- Windows/Python 3.13: `PYTHONPATH=src;tests python -m unittest discover -s tests -q`,
  243 pruebas, OK, 139,308 s.
- WSL/Ubuntu 24.04: `bash scripts/validate_linux.sh`, 243 pruebas, OK, 136,855 s;
  7 omitidas por dependencias/CLI Docker no disponibles en ese entorno.
- Playwright: clarifications, adaptive, voice, idempotency y chat_navigation,
  cada uno a 1280×900 y 390×844, OK. Capturas locales en `.validation/`.
- Ambos comandos Compose de abajo y `git diff --check`: salida correcta.
- Una corrida Windows de 243 pruebas falló con WinError 10053 al rechazar Origin
  en voz. Repetición aislada y completas posteriores OK; causa no aislada.
  Una corrida chat_navigation agotó la espera de un fragmento antes de recarga;
  repetición limpia pasó ambos tamaños. No se relajaron Origin, timeouts ni
  aserciones; se añadió diagnóstico sintético de estados en caso de fallo.

```bash
docker compose -f docker-compose.yml -f docker-compose.tools.yml -f docker-compose.search.yml -f docker-compose.voice.yml config --quiet
JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml -f docker-compose.tools.yml -f docker-compose.search.yml -f docker-compose.home-reset.yml -f docker-compose.home.yml -f docker-compose.https.yml -f docker-compose.voice.yml config --quiet
git diff --check
```

[Evidencia estructurada del protocolo real](clarification-protocol-evidence.json):
sólo perfiles, métricas, identidades públicas y códigos, no salida bruta del modelo.
`scripts/probe_clarification_protocol.py` permite repetir la comparación con un
runtime de prueba ya instalado/verificado en loopback 8082 y alias coincidente,
desde un checkout que contenga #39. Es una prueba explícita de operador, no un
endpoint de Jarvis: no activar una segunda carga ni publicar 8082 en el i7.
No descarga artefactos ni activa modelos. No usarlo como benchmark.

## Actualización exacta en el i7 (operador)

No recrear cuentas, inicializar estado, cambiar modelo/voz ni borrar volúmenes.
Mantener el origen actual y la CA existente; HTTP LAN transmite credenciales y
sesiones sin cifrar. No usar `-k` ni abrir el runtime. Ejecutar desde una shell
interactiva del operador, comprobando el SHA del PR antes de construir:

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
git remote get-url origin   # Confirmar Jduroncortiz/jarvis-prototype.
findmnt /srv/data
ENV_ARGS=(); if test -f .env.local; then ENV_ARGS=(--env-file .env.local); fi
dc() {
  local opts=(); for f in "${COMPOSE_FILES[@]}"; do opts+=(-f "$f"); done
  sudo env JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose --project-name "$PROJECT" "${ENV_ARGS[@]}" "${opts[@]}" "$@"
}
dc config --quiet
dc config --services | grep -qx jarvis-tools
dc config --services | grep -qx llama-runtime
OLD_SHA=$(git rev-parse HEAD)
BACKUP="/srv/data/jarvis/backups/clarifications-$(date -u +%Y%m%dT%H%M%SZ)"
# Detener antes una unidad que recree Compose, si existe; guardar su configuración.
dc stop jarvis-web jarvis-tools llama-runtime searxng
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
if test -f .env.local; then sudo cp -a .env.local "$BACKUP/env.local"; fi
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
printf '%s\n' "${COMPOSE_FILES[@]}" | sudo tee "$BACKUP/compose-files" >/dev/null
printf '%s\n' "$PROJECT" | sudo tee "$BACKUP/project" >/dev/null
git fetch origin codex/geographic-clarifications
git switch --detach origin/codex/geographic-clarifications
git rev-parse HEAD    # Comparar con el SHA publicado; parar si no coincide.
dc config --quiet
dc build jarvis-web jarvis-tools llama-runtime
dc up -d --force-recreate jarvis-web jarvis-tools
dc up -d llama-runtime searxng
dc ps
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/ready
```

El bloque lee los overlays REALES, incluidos voz y HTTPS; no sustituye puertos,
secrets, CA ni RequiresMountsFor. Jarvis sigue sin privilegios/socket Docker.
No se añade otro motor de voz ni se descarga nada durante una petición.

## Aceptación física pendiente

1. Con ambos modelos, conversación nueva: pregunta exacta de Leuven/Bélgica;
   debe obtener previsión para mañana local, sin ambigüedad Wilsele/Leuvenstraat.
2. Consulta ambigua, por ejemplo «Qué tiempo hará mañana en Santiago?»;
   recargar y seleccionar una identidad por botón; repetir por texto usando su
   etiqueta exacta. Diagnóstico: cero inferencias de contexto y de selección,
   una acción meteorológica y conservación de restricciones. Elegir un país
   sin ciudad si varias opciones lo comparten debe volver a aclarar.
3. Cambiar de tema: botones anteriores deshabilitados; selección manipulada,
   otra conversación o cuenta, sin acceso/acción. Repetir cancelación y red caída;
   conservar opciones cuando falla decisión/consulta, sin eludir cuotas/plazo.
4. Revisar fecha explícita y paso de medianoche. Simular JSON/esquema/relación
   inválidos con los fixtures locales; no afirmar que un GGUF real emitirá
   siempre el mismo fallo. El diagnóstico privado debe conservar fase/motivo.
5. Voz: escuchar muestras y respuestas guardadas de modelos/herramientas,
   «Mañana hará frío», «El año próximo», «mínima de siete grados» y la negación
   «No se ha confirmado lluvia». Año nunca debe convertirse en ano. Chat debe
   seguir mostrando su error/progreso mientras la voz se prepara/lee/termina.
6. Medir tres repeticiones frío/caliente, modelos, pasos/consultas/inferencias,
   tokens/truncamientos, herramienta y chat completo por separado; TTS y comienzo
   audible por separado. `docker stats --no-stream` es muestra puntual, no pico:

```bash
for n in $(seq 1 60); do
  date -u +%FT%TZ
  sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' $(dc ps -q)
  sleep 1
done
```

Reinicio: cuentas, preferencias, tareas vigentes, historial, voz y publicación
previa conservados. Montaje HDD/arranque primera entrega ya aportados por el
usuario; esta corrección tras reinicio y WOL no están validados por eso.

## Restauración

En la misma shell, conservar primero lo escrito después de actualizar. No
fusionar automáticamente historiales, no `down -v` ni eliminar datos:

```bash
dc stop jarvis-web jarvis-tools llama-runtime searxng
test "$(realpath /srv/data/jarvis/state)" = /srv/data/jarvis/state
sudo test -d "$BACKUP/state"
sudo mv -- /srv/data/jarvis/state "/srv/data/jarvis/state-after-clarifications-$(date -u +%Y%m%dT%H%M%SZ)"
sudo cp -a -- "$BACKUP/state" /srv/data/jarvis/state
sudo cp -a -- "$BACKUP/overlays/." "$HOME/.config/jarvis/"
if sudo test -f "$BACKUP/env.local"; then sudo cp -a "$BACKUP/env.local" "$WORKDIR/.env.local"; fi
git switch --detach "$OLD_SHA"
dc config --quiet
dc build jarvis-web jarvis-tools llama-runtime
dc up -d --force-recreate jarvis-web jarvis-tools
dc up -d llama-runtime searxng
dc ps
curl -fsS http://127.0.0.1:8080/health
```

No cambio de esquema ni migración destructiva. Si cambió el comando de arranque
del operador, restaurarlo desde su respaldo. Fuera de esta shell, recuperar
previous-sha/project/compose-files del backup antes de operar; no inventar rutas.
