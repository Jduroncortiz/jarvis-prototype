# A: activacion y estado fiable

Base exacta: PR #30, 573551a3bf87b907fcf8ed11f9ffb33824316a7f.
Rama: codex/model-activation-state. PR en borrador, sin merge ni cierres.

## Evidencia aportada por el usuario

En el i7 la seleccion inicial era 1.5B aunque estaba activo 4B; activar 4B
mostraba timeout. Despues, health DIRECTO del runtime devolvia200, perfil
qwen35-4b-hauhaucs-q4km y running:true; ready de web200. Runtime decia loading
y web podia conservar unavailable. Logs historicos no prueban el modelo actual.
No son mediciones ejecutadas por el agente ni validacion de este cambio.

## Implementacion

Snapshot en cache con lock corto distinto del lifecycle: no espera checksum,
Popen, carga o terminacion. Monitor refresca salidas cada100ms. Ready se confirma
por health/props (alias, plantilla fijada, contexto) para una generacion concreta;
no se reutiliza confirmacion al reiniciar/cancelar. Observer separado actualiza
arranque/recovery; control devuelve activo confirmado, configurado y objetivo,
loading/ready/busy/restoring/unavailable. El adaptador sincroniza el perfil y
salud web consulta control, sin segunda sonda durante settings.

ACK202 solo devuelve operacion aceptada, sin llamar snapshot. ID UUID del
cliente hace reintentos idempotentes; registro acotado a32 operaciones en
activation-operations.json, persistido ANTES de cambios. Reinicio marca
pendientes interrupted, no las relanza. Tras mas de32 operaciones, un ID antiguo
puede caducar: no reutilizarlo ni reintentar indefinidamente. Fallo de transporte
de2s significa resultado desconocido, NO fallo de carga. UI conserva ID/objetivo
en sessionStorage (sin secretos ni historial), consulta/reintenta el mismo ID.
Polling secuencial, tambien comparte la consulta iniciada por la accion.
Selector se actualiza en sitio, conserva foco/seleccion; inicial confirmado,
boton bloqueado para perfil activo o pendiente. Sin elevar timeouts globales.

Cada Popen sigue verificando tamano/SHA256. Una sola carga, generation_lock,
rollback y permisos/redes/secrets/overlays originales. No migracion de cuentas.
Interrumpir un cambio antes de guardar perfil deja el anterior como arranque
persistido; un ID interrupted exige una nueva decision explicita del operador.

## Pruebas locales reproducibles

```bash
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python tests/browser/serve_chat_navigation.py
# Otra terminal: Edge y Node >=20; dependencia SOLO QA:
npm ci --prefix tests/browser --ignore-scripts
node tests/browser/model_activation.cjs
# Cerrar servidor con Ctrl+C. Capturas .validation/model-activation-*.png.
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml \
  -f docker-compose.app.yml -f docker-compose.tools.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml config --quiet
git diff --check
```

Barreras simulan verificacion y carga lentas, consultas concurrentes sin esperar,
ACK perdido/reintento/reinicio, identidad confirmada y busy. Suite mantiene
rollback, checksum cada lanzamiento, streaming y aislamiento multiusuario.
QA escritorio1280x900/movil390x844 usa estado SINTETICO: selector4B, foco/edicion,
respuesta perdida/reload/polling maximo1, sin afirmar modelo real cargado.
Resultados finales y SHA en el PR. Docker build/up e i7 pendientes si no daemon.

Validacion del agente: Windows/Python3.13,131 tests OK,53,980s. Edge/Playwright
1.62.1 pasa ambas resoluciones; capturas inspeccionadas. Compose base/completo
y diff --check OK. Docker info confirma daemon ausente; ningun acceso remoto.

## Actualizacion y restauracion fisica

Operador: usar dc o dctls de [guia multiusuario](multiuser-auth.md), con TODOS
los overlays externos actuales. No cambiar LAN/HTTPS ni secretos. Desde checkout
limpio y conservando OLD_SHA; detener/respaldar estado antes de actualizar:

```bash
OLD_SHA=$(git rev-parse HEAD)
dc stop jarvis-web llama-runtime
BACKUP="/srv/data/jarvis/backups/activation-$(date -u +%Y%m%dT%H%M%SZ)"
sudo install -d -m700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
sudo cp -a .env.local "$BACKUP/env.local"
git fetch origin codex/model-activation-state
git switch --detach origin/codex/model-activation-state
git rev-parse HEAD
dc config --quiet
dc build jarvis-web llama-runtime
dc up -d
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://jarvis.home/ready
# Usar URL HTTPS confiada y dctls si esa es la configuracion ya validada.
```

Admin: settings debe seleccionar el confirmado, no el primer perfil. Activar
otro GGUF instalado; cronometrar ACK separado de carga. Consultar/reload durante
checksum; cortar SOLO respuesta del navegador y reconciliar sin nuevo cambio.
Comprobar prepared/busy/restoring, cambio fallido y rollback. Comparar perfil
health runtime DIRECTO via dc exec con settings/health web y ready. Reiniciar
contenedores/i7 y verificar perfil, cuentas, preferencias e historiales.
Registrar fecha/SHA/autor/latencias, nunca cookies, claves o conversaciones.

```bash
# Rollback: OLD_SHA y BACKUP deben seguir definidos, servicios detenidos.
dc stop jarvis-web llama-runtime
git switch --detach "$OLD_SHA"
# Copia sobre destino validado; no borrar volumen ni modelos.
sudo cp -a "$BACKUP/state/." /srv/data/jarvis/state/
dc build jarvis-web llama-runtime
dc up -d
```

Ficheros nuevos activation-operations.json no afectan codigo anterior; restaurar
backup detenido conserva cuentas. No afirmar compatibilidad/rendimiento del i7,
aceptacion M0, WOL ni pruebas Docker reales con solo QA local.
