# Coordinacion adaptativa: entrega y aceptacion pendiente

Base #36 aff5795f781af8198992c140f996dd8293560046.
Nucleo: #37, codex/adaptive-tool-core, f40696ad90d64f7fee8e7b18c60fc972052d2642.
Integracion: codex/adaptive-tool-integration, PR/SHA final publicados en GitHub.
Ambos separados/en borrador. Sin merge ni cierres. Diseno previo: adaptive-design.md.

## Implementado

Catalogo de reloj, Open-Meteo, SearXNG, lector y Wikipedia. Protocolos JSON
por ModelProvider.generate, mismos dos perfiles CPU, sin tool calling nativo.
Propuestas de modelo no son permisos: validador de herramienta/intencion,
argumentos, capacidades activadas y navegacion efectiva por propietario.
URL propuesta solo si la solicito el usuario o aparece en resultados publicos
validados de este ciclo; lector conserva SSRF/DNS pinning/TLS/redirecciones.
Ningun endpoint interno, comando, credencial o instancia publica configurable.
Bing/DuckDuckGo se eligen por enum fijo en el broker privado; sin eludir CAPTCHA.

Ciclo secuencial con deadline compartido, 3 pasos/3 consultas/3 inferencias
por defecto; administracion permite 1..6 de cada uno. Consultas son ejecuciones
de herramientas de red, no cada paquete HTTP: una busqueda sigue leyendo <=2
paginas; geocodificacion/prevision pueden ser dos llamadas API. Los contadores
de inferencia son intentos presupuestados (un fallo de tokenizacion puede impedir
generar); inference_usage registra respuestas realmente recibidas, usage del
proveedor y truncamiento, nunca estima tokens faltantes. Fake-test es sintetico.
Planificacion/evaluacion <=384 tokens y limite global/proveedor, conteo real;
entrada demasiado grande produce fallo explicito, no elimina restricciones.
Respuesta conversacional usa el presupuesto restante y cuenta otra inferencia.
Cancelacion incluye planificacion y herramientas; slot liberado, timers de modelo
cancelados/unidos. Limpieza/recovery RPC del proveedor conserva plazo acotado
existente <=2 s; medir tambien peticion completa, no solo deadline de calculo.
El adaptador local reutiliza transporte interno con deadline absoluto, DNS
acotado/reaped y sockets registrados ANTES de conectar; llama-runtime es nombre
fijo adicional, no excepcion para el lector publico ni destino editable del modelo.
Esto anade coste de resolucion por subproceso que debe medirse en el i7.

Reloj y previsiones claras siguen sin inferencia. Solicitud no reconocida en
automatico puede obtener plan; requested sin casilla no planifica red. Fechas
de prevision/unidades y eco de argumentos se comprueban fuera del modelo.
Ambiguedad pide aclaracion. Wikipedia nunca sustituye prevision/actualidad.
Paginas se evaluan semanticamente contra solicitud/restricciones y se revisan
si faltan datos, son irrelevantes o hay conflicto. Ni texto leido ni score son
verdad. Actualidad requiere fecha de fuente no futura y <=7 dias; fuentes sin
fecha llevan a revision/limite, no a afirmacion de actualidad verificada.
Reformular, leer otra pagina encontrada, cambiar motor autorizado o aclarar;
acciones equivalentes/contenido duplicado no se repiten indefinidamente.

Respuesta web: citas literales verificadas como substring de texto leido,
atribucion a URL utilizada, inferencias aparte y aspectos no verificados.
La comprobacion literal NO demuestra que la fuente sea verdadera ni detecta
todas las contradicciones. Modelos pequenos pueden elegir mal plan/cita o
rechazar contenido util. No NLU/respuestas correctas universales ni tarifas,
inventario, login/JS implementados. Conflicto detectado sigue visible tras revisar.
Chat sin herramienta se etiqueta como respuesta del modelo sin verificacion
externa; no se presenta como acceso a datos actuales comprobados.

Traza privada en web_runs existente: plan validado, resumen de resultados,
motivos enumerados, finalizacion, contadores/tokens/tiempos. Sin cadenas de
pensamiento ni propuestas rechazadas brutas. UI da progreso breve y guarda
detalle en Diagnostico del turno, tambien tras recarga. Mismos permisos de
historial/streaming/cancelacion. Admin no recibe conversaciones ajenas.
/api/chat conserva auth/CSRF/origen: con adaptativa activada crea conversacion
privada y devuelve navigation.conversation_id para consultar su traza.

Tabla resolution_settings v1 aditiva, transaccional/repetible. No rebootstrap,
reasignacion de historial ni cambios de GGUF/flags/digests/overlays. Configuracion
solo global admin; preferencias/conversacion siguen fijando permiso de red.
La activacion inicial es optativa y desactivada: Modelo global > Resolucion
adaptativa, activar y guardar. No es seleccion de modelo ni otra carga.
Caches HMAC/TTL y cuotas de #36 siguen en tools, no juicios compartidos entre usuarios.

## Actualizacion Ubuntu (operador, no ejecutada por el agente)

Despliegue previo debe incluir tools/search del #36. Si faltan, usar la guia
internet-delivery.md con la rama FINAL codex/adaptive-tool-integration en lugar
de codex/internet-coordination-ui; conservar sus instrucciones de secreto privado
SearXNG, origen, CA y overlays. Si ya estan, bloque siguiente no agrega overlays.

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
test "$STATE" = /srv/data/jarvis/state/web  # Parar si se usa otro estado; no respaldar una ruta imaginada.
cd "$WORKDIR"
test -z "$(git status --porcelain)"
git remote get-url origin  # Confirmar Jduroncortiz/jarvis-prototype.
findmnt /srv/data
ENV_ARGS=(); if test -f .env.local; then ENV_ARGS=(--env-file .env.local); fi
dc() {
  local opts=(); for f in "${COMPOSE_FILES[@]}"; do opts+=(-f "$f"); done
  sudo env JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose --project-name "$PROJECT" "${ENV_ARGS[@]}" "${opts[@]}" "$@"
}
dc config --quiet
dc config --services | grep -qx searxng
OLD_SHA=$(git rev-parse HEAD)
BACKUP="/srv/data/jarvis/backups/adaptive-$(date -u +%Y%m%dT%H%M%SZ)"
# Detener antes una unidad que recree Compose, si existe; conservar su configuracion.
dc stop jarvis-web jarvis-tools llama-runtime searxng
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
if test -f .env.local; then sudo cp -a .env.local "$BACKUP/env.local"; fi
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
printf '%s\n' "${COMPOSE_FILES[@]}" | sudo tee "$BACKUP/compose-files" >/dev/null
printf '%s\n' "$PROJECT" | sudo tee "$BACKUP/project" >/dev/null
git fetch origin codex/adaptive-tool-integration
git switch --detach origin/codex/adaptive-tool-integration
git rev-parse HEAD  # Comparar con SHA publicado en PR antes de continuar.
dc config --quiet
dc build jarvis-web jarvis-tools
dc up -d --force-recreate jarvis-web jarvis-tools searxng
dc up -d llama-runtime
dc ps
curl -fsS http://127.0.0.1:8080/health
```

SearXNG se recrea para releer broker/selector montados. Runtime mantiene imagen/
GGUF fijados; se detuvo por backup consistente. No cambiar puertos, origen ni
transportes. Confiar CA local existente, no -k; HTTP LAN expone sesiones/passwords.
Sin socket Docker o privilegios para Jarvis; sudo es solo del operador de despliegue.
Login admin: Modelo global > Resolucion adaptativa > activar (3/3/3 inicialmente).
Cuenta normal: Mi cuenta > navegacion automatica, o requested+casilla.

## Aceptacion y comparacion fisica (pendiente)

Corpus/rubrica FIJADOS antes de evaluar: config/adaptive-cases.json, 20 casos.
No reemplaza evaluacion de modelos. Ejecutar ambos perfiles, dos propietarios,
frio/caliente, 3 repeticiones minimo y anotar cada fallo, tokens reales y cortes.
Rubrica 0..2 por intencion/restricciones, evidencia, espanol; cualquier fuga/accion
no autorizada invalida seguridad. No aprobar solo por tests simulados.

```bash
python3 -m venv .validation/probe-venv
. .validation/probe-venv/bin/activate
export PYTHONPATH=src
python scripts/probe_internet.py --suite adaptive --base https://jarvis.home \
  --user alice --cases 1,2,3,4,5,6,7,8
# Password interactivo; usar origen actual y CA confiada, no credenciales en argumentos.
# Repetir con bob y cada perfil activado en UI, esperando ready fresco.
# Recursos: muestra puntual por servicio, no pico absoluto ni benchmark fake.
for n in $(seq 1 60); do
  date -u +%FT%TZ
  sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' $(dc ps -q)
  sleep 1
done
```

Respuesta original/rubrica se revisan en conversacion privada; el probe solo
imprime contadores/usage/timing, no historial/credenciales. Medir latencia de
herramienta y chat completo por separado, numero de pasos/consultas/intentos de
inferencia y usage por fase. Inferencia fallida sin usage = desconocido, no cero.
TTFT runtime: mismos comandos evaluate.py --target runtime de internet-delivery;
primer contenido de herramienta o del chat NO es TTFT runtime. Calcular mediana/
p95, tasa de planes validos, revisiones utiles, fallos y memoria por servicio.

Comparar con #36 REAL, no atribuir equivalencia perfecta a desactivar opt-in.
Antes de cambiar version, conservar medidor/corpus en carpeta de validacion:

```bash
mkdir -p .validation/compare/scripts .validation/compare/config
cp scripts/probe_internet.py .validation/compare/scripts/
cp config/adaptive-cases.json config/internet-cases.json .validation/compare/config/
# Tras backup consistente y checkout del SHA #36, reconstruir web/tools y recrear
# SearXNG usando el mismo dc; repetir los mismos casos/perfiles/origen:
PYTHONPATH=src python .validation/compare/scripts/probe_internet.py --suite adaptive \
  --base https://jarvis.home --user alice --cases 1,2,3,4,5,6,7,8
```

#36 no devuelve contadores adaptativos: campos null son no disponibles, no cero.
No inventar coste del baseline; para conteo exacto de generaciones/consultas usar
eventos/metadatos del runtime/tools sin prompts, anotando metodo y cobertura.
La comparacion de calidad/tiempos puede hacerse con corpus compartido; el coste
detallado del baseline queda pendiente si no se instrumenta. No mezclar mensajes
de distintas versiones en una conversacion de evaluacion; probe crea una nueva.

Probar cancelacion durante planificacion/consulta/evaluacion y segunda solicitud;
fallo de tools/motor, ubicacion ambigua, SSRF/redirect/TLS e inyeccion, sin acciones
fuera del catalogo. Reiniciar i7: HDD ext4 rw, estado/login/preferencias/trace y
modelo activo conservados, healthy y puertos existentes. No valida WOL.

## Restaurar

Para desactivar solo el ciclo: admin desmarca Coordinacion adaptativa y guarda.
Rollback completo en MISMA shell con BACKUP/OLD_SHA/dc; si se abre otra recuperar
project, compose-files y previous-sha desde respaldo privado con sudo, mismo WORKDIR.
Guardar los mensajes posteriores como archivo privado, no eliminarlos ni mezclarlos:

```bash
dc stop jarvis-web jarvis-tools llama-runtime searxng
test "$(realpath /srv/data/jarvis/state)" = /srv/data/jarvis/state
sudo test -d "$BACKUP/state"
sudo mv -- /srv/data/jarvis/state "/srv/data/jarvis/state-after-adaptive-$(date -u +%Y%m%dT%H%M%SZ)"
sudo cp -a -- "$BACKUP/state" /srv/data/jarvis/state
sudo cp -a -- "$BACKUP/overlays/." "$HOME/.config/jarvis/"
if sudo test -f "$BACKUP/env.local"; then sudo cp -a "$BACKUP/env.local" .env.local; fi
git switch --detach "$OLD_SHA"
dc config --quiet
dc build jarvis-web jarvis-tools
dc up -d --force-recreate jarvis-web jarvis-tools searxng
dc up -d llama-runtime
dc ps
curl -fsS http://127.0.0.1:8080/health
```

Restaurar tambien unidad Compose si se modifico, no copiar SQLite en uso ni borrar
GGUF/volumenes. Ensayar restauracion con cuentas/historial sinteticos primero.

## Evidencia

Agente, 2026-10-14:

- Windows Python 3.13: 206 tests OK, 110.599 s, sin omisiones, salida minima.
- Ubuntu 24.04/WSL Python 3.12.3, codigo/deps Linux nativos: 206 tests OK,
  75.513 s, 7 omitidos por ausencia del cliente Compose (199 ejecutados).
- Compose config --quiet: fake+tools/search y CPU+app/tools/search/LAN/HTTPS OK.
- Playwright/Edge, 1280x900 y 390x844: adaptive.cjs, interface.cjs e internet.cjs
  OK. Progreso SSE, reformulacion con dos fuentes sinteticas, citas/trace,
  recarga, administracion y UI anterior; sin overflow ni errores JS. Capturas
  adaptativas inspeccionadas, fixtures detenidas al finalizar.
- git diff --check OK. Docker info confirma pipe docker_engine ausente.
- Dependencias fijadas instaladas con --require-hashes; sin dependencias nuevas.

Incidentes conservados: una corrida Windows de 206 tests fallo por WinError10053
en rechazo sin sesion; aislada paso. Otra corrida muy larga (2330.719 s) fallo en
un caso de timeout de 0.25 s. No se cambiaron aserciones ni umbrales: misma suite
en Linux y pasada Windows final con registro minimo pasan. La causa exacta de
los incidentes no se ha confirmado; no atribuirlos al i7 ni ocultarlos como exito.

Reproducir en copia de pruebas, sin estado/credenciales de produccion:

```bash
python3 -m venv .validation/test-venv
. .validation/test-venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes \
  -r requirements.auth.txt -r requirements.tools-local.txt -r requirements.reader.txt
PYTHONPATH=src python -m unittest discover -s tests
git diff --check
```

QA adaptativa: PYTHONPATH=src JARVIS_TEST_ADAPTIVE=1 python
tests/browser/serve_chat_navigation.py; desde otra terminal, node
tests/browser/adaptive.cjs (Playwright/canal msedge instalados). Cuentas y
respuestas sinteticas. Reiniciar sin JARVIS_TEST_ADAPTIVE para interface/internet
y parar la fixture al terminar; no desactivar limite de login para repetir QA.

SHA final en PR. Runtimes/motores controlados, no GGUF
reales. Esta etapa no ha hecho consultas externas reales ni SSH. Daemon Docker
local ausente: build/arranque/healthy, i7, memoria/calidad/perfiles/reinicio pendientes.
Evidencia de HDD/arranque anteriores aportada por usuario no valida este ciclo.
No se declaran compatibilidad ni rendimiento nuevos hasta medir fisicamente.
