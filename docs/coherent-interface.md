# C: interfaz compartida

Rama codex/coherent-interface. Base B / PR #32,
b6f34d43204496c8aa90f025cef0776bb285c640, depende de A / #31,
bfd30c8a44ab0c53c7eb787bb9330d6b4da802c7 y del #30 original
573551a3bf87b907fcf8ed11f9ffb33824316a7f. Tres PR separados, en borrador.
No merge ni cierres de issues/hitos/M0.

## Implementacion

Hereda disponibilidad caducable de #31/#32: ultimo perfil confirmado es
historico; readiness/status y edades/TTL5s reflejan salud vigente. Fallo vivo
retira ready, caducidad publica unknown, busy aplaza sondas sin reiniciar.
Se conservaron estilos, reconciliacion, foco y controles de C al resolver el
rebase. Una operacion antigua stage:ready no muestra "Modelo preparado" si
la disponibilidad actual ha fallado/caducado. Regresiones HTTP y de interfaz
incluyen esa distincion; datos de sonda/identidad tambien en diagnosticos.

Validacion de esta correccion: Windows/Python3.13,150 tests OK (62,408s);
Ubuntu24.04 WSL/Python3.12.3,150 descubiertos,144 ejecutados OK y6 Compose
omitidos (52,405s), ejecutados con cliente Windows. Compose base/completo y
diff --check OK. readiness.cjs y model_activation.cjs pasan escritorio1280x900
y movil390x844; capturas readiness inspeccionadas. interface.cjs tambien se
repite tras el rebase. No daemon Docker: build/up/healthcheck reales e i7
pendientes; ni WSL ni fixtures simulan la compatibilidad del binario real.

Login, chat, modelo global, mi cuenta y administracion usan ui.css/ui.js
locales y una cabecera compartida. Sin CDN, fuentes externas, paquetes visuales
ni nuevas dependencias de produccion. Login sin enlaces que aparenten permisos;
demas paginas muestran identidad/rol, navegacion activa y logout. Permisos siguen
controlados por API; ocultar controles NO sustituye autorizacion.

Contraste, foco visible, enlace al contenido, controles44px y layout responsive.
Preferencias personales y globales separadas; ayudas breves y valores efectivos
propios/heredados. Modelo es global unico y los historiales siguen privados.
Los errores/progreso se muestran junto a la accion, no en una barra lejana.
Perfil sin modelos reales muestra modo de prueba, no un selector vacio.

Chat amplio, editor mas comodo, mismos nodos/IDs para envio y streaming.
Seguir el final solo mientras el usuario lo sigue: rueda/touch/teclas/barra
detectan desplazamiento voluntario, no el scroll automatico de foco del navegador.
Al alejarse del final, nuevos fragmentos NO roban lectura; Ir al final reanuda.
Editor visible al enviar indica seguimiento del final del historial, sin exigir
estar en el ultimo pixel de la pagina. Texto parcial/owner/persistencia conservados.
No se modifica el backend de autenticacion, modelo ni redes en esta entrega.

Fuentes pertinentes compactas. Encontradas/leidas historicas/descartes y
diagnosticos desplegables, vinculados al turno. No se convierte una lectura
historica en pertinencia certificada. Estado viene del coordinador; sufficient
sigue false. Sin avisos de precios en preguntas no relacionadas. IDs, motivos,
usage y estado interno quedan en diagnosticos; finalizacion se traduce al usuario.
Configuracion conserva reconciliacion/foco/polling de A, con estados traducidos.

## QA reproducible (local y sintetico)

```bash
python -m pip install --only-binary=:all: --require-hashes -r requirements.auth.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements.tools-local.txt
PYTHONPATH=src python -m unittest discover -s tests
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml \
  -f docker-compose.app.yml -f docker-compose.tools.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml config --quiet
git diff --check
```

Edge instalado, Node>=20 y dependencia Playwright1.62.1 SOLO QA:

```bash
npm ci --prefix tests/browser --ignore-scripts
# Terminal1, estado TEMPORAL, no sobre el i7 ni con credenciales reales:
PYTHONPATH=src python tests/browser/serve_chat_navigation.py
# Terminal2: ejecutar SOLO UN runner por arranque del fixture.
# Detener/reiniciar Terminal1 ANTES de cada siguiente runner (estado nuevo).
# Los limites de login permanecen activos; no reutilizar cuentas entre runs.
node tests/browser/interface.cjs
node tests/browser/chat_navigation.cjs
node tests/browser/model_activation.cjs
node tests/browser/readiness.cjs
node tests/browser/local_tools.cjs
# Ctrl+C al terminar. Repetir tambien exige fixture nuevo.
```

interface cubre las cinco paginas, foco/overflow/assets locales, identidad/roles,
preferencias efectivas/heredadas, crear/deshabilitar cuenta, feedback local,
prohibicion de admin para user, streaming largo, scroll voluntario hacia arriba
sin robo de lectura, vuelta al final, cancelacion/reload sin duplicados ni perdida.
Otros runners conservan optimismo antes de ACK, fuentes legacy, aislamiento,
activacion simulada/respuesta perdida, reloj y descartes. Screenshots completas
.validation/interface-{login,chat,settings,account,admin}-{1280,390}.png,
mas capturas de A/B. Estado/modelos/herramientas son SINTETICOS, no inferencia
real ni consultas externas. Capturas no contienen datos de produccion.
Resultados y SHA finales en el PR; inspeccion visual local, no ensayo de lector
de pantalla ni prueba en un telefono fisico. Gestos tactiles/teclado requieren
comprobacion fisica adicional; QA automatico usa rueda real en ambos viewports.

Validacion inicial anterior a correccion caducable: Windows/Python3.13,142 tests OK (58,729s).
Ubuntu24.04 WSL/Python3.12.3:142 tests,136 ejecutados OK,6 Compose omitidos
por no tener cliente alli (51,207s); esas seis se ejecutan en Windows.
Compose base/completo app/tools/home/HTTPS y diff --check OK. Edge/Playwright
1.62.1: los cuatro runners pasan1280x900 y390x844; diez capturas de las cinco
paginas inspeccionadas, mas capturas de activacion/herramientas. Sin red externa
en QA, sin datos personales y sin ejecuciones remotas.

Un intento previo de suite Windows encontro WinError10053 al enviar un cuerpo
mientras el servidor rechazaba cabeceras y cerraba TCP. Se estabilizo SOLO el
helper de esa prueba negativa: anuncia Content-Length y envia solo cabeceras,
comprobando rechazo403 sin esperar cuerpo. No cambio en autenticacion/servidor
para ocultar el fallo. Suite completa posterior y WSL pasan.

Daemon Docker local ausente (docker_engine); config no equivale a build/up,
healthcheck real ni validacion i7. Son pendientes fisicos, no fallos resueltos
por capturas sinteticas. La evidencia aportada por usuario queda en A/B y
documentos previos, separada de las comprobaciones aqui ejecutadas.

## Actualizar el i7

El agente no ha ejecutado comandos remotos. Conservar dc/dctls y TODOS los
overlays externos LAN/HTTPS ya validados de [multiusuario](multiuser-auth.md).
Si no se instalo A/B, C incluye ambos: reconstruir web Y runtime, no solo UI.
No nueva migracion SQLite. Backup previo con servicios detenidos:

```bash
git status --short
OLD_SHA=$(git rev-parse HEAD)
dc config --quiet
dc stop jarvis-web llama-runtime
BACKUP="/srv/data/jarvis/backups/interface-$(date -u +%Y%m%dT%H%M%SZ)"
sudo install -d -m700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$HOME/.config/jarvis" "$BACKUP/overlays"
sudo cp -a .env.local "$BACKUP/env.local"
git fetch origin codex/coherent-interface
git switch --detach origin/codex/coherent-interface
git rev-parse HEAD
dc config --quiet
dc build jarvis-web llama-runtime
dc up -d
dc ps
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://jarvis.home/ready
# dctls/HTTPS confiado en vez de dc/HTTP si HTTPS ya estaba validado.
```

Entrar con admin y usuario, desktop y movil LAN, sin compartir cookies ni
publicar capturas de conversaciones. Probar cinco paginas, cambio de contrasena,
roles/revocacion y ultimo admin; preferencias distintas y aislamiento incluyendo
cancelacion. Activar ambos GGUF instalados y medir ACK vs carga (A); consultar
hora Bruselas y fuentes pertinentes/descartadas (B). Respuesta larga, subir a
turnos anteriores, continuar leyendo, Ir al final, cancelar/recargar. Reiniciar
contenedores y i7; comprobar cuentas, fuentes, parciales, perfil y acceso HTTPS.
Registrar fecha/autor/SHA/resultados separados de QA sintetico.

## Restauracion

OLD_SHA y BACKUP deben corresponder al respaldo detenido, no a un SHA supuesto.
Conservar overlays/secretos/modelos, sin down -v ni reset destructivo:

```bash
dc stop jarvis-web llama-runtime
git switch --detach "$OLD_SHA"
sudo cp -a "$BACKUP/state/." /srv/data/jarvis/state/
dc build jarvis-web llama-runtime
dc up -d
curl -fsS http://127.0.0.1:8080/health
```

Si se escribieron datos nuevos tras backup, preservar antes otro respaldo:
restaurar el anterior pierde esos cambios posteriores, no hacerlo silenciosamente.
Archivos de operaciones nuevas no afectan al codigo previo. No borrar modelos.
Docker build/up/healthcheck reales e i7/HTTPS/modelos/touch siguen pendientes
cuando no hay daemon/acceso remoto. No se confirma performance/compatibilidad
del binario i7, precision NTP, WOL ni finalizacion de M0 con QA local.
