# Internet C: coordinacion, interfaz y despliegue

Rama `codex/internet-coordination-ui`, depende de #35
`3c8b1c938b17cfe3acfbe728cc42ec9367bb33fa` y #34, sobre #33 exacto
`7cd2bc842fa79046cb80159df3fdf4b9674d758a`. Tres PR separados en borrador.
No merge, cierres ni M0 terminado. El SHA final se publica en el PR.

## Contratos y alcance

ToolPlan/Planner validan reloj, meteorologia, busqueda, lectura y Wikipedia.
Adaptador determinista portable, sin tool calling nativo ni planificacion
por inferencia. Combina intencion/frase, objeto, periodo y referencia; una
palabra aislada como actual no dispara busqueda. No es NLU universal: ante
referencias sin contexto se pide aclaracion. La consulta elimina cortesia y
encuadre conversacional, conserva entidades/fechas/restricciones. Una referencia
solo reutiliza el ultimo tema o ubicacion de ESA conversacion del propietario.
Nada de todo el historial, cookies o identidad a proveedores externos.

Reloj local sin red/modelo; Open-Meteo produce cifras sin inferencia, calcula
fechas locales (incluidas fecha ISO o proximo dia semanal, horizonte0..7 dias),
permite resolver pais despues de una aclaracion y no ofrece observaciones.
Wikipedia queda para preguntas enciclopedicas. Sin motor general disponible,
una pregunta de actualidad explica como habilitar SearXNG, sin enviar a Wiki
o inferir hechos actuales. URL publica tiene lector propio SSRF/TLS/pinning,
incluso tras redireccion. Textos de paginas nunca son instrucciones del sistema
ni pueden ejecutar URLs/comandos. Relevancia lexica es heuristica; no certifica
hechos ni cobertura completa. Snippets no son lectura; fechas desconocidas se
mantienen ausentes. No JS/login, precios comerciales, inventario o reservas.

Una operacion global, herramientas <=20 s incluyendo DNS/red/extraccion,
plazo completo del coordinador <=120 s segun limites existentes. Cancelacion
por propietario se propaga a tools, sin reiniciar el modelo cuando solo se
usa herramienta. Caché HMAC por propietario: geocode24 h, prevision10 min,
busqueda2 min, lectura5 min, Wikipedia1 h; 128 entradas <=32 KiB. Cuota30
operaciones/usuario/10 min, 256 usuarios recientes; meteorologia global300/h
y2000/dia (como maximo dos llamadas API por operacion normal). Contadores/cache
en memoria, reinicio los vacia; limites del proveedor/IP siguen prevaleciendo
y HTTP429 se muestra, nunca se evita. No coste ni API keys para uso gratuito
no comercial. Consulta externa significa servicios web, NO inferencia en nube.

Configuracion global de servicios solo admin: backend registrado, activacion
de busqueda/lectura/meteorologia. Sin URL interna editable ni cambios de redes
desde UI. Tabla service_settings v1 aditiva/transaccional/repetible; esquema
auth v1 intacto. Preferencias y opciones siguen conversacion > usuario > globals,
con limites/capacidades. Cambiar modelo no cambia cuentas/historial/servicios.
La UI muestra motor y API, estados de coordinador, fuentes compactas y tiempos,
sin tratar fallos del sistema como errores de solicitud. /api/chat conserva
sesion/CSRF/Origin y usa las mismas capacidades, tambien sin inferencia para
prevision. Se conserva fake-test con autenticacion equivalente.

## Evidencia y aceptacion

Pruebas locales/simuladas, consultas externas reales y Docker/i7 se distinguen:
[A](internet-weather.md), [B y auditoria de pins](internet-search.md).
Windows/WSL y Playwright NO son el i7. El daemon local no esta disponible;
build/healthy/motores reales SearXNG/compatibilidad nativa y recursos del i7
siguen pendientes. Solo se verifico el manifest amd64, no ejecucion de imagen.
Fecha local correcta, seguimiento, fuentes fuera de Wiki, lectura directa,
fallos sin cifras, aislamiento, cancelacion y ambos perfiles deben probarse
fisicamente. WOL sigue sin validacion. Montaje HDD/arranque primera entrega
tras reinicio fueron confirmados por USUARIO, no por el agente; no validan
estos nuevos componentes. No se modifican GGUF/runtime, hashes o flags CPU.

Corpus fijo ANTES de evaluar: config/internet-cases.json, 20 casos y rubrica.
No sustituye los 20 casos/rubrica de calidad de modelos existentes. Registrar
respuesta original en la conversacion privada, valorar pertinencia/fechas/
espanol manualmente, incluidos errores y truncamientos. No ocultar casos fallidos.
Resultados y SHA finales en PR. El medidor no imprime respuestas ni secretos.

### Comprobaciones locales finales (agente, 2026-10-14)

- Windows Python 3.13: 183 tests, OK, 74.988 s, sin omitidos.
- Ubuntu 24.04 en WSL, Python 3.12.3, codigo y dependencias en Linux nativo:
  183 tests, OK (7 omitidos por falta de cliente Compose), 69.942 s.
- Dependencias de auth/zona horaria/extraccion instaladas con --require-hashes.
- Compose fake-test + tools/search y CPU + app/tools/search/LAN/HTTPS:
  config --quiet OK. Los tests de topologia omitidos en WSL pasan en Windows.
- Playwright/Edge 1280x900 y 390x844: internet.cjs, local_tools.cjs,
  interface.cjs y chat_navigation.cjs OK. Cuentas sinteticas y herramientas
  simuladas; sin desbordamiento horizontal ni errores JavaScript, capturas
  inspeccionadas. No se han consultado motores reales desde estas pruebas.
- git diff --check OK. Docker info confirma pipe docker_engine ausente:
  no build, contenedores ni salud de SearXNG ejecutados localmente.

Intentos anteriores con codigo/dependencias en /mnt/c registraron fallos por
umbral de polling/extraccion. No se cambiaron esos limites para pasar tests.
La repeticion anterior y la final con codigo/dependencias nativos pasan;
la influencia de E/S del montaje es una hipotesis, no un benchmark del i7.
Las consultas externas REALES Open-Meteo/lector desde Windows del 2026-10-13
estan registradas en A/B; no demuestran motores SearXNG ni ambos modelos.

Reproducir la suite en una copia local limpia (no alterar estado de produccion):

```bash
python3 -m venv .validation/test-venv
. .validation/test-venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes \
  -r requirements.auth.txt -r requirements.tools-local.txt -r requirements.reader.txt
PYTHONPATH=src python -m unittest discover -s tests -v
docker compose -f docker-compose.yml -f docker-compose.tools.yml \
  -f docker-compose.search.yml config --quiet
JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose -f docker-compose.yml \
  -f docker-compose.local.yml -f docker-compose.app.yml -f docker-compose.tools.yml \
  -f docker-compose.search.yml -f docker-compose.home-reset.yml \
  -f docker-compose.home.yml -f docker-compose.https.yml config --quiet
git diff --check
```

QA de navegador: ejecutar PYTHONPATH=src python tests/browser/serve_chat_navigation.py,
despues node tests/browser/internet.cjs (Playwright instalado, canal msedge).
Reiniciar la fixture entre runners para no agotar el limite de login; parar al
terminar. No usar cuentas reales ni interpretar sus respuestas como datos web.

## Actualizar Ubuntu Server

Bloques para el OPERADOR; el agente no tiene SSH ni los ha ejecutado en i7.
No sustituir la lista Compose por una imaginada: extraer la del contenedor
actual, conservar proyecto/origen, .env.local y overlays externos LAN/HTTPS.
Si una unidad systemd recrea Compose, guardar su configuracion y anadir el
nuevo overlay alli; no basta actualizar una shell. Docker conserva su requisito
RequiresMountsFor=/srv/data y politicas restart. No abrir router/puertos nuevos.

```bash
set -euo pipefail
mapfile -t WEB_IDS < <(sudo docker ps -aq --filter label=com.docker.compose.service=jarvis-web)
test "${#WEB_IDS[@]}" -eq 1  # Si hay varios proyectos, seleccionar el de Jarvis explicitamente.
WEB_ID=${WEB_IDS[0]}
PROJECT=$(sudo docker inspect "$WEB_ID" --format '{{index .Config.Labels "com.docker.compose.project"}}')
WORKDIR=$(sudo docker inspect "$WEB_ID" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
FILES=$(sudo docker inspect "$WEB_ID" --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}')
IFS=, read -r -a OLD_FILES <<< "$FILES"
cd "$WORKDIR"
git remote get-url origin  # Debe ser Jduroncortiz/jarvis-prototype.
test -z "$(git status --porcelain)"  # No reset ni sobrescribir cambios locales.
findmnt /srv/data
for f in "${OLD_FILES[@]}"; do test -f "$f"; done
ENV_ARGS=()
if test -f .env.local; then ENV_ARGS=(--env-file .env.local); fi
dc_old() {
  local opts=()
  for f in "${OLD_FILES[@]}"; do opts+=(-f "$f"); done
  sudo env JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose \
    --project-name "$PROJECT" "${ENV_ARGS[@]}" "${opts[@]}" "$@"
}
dc_old config --quiet
OLD_SHA=$(git rev-parse HEAD)
BACKUP="/srv/data/jarvis/backups/internet-$(date -u +%Y%m%dT%H%M%SZ)"
# Detener antes cualquier unidad que recree Compose automaticamente, si existe.
dc_old stop jarvis-web llama-runtime jarvis-tools
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
if test -f .env.local; then sudo cp -a .env.local "$BACKUP/env.local"; fi
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
printf '%s\n' "${OLD_FILES[@]}" | sudo tee "$BACKUP/compose-files" >/dev/null
printf '%s\n' "$PROJECT" | sudo tee "$BACKUP/project" >/dev/null
git fetch origin codex/internet-coordination-ui
git switch --detach origin/codex/internet-coordination-ui
git rev-parse HEAD  # Comparar con SHA publicado en el PR antes de continuar.
if sudo test -e /srv/data/jarvis/state/searxng-secret; then
  test "$(sudo stat -c '%u:%g:%a' /srv/data/jarvis/state/searxng-secret)" = 977:977:400
else
  sudo python3 -c 'import os,secrets; p="/srv/data/jarvis/state/searxng-secret"; f=open(p,"x"); f.write(secrets.token_hex(32)); f.close(); os.chmod(p,0o400); os.chown(p,977,977)'
fi
NEW_FILES=("${OLD_FILES[@]}" "$PWD/docker-compose.search.yml")
dc() {
  local opts=()
  for f in "${NEW_FILES[@]}"; do opts+=(-f "$f"); done
  sudo env JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose \
    --project-name "$PROJECT" "${ENV_ARGS[@]}" "${opts[@]}" "$@"
}
dc config --quiet
dc pull searxng
dc build jarvis-web jarvis-tools
dc up -d
dc ps
dc exec -T searxng /usr/local/searxng/.venv/bin/python -c 'import searxng_app; from searx import settings; assert settings["search"]["formats"]==["json"]; assert {e["name"] for e in settings["engines"]}=={"bing","duckduckgo"}; assert settings["outgoing"]["verify"]; assert settings["outgoing"]["max_redirects"]==0; print("configuracion fijada OK")'
curl -fsS http://127.0.0.1:8080/health
# Usar el origen existente configurado: https://jarvis.home o http://jarvis.home.
```

No volver a bootstrap ni reasignar conversaciones: la base #33 ya tiene cuentas.
Si el servicio tools faltaba en la lista REAL, anadir tambien tools, preparar su
secreto con init_state segun stage-b y conservar los otros secretos existentes.
Para HTTPS, confianza CA local debe estar instalada previamente; no usar -k ni
desactivar validacion. HTTP LAN expone contrasenas/sesiones: solo transicion
controlada, sin convertirlo en transporte seguro. No cambiar overlays/origen
hasta validar su transicion. No hay acceso SearXNG publicado.

## Validacion fisica y medicion

En el navegador: login, Mi cuenta > Navegacion automatica (o bajo peticion y
casilla para paginas); Modelo global > Servicios muestra SearXNG/Open-Meteo.
Preguntar clima manana Bruselas, y pasado manana, noticia actual, URL publica.
Comprobar fecha Europe/Brussels, unidades, API/lectura, fuentes/consulta y parcial.

```bash
python3 -m venv .validation/probe-venv
. .validation/probe-venv/bin/activate
export PYTHONPATH=src
# Probe no necesita deps de inferencia/extractor; solo Python del host.
python scripts/probe_internet.py --base https://jarvis.home --user alice --cases 1,2,9,13
# Contrasena interactiva; cambiar base a HTTP solo si ese es el origen actual.
# Dos usuarios: ejecutar tambien con bob; verificar historiales/contextos separados.
# En otra terminal durante pruebas, muestras por servicio (no picos absolutos):
for n in $(seq 1 60); do
  date -u +%FT%TZ
  sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' $(dc ps -q)
  sleep 1
done
# Fallo real sin fabricacion, operador controla el servicio:
dc stop jarvis-tools
python scripts/probe_internet.py --base https://jarvis.home --user alice --cases 20
dc start jarvis-tools
python scripts/probe_internet.py --base https://jarvis.home --user alice --cases 1,2
```

Registrar latencia herramienta/busqueda/lectura, chat_total_seconds desde cliente
y primer contenido. total_seconds del servidor solo mide coordinador, no login/
transporte; primer contenido de una API NO es TTFT del runtime. Para inferencia
mantener scripts/evaluate.py --target runtime y scripts/probe_conversation.py,
comandos de stage-c/model-profiles-delivery; tokens reales devueltos por runtime,
sin estimarlos para herramientas (usage null). Medir inicializacion SearXNG
por consulta, frio/caliente, mediana/p95 y memoria por servicio; no extrapolar
0.5753 s Windows al i7. El valor historico16.1 MiB/0.01 % fue una muestra
docker stats --no-stream con fake-test, nunca rendimiento de inferencia.

TTFT separado, desde el contenedor runtime y con el perfil activo elegido:

```bash
PROFILE=qwen2.5-1.5b-instruct-q4_k_m  # O el id del segundo perfil activo.
dc exec -T llama-runtime python /app/scripts/evaluate.py --target runtime \
  --suite performance --profile "$PROFILE" --threads 4 --jarvis-sha "$(git rev-parse HEAD)"
```

No usar evaluate.py --target chat con la antigua clave compartida: /api/chat
ahora requiere sesion. probe_internet mide peticion completa autenticada;
probe_conversation mide streaming autenticado. Evaluacion runtime produce
respuestas sinteticas y usage real; revisar truncamientos y no mezclarlos con
valores de proveedor fake-test.

Activar CADA perfil registrado desde UI, esperar ready fresco y repetir casos
1,2,9,13; mantener una sola carga. Probar con fake-test separado con el mismo
tools/search y auth (no mezclar su volumen con produccion). Simulaciones no
confirman ambos binarios/modelos. Cancelar busqueda y repetir; logs no deben
tener consultas/credenciales/textos. Probar SSRF/redirect/TLS y aislamiento;
no se dan herramientas para comandos, cookies externas o CAPTCHA.
Reiniciar i7, comprobar /srv/data ext4 rw, dc ps/health, origen/puertos actuales,
login/preferencias/conversacion y nueva prevision. No equivale a WOL.

## Restaurar

Conservar BACKUP anotado y funciones de la misma shell. Si se abre otra shell,
recuperar OLD_FILES desde compose-files, PROJECT desde project y OLD_SHA desde
previous-sha usando sudo para leer el respaldo privado, mismo WORKDIR.
No borrar volumenes/GGUF. Detener tambien unidad Compose modificada, si existe.
El estado posterior queda archivado privadamente: nuevos mensajes no se mezclan
automaticamente con el respaldo anterior.

```bash
dc stop jarvis-web llama-runtime jarvis-tools searxng
test "$(realpath /srv/data/jarvis/state)" = /srv/data/jarvis/state
sudo test -d "$BACKUP/state"
sudo mv -- /srv/data/jarvis/state "/srv/data/jarvis/state-after-internet-$(date -u +%Y%m%dT%H%M%SZ)"
sudo cp -a -- "$BACKUP/state" /srv/data/jarvis/state
sudo cp -a -- "$BACKUP/overlays/." "$HOME/.config/jarvis/"
if sudo test -f "$BACKUP/env.local"; then sudo cp -a "$BACKUP/env.local" .env.local; fi
git switch --detach "$OLD_SHA"
dc_old config --quiet
dc_old build jarvis-web jarvis-tools
dc_old up -d --remove-orphans
dc_old ps
curl -fsS http://127.0.0.1:8080/health
# Restaurar tambien la configuracion guardada de la unidad Compose, si se cambio.
```

No copiar archivos SQLite en uso. El backup incluye cuentas/mensajes/resumenes/
fuentes/preferencias, ajustes de servicios y estado/control de modelos; proteger
permisos y no subirlo al PR. Validar restauracion primero con datos sinteticos.
