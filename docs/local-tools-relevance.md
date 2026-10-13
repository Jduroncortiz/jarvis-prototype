# B: reloj local y pertinencia

Dependencia actual: entrega A / PR #31, SHAbfd30c8a44ab0c53c7eb787bb9330d6b4da802c7.
Rama codex/local-clock-source-relevance. No SearXNG, nuevas APIs externas,
fuentes de tarifas, pagos, voz, agentes ni acciones del modelo.

## Evidencia fisica aportada por el usuario

"Hola, que hora es en Bruselas?" consulto Wikipedia y mostro Cugnot,
Carlota Casiraghi y Esther Vaquero, sin responder la hora. El agente no ejecuto
esa consulta en el i7; no es prueba de este SHA.

## Implementacion y limites

Hereda la correccion caducable de #31: identidad historica separada de salud
vigente, edades/TTL5s, unknown/unavailable al fallar/caducar y proteccion frente
a sondas de hijos/generaciones anteriores. Busy no dispara reinicios de runtime.
Reloj, fuentes y privacidad conservan el alcance de B; no necesitan que una
identidad historica del modelo se presente como ready. Regresiones de A y
coherencia control/health/ready/settings se ejecutan tambien en esta rama.

Correccion heredada: Windows/Python3.13,148 tests OK (59,443s), Compose
base/completo y diff --check OK. El i7 y Docker real siguen pendientes.

Router determinista del coordinador antes de web, readiness/tokenizer/inferencia.
Reloj real datetime.now(UTC) del servidor, zoneinfo y zona explicita. Bruselas y
Brussels -> Europe/Brussels; Madrid/Paris/Londres/UTC tambien reconocidas. Resto
requiere zona IANA explicita; ubicacion desconocida, ausente o multiples ciudades
piden aclaracion, sin geolocalizacion ni asumir la zona del operador. Reconoce
preguntas breves de hora/fecha en espanol; no es un parser general de lenguaje.
Un mensaje con varias tareas necesita separarse: no ejecuta un plan de agentes.
Respuesta, zona y momento observado persisten con el turno; tokens null porque
NO hay tokenizacion/inferencia. Funciona tambien mediante /api/chat autenticado
y con fake-test; reloj usa capacidad propia, no instrucciones del modelo.
El reloj depende de la correccion/sincronizacion del sistema (NTP del operador).

Casilla autoriza, no fuerza busqueda. Preguntas de precios/disponibilidad en
tiempo real reciben capacidad no disponible, sin Wikipedia ni inferencia.
Regla lexical conservadora puede bloquear preguntas historicas de precios;
reformular como tema enciclopedico. No hay fuente dinamica de tarifas de vuelos.

Antes de incorporar contenido al modelo, lexical-v1 normaliza acentos/caso,
quita palabras frecuentes y exige >=50% de los terminos significativos, con
minimo dos coincidencias para consultas de varias palabras. Evalua titulo y
extracto acotado, solo pregunta actual; una URL explicita permite resumir esa
pagina, no demuestra veracidad ni pertinencia a otras preguntas. Conserva found,
read, relevant, discarded/motivo y sufficient:false por turno. No elimina
fuentes antiguas ni reevalua retrospectivamente como verificadas. Solo relevant
entra como untrusted_web_data; vacio -> sin inferencia y error explicito.

Leido != pertinente != evidencia suficiente para una afirmacion. El filtro es
heuristico: falsos positivos (palabras compartidas, pagina manipulada) y falsos
negativos (sinonimos, extracto incompleto, flexiones). NO verifica afirmaciones,
fecha, autoridad ni precios: sufficient se mantiene false; el modelo recibe
esta limitacion. No presentar conclusiones certificadas por el simple filtro.
Discarded se oculta en detalles; URLs siguen validadas para mostrar enlaces.
Persistencia/lectura de todos esos datos sigue ownership, incluso administrador.
Fetcher, DNS pinning, TLS/SSRF/deadlines y secretos/redes no cambian.

## Datos de zonas horarias

Dependencia universal first-party tzdata2025.2 fijada con SHA256 en
requirements.tools-local.txt, instalado en web con require-hashes.
PYTHONTZPATH="" fuerza esos datos (no archivos del host); build ASSERT verifica
Brussels inviernoUTC+1/veranoUTC+2. Referencias primarias:
[zoneinfo](https://docs.python.org/3.12/library/zoneinfo.html),
[wheel y hash](https://pypi.org/pypi/tzdata/2025.2/json).
Version fijada no significa ultimas reglas mundiales: actualizar mediante
revision explicita ante cambios legales, no descarga automatica en runtime.
Build ASSERT preparado pero NO ejecutado por agente sin daemon Docker.

## Validacion reproducible

```bash
python -m pip install --only-binary=:all: --require-hashes -r requirements.tools-local.txt
PYTHONTZPATH='' PYTHONPATH=src python -m unittest discover -s tests
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml \
  -f docker-compose.app.yml -f docker-compose.tools.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml config --quiet
git diff --check
PYTHONPATH=src python tests/browser/serve_chat_navigation.py
# Otra terminal (QA sintetico desktop/movil):
node tests/browser/chat_navigation.cjs
# Reiniciar fixture con estado temporal nuevo antes de otro runner:
node tests/browser/local_tools.cjs
# Ctrl+C para detener fixture. No credenciales QA en produccion.
```

Regresiones: reloj fijado invierno/verano y real, aclaracion, cero llamadas
web/modelo aun casilla activa, tarifas no disponibles, resultados irrelevantes
descartados/persistidos, contenido pertinente enciclopedico no certificado,
aislamiento de cuentas. Resultados exactos/SHA publicados en PR.

QA: cada runner parte de un fixture reiniciado, no ejecutar simultaneamente
contra las mismas cuentas sinteticas. Capturas .validation/local-tools-*.png
inspeccionadas para escritorio1280x900 y movil390x844. Sin acceso remoto.

Windows/Python3.13:140 tests OK (58,515s), con PYTHONTZPATH vacio y wheel
fijado instalado mediante hash. Compose base/completo y diff --check OK.
Edge/Playwright1.62.1 local_tools pasa ambas resoluciones. No daemon Docker:
chat_navigation tambien pasa escritorio/movil (incluidos sources legacy en
detalles, streaming, cancelacion, recarga y cuenta diferente).
build/arranque/ASSERT dentro de la imagen y pruebas fisicas siguen pendientes.

## i7: actualizar y restaurar

Operador, no ejecutado remotamente por el agente. Seguir respaldo completo de
[A](model-activation-state.md) y dc/dctls con TODOS overlays externos. No migracion
SQLite adicional, no regenerar claves. OLD_SHA debe registrar estado instalado.

```bash
OLD_SHA=$(git rev-parse HEAD)
dc stop jarvis-web llama-runtime
BACKUP="/srv/data/jarvis/backups/local-tools-$(date -u +%Y%m%dT%H%M%SZ)"
sudo install -d -m700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
sudo cp -a .env.local "$BACKUP/env.local"
git fetch origin codex/local-clock-source-relevance
git switch --detach origin/codex/local-clock-source-relevance
git rev-parse HEAD
dc config --quiet
dc build jarvis-web llama-runtime
dc up -d
dc exec -T jarvis-web python -c "from zoneinfo import ZoneInfo; print(ZoneInfo('Europe/Brussels'))"
timedatectl status
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://jarvis.home/ready
```

Con dos cuentas, preguntar hora/fecha Bruselas, zona explicita y desconocida;
casilla marcada y desmarcada deben dar reloj local sin fuentes web. Comparar
reloj del sistema (no afirmar precision sin verificar NTP). Consulta Intel Core
debe separar encontrados/leidos/pertinentes; forzar fuentes irrelevantes en un
entorno de prueba, no atribuirlas a contenido real de Wikipedia. Tarifas deben
explicar capacidad faltante. Recargar/reiniciar y comprobar historiales privados.
No publicar prompts, respuestas ni cookies; registrar autor/SHA/fecha/resultado.

```bash
# Restaurar, con servicios detenidos y rutas de backup comprobadas:
dc stop jarvis-web llama-runtime
git switch --detach "$OLD_SHA"
sudo cp -a "$BACKUP/state/." /srv/data/jarvis/state/
dc build jarvis-web llama-runtime
dc up -d
```

Docker/i7/modelos y consultas externas reales pendientes. QA no prueba
compatibilidad/performance del binario en el i7, M0 ni WOL.
