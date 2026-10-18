# Iteración posterior a #47

Base exacta: `063c921ec89b362d45beea87683a1b539dc994a8`. Tres entregas
encadenadas, en borrador: idiomas personales, sesión de voz y biblioteca.
No se modifica #47 ni se despliega remotamente.

## Evidencia y límites

El usuario confirma que construyó y desplegó #47 con Docker en el i7,
comprobó hashes en host/contenedores, disponibilidad del 4B mediante
`/health` y `/ready`, artefactos Whisper base y funcionamiento de HTTPS.
No constituye aceptación de precisión STT, naturalidad, latencia ni
conversación continua. El agente no ha ejecutado estas comprobaciones allí.
Se conservan los incidentes documentados de aborto HTTP Windows y salida
`-9` de Whisper small; no se atribuye una causa no demostrada.

## Diseño y compromisos

* Idiomas: dos preferencias independientes por propietario, con defaults
  españoles y migración aditiva. La localización de interfaz nunca traduce
  contenido histórico. La generación recibe una preferencia, no una
  reescritura posterior de la salida. Una instrucción explícita prevalece.
  TTS y STT son independientes del GGUF; las voces se instalan explícitamente.
* Voz: semidúplex. VAD local en el navegador con modelo fijado; micrófono
  suspendido durante STT, generación y reproducción. El chat y su idempotencia
  siguen siendo la única ruta de inserción. Los límites no autorizan enviar
  automáticamente audio recortado. Salir, pausar o pasar a segundo plano
  invalida resultados tardíos. No se promete escucha con pantalla bloqueada.
* Biblioteca: servicio gestor separado, sin privilegios ni socket Docker,
  único escritor del catálogo y artefactos; runtime de solo lectura y sin
  internet. Descarga no implica activación. Operaciones persistentes,
  publicación atómica y activación con disponibilidad confirmada/rollback.
  Compatibilidad de arquitectura/plantilla no equivale a rendimiento probado
  en Ivy Bridge. Espacio estimado y RAM medida se presentan por separado.

El i7 (4 núcleos/8 hilos, 16 GiB, AVX sin AVX2/FMA) exige concurrencia
limitada, modelos pequeños y mediciones separadas de VAD/STT/LLM/TTS.
No se aumentan universalmente los plazos para ocultar latencia.

## Actualización física: descubrir primero

En el i7, desde el checkout utilizado para el despliegue, sin bootstrap ni
regenerar secretos/certificados:

```bash
docker ps --format 'table {{.ID}}\t{{.Names}}\t{{.Image}}'
# Sustituir únicamente por el contenedor web real mostrado arriba:
WEB=nombre-real-del-contenedor-web
docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}'
docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}'
docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}'
# Construir un array, sin eval, desde esas mismas etiquetas:
WORK=$(docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
PROJECT=$(docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
mapfile -t FILES < <(docker inspect "$WEB" --format '{{json .Config.Labels}}' |
  python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["com.docker.compose.project.config_files"].split(",")))')
test -n "$WORK" && test -n "$PROJECT" && test "${#FILES[@]}" -gt 0 || exit 1
cd "$WORK" || exit 1
DC=(docker compose --project-name "$PROJECT")
for file in "${FILES[@]}"; do
  test -f "$file" || { printf 'Falta el overlay: %s\n' "$file"; exit 1; }
  DC+=(-f "$file")
done
printf '%s\n' "${FILES[@]}"
"${DC[@]}" config --quiet
```

Guardar esas salidas, SHA anterior, `docker inspect` e imágenes utilizadas.
Construir el comando Compose con **todos los archivos reales en su orden**;
no contar overlays ni sustituirlos por una lista supuesta. Revisar el resultado
de `docker compose ... config` antes de arrancar: imagen de reconocimiento,
LAN/HTTPS, red interna, montajes, Piper/Whisper y certificados deben seguir
presentes. Respaldar SQLite con el procedimiento de `docs/multiuser-auth.md`
antes de migrar. Los pasos específicos y resultados se añaden por entrega.

Restauración: detener los servicios de esta iteración, volver al SHA e imágenes
registrados y a la lista Compose guardada. Restaurar el respaldo solo si fuese
necesario, con web detenido; no mezclar una base antigua con escrituras nuevas.
Nunca eliminar volúmenes, cuentas, historial, modelos o la CA como parte de
una actualización/restauración.
